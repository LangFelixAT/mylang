"""Conditional constant propagation and effect-aware backward liveness."""

from collections import deque
from dataclasses import replace

from compiler import ast as a
from compiler.constants import (
    ConstantEvaluationError,
    ScalarConstant,
    evaluate_constant,
)
from compiler.ir import Graph, Operation, Slot, Value
from compiler.semantic import Analysis
from compiler.types import BoolType, IntegerType, unqualified


Facts = dict[Slot, ScalarConstant]


def _promotable(graph: Graph) -> set[Slot]:
    """Only direct scalar slots whose addresses never escape are independent."""
    candidates = set(graph.parameters)
    escaped = set()
    for block in graph.blocks.values():
        for op in block.body:
            if op.target:
                candidates.add(op.target)
            for value in op.inputs():
                e = value.source
                if (
                    isinstance(e, a.UnaryExpression)
                    and e.operator is a.UnaryOperator.ADDRESS_OF
                ):
                    escaped.add(value.operands[0].slot)
    return {
        s
        for s in candidates - escaped
        if isinstance(unqualified(s.type), (IntegerType, BoolType))
    }


def _fold(
    v: Value, facts: Facts, analysis: Analysis, folded: dict[int, ScalarConstant]
):
    """Use the language's width-aware evaluator, leaving trapping expressions intact."""
    expr = v.source
    if isinstance(expr, a.NameExpression):
        known = facts.get(v.slot) if v.slot else analysis.constant_reference(expr)
        if known is not None:
            folded[id(expr)] = known
        return
    for child in v.operands:
        _fold(child, facts, analysis, folded)
    if isinstance(expr, a.LengthExpression) and v.operands:
        # A slice length reads the descriptor and evaluates its producer.
        return
    if not isinstance(v.type, (IntegerType, BoolType)):
        return
    if isinstance(expr, a.BinaryExpression):
        lhs = folded.get(id(expr.left))
        if lhs and (
            (expr.operator is a.BinaryOperator.LOGICAL_AND and not lhs.value)
            or (expr.operator is a.BinaryOperator.LOGICAL_OR and lhs.value)
        ):
            folded[id(expr)] = lhs
            return
    if not isinstance(
        expr,
        (
            a.IntegerLiteral,
            a.BooleanLiteral,
            a.CharacterLiteral,
            a.LengthExpression,
            a.LayoutQueryExpression,
            a.BinaryExpression,
            a.UnaryExpression,
            a.ConversionExpression,
        ),
    ):
        return
    if any(id(child.source) not in folded for child in v.operands):
        return
    try:
        constant = evaluate_constant(expr, analysis)
    except ConstantEvaluationError:
        return
    if isinstance(constant, ScalarConstant):
        folded[id(expr)] = constant


def _transfer(op, facts, analysis, eligible):
    op.folded.clear()
    # Semantic analysis maps individual name occurrences to constants. Supply
    # a private occurrence table for this operation, never mutate the original.
    local = replace(analysis, _constant_references=analysis._constant_references.copy())
    for root in op.roots:
        for v in root.walk({}):
            if v.slot in facts:
                local._constant_references[id(v.source)] = facts[v.slot]
        _fold(root, facts, local, op.folded)
    if op.target in eligible:
        result = op.folded.get(id(op.roots[0].source))
        if result is None:
            facts.pop(op.target, None)
        else:
            facts[op.target] = result


def _propagate(graph, analysis, eligible):
    # Absent block = unreachable. Absent slot in a reached block = unknown.
    incoming = {0: {}}
    work = deque([0])
    while work:
        index = work.popleft()
        block = graph.blocks[index]
        facts = incoming[index].copy()
        for op in block.body:
            _transfer(op, facts, analysis, eligible)
        edges = block.successors
        if len(edges) == 2:
            test = block.body[-1]
            value = test.folded.get(id(test.roots[0].source))
            if value is not None:
                edges = (edges[0 if value.value else 1],)
        for dest in edges:
            if dest not in incoming:
                incoming[dest] = facts.copy()
            else:
                prior = incoming[dest]
                merged = {s: v for s, v in prior.items() if facts.get(s) == v}
                if prior == merged:
                    continue
                incoming[dest] = merged
            work.append(dest)
    # A back edge can invalidate an initially constant loop test. Only now
    # is it safe to discard branches and blocks.
    graph.blocks = {i: b for i, b in graph.blocks.items() if i in incoming}
    for block in graph.blocks.values():
        if len(block.successors) == 2:
            test = block.body[-1]
            value = test.folded.get(id(test.roots[0].source))
            if value is not None:
                block.body.pop()
                block.successors = (block.successors[0 if value.value else 1],)


def _discardable(op: Operation):
    # Whitelist total operations. Division, indexing, memory, calls, fences and
    # atomic accesses stay unless evaluation already proved a safe constant.
    for v in op.inputs():
        e = v.source
        if isinstance(e, a.NameExpression) and v.slot:
            continue
        if isinstance(e, a.BinaryExpression) and e.operator not in (
            a.BinaryOperator.DIVIDE,
            a.BinaryOperator.REMAINDER,
        ):
            continue
        if isinstance(e, a.UnaryExpression) and e.operator not in (
            a.UnaryOperator.DEREFERENCE,
            a.UnaryOperator.ADDRESS_OF,
        ):
            continue
        if isinstance(e, a.ConversionExpression):
            continue
        return False
    return True


def _live_block(block, live_in, eligible):
    live = set().union(*(live_in[j] for j in block.successors))
    kept = []
    for op in reversed(block.body):
        if op.target in eligible and op.target not in live and _discardable(op):
            continue
        live.discard(op.target)
        live.update(v.slot for v in op.inputs() if v.slot)
        kept.append(op)
    return live, kept[::-1]


def _eliminate(graph, eligible):
    live_in = {i: set() for i in graph.blocks}
    changed = True
    while changed:
        changed = False
        for block in reversed(graph.blocks.values()):
            live, _ = _live_block(block, live_in, eligible)
            if live != live_in[block.index]:
                live_in[block.index] = live
                changed = True
    for block in graph.blocks.values():
        _, block.body = _live_block(block, live_in, eligible)


def _merge_chains(graph):
    """Coalesce straight-line basic blocks after a conditional disappears."""
    predecessors = {i: 0 for i in graph.blocks}
    for block in graph.blocks.values():
        for dest in block.successors:
            predecessors[dest] += 1
    for i in list(graph.blocks):
        if i not in graph.blocks:
            continue
        block = graph.blocks[i]
        while len(block.successors) == 1:
            (dest,) = block.successors
            if dest in (0, i) or predecessors[dest] != 1:
                break
            tail = graph.blocks.pop(dest)
            block.body.extend(tail.body)
            block.successors = tail.successors


def optimize_graph(graph: Graph, analysis: Analysis) -> None:
    eligible = _promotable(graph)
    _propagate(graph, analysis, eligible)
    _eliminate(graph, eligible)
    _merge_chains(graph)
