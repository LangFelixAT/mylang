"""Typed tree IR: explicit basic blocks, lexical slots and ordered expressions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator

from compiler import ast as a
from compiler.constants import ScalarConstant
from compiler.semantic import Analysis, analyze
from compiler.types import SliceType, Type, format_type


@dataclass(frozen=True)
class Slot:
    index: int
    name: str
    type: Type

    def __str__(self):
        return f"%{self.name}.{self.index}"


def children(e: a.Expression, analysis: Analysis) -> tuple[a.Expression, ...]:
    """Only slice lengths evaluate their operand. Fixed array lengths are static."""
    match e:
        case a.LengthExpression():
            if isinstance(analysis.type_of(e.operand), SliceType):
                return (e.operand,)
            return ()
        case a.ViewExpression():
            if e.start is None:
                return (e.source,)
            assert e.count is not None
            return (e.source, e.start, e.count)
        case a.BinaryExpression():
            return (e.left, e.right)
        case a.UnaryExpression() | a.ConversionExpression():
            return (e.operand,)
        case a.VolatileLoadExpression() | a.AtomicLoadExpression():
            return (e.pointer,)
        case a.AtomicExchangeExpression():
            return (e.pointer, e.value)
        case a.AtomicCompareExchangeExpression():
            return (e.pointer, e.expected, e.desired)
        case a.AtomicFetchExpression():
            return (e.pointer, e.operand)
        case a.CallExpression():
            return e.arguments if e.callee is None else (e.callee, *e.arguments)
        case a.StructLiteralExpression():
            return tuple(f.expression for f in e.fields)
        case a.ArrayLiteralExpression():
            return e.elements
        case a.IndexExpression():
            return (e.base, e.index)
        case a.FieldAccessExpression():
            return (e.base,)
        case _:
            return ()


@dataclass(frozen=True)
class Value:
    source: a.Expression
    type: Type
    operands: tuple[Value, ...]
    slot: Slot | None = None

    def walk(self, folded: dict[int, ScalarConstant]) -> Iterator[Value]:
        if id(self.source) not in folded:
            yield self
            for operand in self.operands:
                yield from operand.walk(folded)


@dataclass
class Operation:
    """A local definition, effect, return, or conditional test."""

    opcode: str
    roots: tuple[Value, ...]
    source: a.Statement | None = None
    target: Slot | None = None
    folded: dict[int, ScalarConstant] = field(default_factory=dict)

    def inputs(self) -> Iterator[Value]:
        for root in self.roots:
            yield from root.walk(self.folded)


@dataclass
class Block:
    index: int
    body: list[Operation] = field(default_factory=list)
    # The last operation is a return or branch, or control jumps to one successor.
    successors: tuple[int, ...] = ()


@dataclass
class Graph:
    function: a.Function
    parameters: tuple[Slot, ...]
    result: Type
    blocks: dict[int, Block]


class _Builder:
    def __init__(self, function: a.Function, analysis: Analysis):
        self.analysis = analysis
        params = tuple(
            Slot(i, p.name, analysis.resolve(p.type_syntax))
            for i, p in enumerate(function.parameters)
        )
        self.scope = {p.name: p for p in params}
        self.next_slot = len(params)
        self.graph = Graph(
            function, params, analysis.resolve(function.return_type_syntax), {}
        )
        self.current = self.block()

    def block(self):
        index = len(self.graph.blocks)
        block = Block(index)
        self.graph.blocks[index] = block
        return block

    def value(self, e):
        slot = None
        if (
            isinstance(e, a.NameExpression)
            and not self.analysis.is_global_reference(e)
            and self.analysis.constant_reference(e) is None
        ):
            slot = self.scope[e.name]
        return Value(
            e,
            self.analysis.type_of(e),
            tuple(self.value(c) for c in children(e, self.analysis)),
            slot,
        )

    def branch(self, condition, yes, no):
        self.current.body.append(Operation("branch", (self.value(condition),)))
        self.current.successors = (yes.index, no.index)

    def jump(self, dest):
        self.current.successors = (dest.index,)

    def sequence(self, block, loop=None):
        outer = self.scope.copy()
        for s in block.statements:
            if isinstance(s, a.BlockStatement):
                self.sequence(s.body, loop)
            elif isinstance(s, a.IfStatement):
                yes, no, join = self.block(), self.block(), self.block()
                self.branch(s.condition, yes, no)
                self.current = yes
                self.sequence(s.then_body, loop)
                self.jump(join)
                self.current = no
                if s.else_body is not None:
                    self.sequence(s.else_body, loop)
                self.jump(join)
                self.current = join
            elif isinstance(s, (a.WhileStatement, a.ForStatement)):
                saved = self.scope.copy()
                if isinstance(s, a.ForStatement) and s.initializer is not None:
                    self.simple(s.initializer)
                header, body, exit_block = self.block(), self.block(), self.block()
                self.jump(header)
                self.current = header
                if s.condition is None:
                    self.jump(body)
                else:
                    self.branch(s.condition, body, exit_block)
                update = s.update if isinstance(s, a.ForStatement) else None
                step = self.block() if update is not None else header
                self.current = body
                self.sequence(s.body, (exit_block, step))
                self.jump(step)
                if update is not None:
                    self.current = step
                    self.simple(update)
                    self.jump(header)
                self.scope = saved
                self.current = exit_block
            elif isinstance(
                s, (a.BreakStatement, a.ContinueStatement, a.ReturnStatement)
            ):
                if isinstance(s, a.ReturnStatement):
                    self.current.body.append(
                        Operation("return", (self.value(s.expression),), s)
                    )
                else:
                    self.jump(
                        loop[1] if isinstance(s, a.ContinueStatement) else loop[0]
                    )
                # Keep structural successors away from the closed block.
                self.current = self.block()
            else:
                self.simple(s)
        self.scope = outer

    def simple(self, s):
        target = None
        match s:
            case a.ConstantDeclaration():
                return
            case a.VariableDeclaration():
                roots = (self.value(s.initializer),)
                target = Slot(
                    self.next_slot, s.name, self.analysis.resolve(s.type_syntax)
                )
                self.next_slot += 1
                self.scope[s.name] = target
                op = "init"
            case a.AssignmentStatement():
                place = self.value(s.target)
                target = place.slot
                roots = (
                    (self.value(s.expression),)
                    if target
                    else (place, self.value(s.expression))
                )
                op = "set" if target else "store"
            case a.ExpressionStatement():
                op, roots = "eval", (self.value(s.expression),)
            case a.VolatileStoreStatement() | a.AtomicStoreStatement():
                op = (
                    "volatile.store"
                    if isinstance(s, a.VolatileStoreStatement)
                    else "atomic.store." + s.order.name.lower()
                )
                roots = (self.value(s.pointer), self.value(s.value))
            case a.FenceStatement():
                op, roots = f"fence.{s.kind.name.lower()}.{s.order.name.lower()}", ()
            case _:
                raise TypeError(f"unhandled IR statement {s!r}")
        self.current.body.append(Operation(op, roots, s, target))


def lower(function: a.Function, analysis: Analysis, *, optimize=0) -> Graph:
    if optimize not in (0, 1):
        raise ValueError("optimization level must be 0 or 1")
    builder = _Builder(function, analysis)
    builder.sequence(function.body)
    graph = builder.graph
    pending = [0]
    seen = set()
    while pending:
        i = pending.pop()
        if i not in seen:
            seen.add(i)
            pending.extend(graph.blocks[i].successors)
    graph.blocks = {k: v for k, v in graph.blocks.items() if k in seen}
    if optimize:
        from compiler.ir_opt import optimize_graph

        optimize_graph(graph, analysis)
    return graph


def _describe(v, folded, analysis):
    e = v.source
    constant = folded.get(id(e))
    kind = format_type(v.type)
    if constant is not None:
        return f"{int(constant.value)}:{kind}"
    if isinstance(e, a.NameExpression):
        named = analysis.constant_reference(e)
        name = (
            str(int(named.value)) if named is not None else str(v.slot or "@" + e.name)
        )
        return f"{name}:{kind}"
    if isinstance(
        e, (a.BooleanLiteral, a.IntegerLiteral, a.CharacterLiteral, a.StringLiteral)
    ):
        return f"{e.value!r}:{kind}"
    op = type(e).__name__.removesuffix("Expression").lower()
    if hasattr(e, "operator"):
        op = e.operator.name.lower()
    if isinstance(e, a.CallExpression):
        op = f"call @{e.name}" if e.callee is None else "invoke"
    if isinstance(e, a.FunctionReference):
        return f"fnref @{e.name}:{kind}"
    if isinstance(e, a.FieldAccessExpression):
        op = f"field.{e.field}"
    if isinstance(e, a.LengthExpression):
        operand_type = analysis.type_of(e.operand)
        op = (
            "slice.len"
            if isinstance(operand_type, SliceType)
            else f"len[{operand_type.length}]"
        )
    if isinstance(e, a.ViewExpression):
        op = "slice.view"
    if isinstance(e, a.IndexExpression) and isinstance(
        analysis.type_of(e.base), SliceType
    ):
        op = "slice.index"
    if isinstance(e, a.LayoutQueryExpression):
        op += f"[{format_type(analysis.resolve(e.type_syntax))}]"
    if isinstance(e, a.AtomicFetchExpression):
        op = "atomic.fetch." + op
    if hasattr(e, "order"):
        op += "." + e.order.name.lower()
    if isinstance(e, a.AtomicCompareExchangeExpression):
        op += f".{e.success_order.name.lower()}.{e.failure_order.name.lower()}"
    args = ", ".join(_describe(x, folded, analysis) for x in v.operands)
    return f"{op}({args}):{kind}"


def emit_ir(program: a.Program, analysis: Analysis | None = None, *, optimize=0) -> str:
    """Print stable local slot IDs and explicit successor labels for each body."""
    if analysis is None:
        analysis = analyze(program)
    lines = [f"; MyLang typed CFG -O{optimize}"]
    for item in program.globals:
        lines.append(
            f"global @{item.name}: {format_type(analysis.resolve(item.type_syntax))}"
        )
    for fn in program.functions:
        if not isinstance(fn, a.Function):
            params = ", ".join(
                format_type(analysis.resolve(p.type_syntax)) for p in fn.parameters
            )
            lines.append(
                f"extern {fn.abi} @{fn.name}({params}) -> {format_type(analysis.resolve(fn.return_type_syntax))}"
            )
            continue
        graph = lower(fn, analysis, optimize=optimize)
        params = ", ".join(f"{p}:{format_type(p.type)}" for p in graph.parameters)
        lines.append(f"fn @{fn.name}({params}) -> {format_type(graph.result)} {{")
        for block in graph.blocks.values():
            lines.append(f"bb{block.index}:")
            edges = ", ".join(f"bb{i}" for i in block.successors)
            for op in block.body:
                pieces = [op.opcode]
                if op.target:
                    pieces.append(f"{op.target}:{format_type(op.target.type)} =")
                if op.roots:
                    pieces.append(
                        ", ".join(_describe(r, op.folded, analysis) for r in op.roots)
                    )
                if op.opcode == "branch":
                    pieces.append("-> " + edges)
                lines.append("  " + " ".join(pieces))
            if len(block.successors) == 1:
                lines.append("  jump " + edges)
            elif not block.successors and (
                not block.body or block.body[-1].opcode != "return"
            ):
                lines.append("  unreachable")
        lines.append("}")
    return "\n".join(lines) + "\n"
