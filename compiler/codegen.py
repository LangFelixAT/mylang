"""Generate textual x86-64 assembly from a MyLang syntax tree."""

from collections.abc import Iterator
from itertools import count

from compiler.ast import (
    ForStatement,
    CharacterLiteral,
    StringLiteral,
    ConstantDeclaration,
    AtomicCompareExchangeExpression,
    AtomicExchangeExpression,
    AtomicFetchExpression,
    AtomicFetchOperator,
    AtomicLoadExpression,
    AtomicStoreStatement,
    ArrayLiteralExpression,
    AssignmentStatement,
    BinaryExpression,
    BinaryOperator,
    Block,
    BlockStatement,
    BooleanLiteral,
    BreakStatement,
    CallExpression,
    FunctionReference,
    ContinueStatement,
    ConversionExpression,
    ConversionOperator,
    Expression,
    ExpressionStatement,
    ExternalFunctionDeclaration,
    ExternalGlobalDeclaration,
    FieldAccessExpression,
    FenceKind,
    FenceStatement,
    Function,
    GlobalVariableDeclaration,
    IfStatement,
    IndexExpression,
    IntegerLiteral,
    LayoutOperator,
    LayoutQueryExpression,
    LengthExpression,
    MemoryOrder,
    NameExpression,
    Program,
    ReturnStatement,
    StructLiteralExpression,
    UnaryExpression,
    UnaryOperator,
    VariableDeclaration,
    VolatileLoadExpression,
    VolatileStoreStatement,
    WhileStatement,
)
from compiler.types import (
    ConstType,
    unqualified,
    ArrayType,
    BoolType,
    I64,
    IntegerType,
    PointerType,
    FunctionType,
    StructType,
    Type,
)
from compiler.constants import ScalarConstant, StaticImage, constant_image
from compiler.semantic import Analysis, analyze
from compiler.ir import Graph, Slot, lower

_ARGUMENT_REGISTERS = ("rdi", "rsi", "rdx", "rcx", "r8", "r9")
_WIN64_ARGUMENT_REGISTERS = ("rcx", "rdx", "r8", "r9")
_RETURN_POINTER_KEY = object()


class _StackAllocator:
    def __init__(self, analysis: Analysis) -> None:
        self._analysis = analysis
        self.size = 0

    def allocate(self, type_: Type) -> int:
        size = max(8, self._analysis.size_of(type_))
        alignment = max(8, self._analysis.alignment_of(type_))
        self.size = (self.size + alignment - 1) // alignment * alignment
        self.size += size
        return self.size


def _variable_declarations(block: Block) -> Iterator[VariableDeclaration]:
    for statement in block.statements:
        if isinstance(statement, VariableDeclaration):
            yield statement
        elif isinstance(statement, BlockStatement):
            yield from _variable_declarations(statement.body)
        elif isinstance(statement, IfStatement):
            yield from _variable_declarations(statement.then_body)
            if statement.else_body is not None:
                yield from _variable_declarations(statement.else_body)
        elif isinstance(statement, ForStatement):
            if isinstance(statement.initializer, VariableDeclaration):
                yield statement.initializer
            yield from _variable_declarations(statement.body)
        elif isinstance(statement, WhileStatement):
            yield from _variable_declarations(statement.body)


def _expression_tree(expression: Expression) -> Iterator[Expression]:
    yield expression
    if isinstance(expression, BinaryExpression):
        yield from _expression_tree(expression.left)
        yield from _expression_tree(expression.right)
    elif isinstance(expression, UnaryExpression | ConversionExpression):
        yield from _expression_tree(expression.operand)
    elif isinstance(expression, VolatileLoadExpression):
        yield from _expression_tree(expression.pointer)
    elif isinstance(expression, AtomicLoadExpression):
        yield from _expression_tree(expression.pointer)
    elif isinstance(expression, AtomicExchangeExpression):
        yield from _expression_tree(expression.pointer)
        yield from _expression_tree(expression.value)
    elif isinstance(expression, AtomicCompareExchangeExpression):
        yield from _expression_tree(expression.pointer)
        yield from _expression_tree(expression.expected)
        yield from _expression_tree(expression.desired)
    elif isinstance(expression, AtomicFetchExpression):
        yield from _expression_tree(expression.pointer)
        yield from _expression_tree(expression.operand)
    elif isinstance(expression, CallExpression):
        if expression.callee is not None:
            yield from _expression_tree(expression.callee)
        for argument in expression.arguments:
            yield from _expression_tree(argument)
    elif isinstance(expression, StructLiteralExpression):
        for initializer in expression.fields:
            yield from _expression_tree(initializer.expression)
    elif isinstance(expression, ArrayLiteralExpression):
        for element in expression.elements:
            yield from _expression_tree(element)
    elif isinstance(expression, IndexExpression):
        yield from _expression_tree(expression.base)
        yield from _expression_tree(expression.index)
    elif isinstance(expression, FieldAccessExpression):
        yield from _expression_tree(expression.base)


def _block_expressions(block: Block) -> Iterator[Expression]:
    for statement in block.statements:
        if isinstance(statement, VariableDeclaration):
            yield from _expression_tree(statement.initializer)
        elif isinstance(statement, AssignmentStatement):
            yield from _expression_tree(statement.target)
            yield from _expression_tree(statement.expression)
        elif isinstance(statement, VolatileStoreStatement):
            yield from _expression_tree(statement.pointer)
            yield from _expression_tree(statement.value)
        elif isinstance(statement, AtomicStoreStatement):
            yield from _expression_tree(statement.pointer)
            yield from _expression_tree(statement.value)
        elif isinstance(statement, ExpressionStatement | ReturnStatement):
            yield from _expression_tree(statement.expression)
        elif isinstance(statement, BlockStatement):
            yield from _block_expressions(statement.body)
        elif isinstance(statement, IfStatement):
            yield from _expression_tree(statement.condition)
            yield from _block_expressions(statement.then_body)
            if statement.else_body is not None:
                yield from _block_expressions(statement.else_body)
        elif isinstance(statement, ForStatement):
            if statement.initializer is not None:
                yield from _block_expressions(Block((statement.initializer,)))
            if statement.condition is not None:
                yield from _expression_tree(statement.condition)
            if statement.update is not None:
                yield from _block_expressions(Block((statement.update,)))
            yield from _block_expressions(statement.body)
        elif isinstance(statement, WhileStatement):
            yield from _expression_tree(statement.condition)
            yield from _block_expressions(statement.body)


def _is_unsigned_integer(type_: Type) -> bool:
    type_ = unqualified(type_)
    return isinstance(type_, IntegerType) and not type_.signed


def _is_aggregate_type(type_: Type) -> bool:
    return isinstance(unqualified(type_), StructType | ArrayType)


def _integer_normalization(type_: Type) -> list[str]:
    type_ = unqualified(type_)
    if not isinstance(type_, IntegerType) or type_.width == 64:
        return []
    if type_.width == 32:
        if _is_unsigned_integer(type_):
            return ["mov eax, eax"]
        return ["movsxd rax, eax"]
    source_registers = {8: "al", 16: "ax"}
    try:
        source_register = source_registers[type_.width]
    except KeyError as error:
        raise TypeError(f"unsupported integer width: {type_.width}") from error
    instruction = "movzx" if _is_unsigned_integer(type_) else "movsx"
    return [f"{instruction} rax, {source_register}"]


def _normalize_expression_result(
    instructions: list[str],
    expression: Expression,
    analysis: Analysis,
) -> list[str]:
    return [*instructions, *_integer_normalization(analysis.type_of(expression))]


def generate(
    program: Program, analysis: Analysis | None = None, *, optimize: int = 0,
) -> str:
    """Generate Intel-syntax x86-64 assembly for a complete program."""

    if optimize not in (0, 1):
        raise ValueError("optimization level must be 0 or 1")
    if analysis is None:
        analysis = analyze(program)
    label_ids = count()
    functions = [
        _generate_function(
            function, label_ids, analysis,
            lower(function, analysis, optimize=1) if optimize else None,
        )
        for function in program.functions
        if isinstance(function, Function)
    ]
    externals = [
        f".extern {function.name}"
        for function in program.functions
        if isinstance(function, ExternalFunctionDeclaration)
    ]
    externals.extend(
        f".extern {declaration.name}"
        for declaration in program.globals
        if isinstance(declaration, ExternalGlobalDeclaration)
    )
    exports = [
        f".globl {function.name}"
        for function in program.functions
        if isinstance(function, Function) and function.export_abi is not None
    ]
    exports.extend(
        f".globl {declaration.name}"
        for declaration in program.globals
        if isinstance(declaration, GlobalVariableDeclaration)
        and declaration.export_abi is not None
    )
    global_sections = _generate_global_sections(program, analysis)
    entry_export = (
        [".globl main"]
        if any(
            isinstance(function, Function) and function.name == "main"
            for function in program.functions
        )
        else []
    )
    return "\n".join(
        [
            ".intel_syntax noprefix",
            *global_sections,
            ".text",
            *entry_export,
            *externals,
            *exports,
            *functions,
            "",
        ]
    )


def _generate_global_sections(program: Program, analysis: Analysis) -> list[str]:
    readonly: list[str] = []
    data: list[str] = []
    bss: list[str] = []
    directives = {8: ".byte", 16: ".word", 32: ".long", 64: ".quad"}
    for declaration in program.globals:
        if isinstance(declaration, ExternalGlobalDeclaration):
            continue
        type_ = analysis.resolve(declaration.type_syntax)
        alignment = analysis.alignment_of(type_)
        alignment_power = alignment.bit_length() - 1
        constant = analysis.global_constant(declaration.name)
        image = constant_image(constant, analysis)
        is_all_zero = not image.relocations and not any(image.data)
        target = (
            readonly if isinstance(type_, ConstType)
            else (bss if is_all_zero else data)
        )
        target.extend(
            [
                f".p2align {alignment_power}",
                f"{declaration.name}:",
            ]
        )
        if is_all_zero:
            target.append(f".zero {len(image.data)}")
        elif isinstance(constant, ScalarConstant):
            width = _memory_width(type_)
            target.append(f"{directives[width]} {constant.bits}")
        else:
            target.extend(_static_image_directives(image))

    for symbol, literal_bytes in analysis.literal_storage():
        readonly.append(f"{symbol}:")
        if literal_bytes:
            readonly.extend(_byte_directives(literal_bytes))
        else:
            # Keep an addressable section even when this is its only object.
            # This anchor is not an element of the zero-length array.
            readonly.append(".zero 1")

    sections: list[str] = []
    if readonly:
        sections.extend(['.section .rdata,"dr"', *readonly])
    if data:
        sections.extend([".data", *data])
    if bss:
        sections.extend([".bss", *bss])
    return sections


def _static_image_directives(image: StaticImage) -> list[str]:
    directives: list[str] = []
    cursor = 0
    for relocation in image.relocations:
        if relocation.offset < cursor or relocation.offset + 8 > len(image.data):
            raise TypeError("invalid or overlapping static relocation")
        directives.extend(_byte_directives(image.data[cursor : relocation.offset]))
        directives.append(
            f".quad {_relocation_expression(relocation.symbol, relocation.addend)}"
        )
        cursor = relocation.offset + 8
    directives.extend(_byte_directives(image.data[cursor:]))
    return directives


def _byte_directives(data: bytes) -> list[str]:
    return [
        ".byte " + ", ".join(str(byte) for byte in data[start : start + 16])
        for start in range(0, len(data), 16)
    ]


def _relocation_expression(symbol: str, addend: int) -> str:
    if addend == 0:
        return symbol
    signed_addend = addend if addend < 1 << 63 else addend - (1 << 64)
    operator = "+" if signed_addend > 0 else "-"
    return f"{symbol} {operator} {abs(signed_addend)}"


def _generate_function(
    function: Function,
    label_ids: Iterator[int],
    analysis: Analysis,
    graph: Graph | None = None,
) -> str:
    statements = function.body.statements
    allocator = _StackAllocator(analysis)
    return_type = analysis.resolve(function.return_type_syntax)
    hidden_return_offset = (
        allocator.allocate(PointerType(return_type))
        if _is_aggregate_type(return_type)
        else None
    )
    local_offsets: dict[object, int] = {
        parameter.name: allocator.allocate(analysis.resolve(parameter.type_syntax))
        for parameter in function.parameters
    }
    if hidden_return_offset is not None:
        local_offsets[_RETURN_POINTER_KEY] = hidden_return_offset
    if graph is None:
        declaration_offsets = [
            allocator.allocate(analysis.resolve(declaration.type_syntax))
            for declaration in _variable_declarations(function.body)
        ]
        expressions = _block_expressions(function.body)
        slot_offsets = iter(declaration_offsets)
        needs_call_frame = _block_contains_call(function.body)
    else:
        slots = {p: local_offsets[p.name] for p in graph.parameters}
        live_expressions = []
        for block in graph.blocks.values():
            for op in block.body:
                if op.target and op.target not in slots:
                    slots[op.target] = allocator.allocate(op.target.type)
                for value in op.inputs():
                    if value.slot and value.slot not in slots:
                        slots[value.slot] = allocator.allocate(value.slot.type)
                    live_expressions.append(value.source)
        expressions = iter(live_expressions)
        needs_call_frame = any(isinstance(e, CallExpression) for e in live_expressions)

    for expression in expressions:
        expression_type = analysis.type_of(expression)
        if _is_aggregate_type(expression_type) and isinstance(
            expression,
            StructLiteralExpression | ArrayLiteralExpression | CallExpression,
        ):
            local_offsets[id(expression)] = allocator.allocate(expression_type)
    instructions: list[str] = []
    needs_frame = bool(allocator.size) or needs_call_frame

    if needs_frame:
        instructions.extend(
            [
                "push rbp",
                "mov rbp, rsp",
            ]
        )
        if allocator.size:
            stack_size = ((allocator.size + 15) // 16) * 16
            instructions.append(f"sub rsp, {stack_size}")
        argument_shift = int(hidden_return_offset is not None)
        if hidden_return_offset is not None:
            instructions.append(f"mov qword ptr [rbp - {hidden_return_offset}], rdi")
        for index, parameter in enumerate(function.parameters):
            offset = local_offsets[parameter.name]
            argument_index = index + argument_shift
            if argument_index < len(_ARGUMENT_REGISTERS):
                register = _ARGUMENT_REGISTERS[argument_index]
                instructions.append(f"mov qword ptr [rbp - {offset}], {register}")
            else:
                incoming_offset = 16 + (argument_index - len(_ARGUMENT_REGISTERS)) * 8
                instructions.extend(
                    [
                        f"mov rax, qword ptr [rbp + {incoming_offset}]",
                        f"mov qword ptr [rbp - {offset}], rax",
                    ]
                )
        for parameter in function.parameters:
            parameter_type = analysis.resolve(parameter.type_syntax)
            if not _is_aggregate_type(parameter_type):
                continue
            offset = local_offsets[parameter.name]
            instructions.extend(
                [
                    f"mov rax, qword ptr [rbp - {offset}]",
                    _local_address(offset, register="rcx"),
                    *_copy_aggregate_value(analysis.size_of(parameter_type)),
                ]
            )

    if graph is not None:
        instructions.extend(
            _generate_graph(graph, slots, local_offsets, label_ids, needs_frame, analysis)
        )
        statements = ()

    for statement in statements:
        if isinstance(statement, ConstantDeclaration):
            continue
        if isinstance(statement, VariableDeclaration):
            offset = next(slot_offsets)
            declared_type = analysis.resolve(statement.type_syntax)
            instructions.extend(
                _generate_expression(
                    statement.initializer, local_offsets, analysis, label_ids
                )
            )
            if _is_aggregate_type(declared_type):
                instructions.extend(
                    [
                        _local_address(offset, register="rcx"),
                        *_copy_aggregate_value(analysis.size_of(declared_type)),
                    ]
                )
            else:
                instructions.append(f"mov qword ptr [rbp - {offset}], rax")
            local_offsets[statement.name] = offset
            continue

        if isinstance(statement, AssignmentStatement):
            instructions.extend(
                _generate_assignment(statement, local_offsets, analysis, label_ids)
            )
            continue

        if isinstance(statement, VolatileStoreStatement):
            instructions.extend(
                _generate_volatile_store(
                    statement,
                    local_offsets,
                    analysis,
                    label_ids,
                )
            )
            continue

        if isinstance(statement, AtomicStoreStatement):
            instructions.extend(
                _generate_atomic_store(
                    statement,
                    local_offsets,
                    analysis,
                    label_ids,
                )
            )
            continue

        if isinstance(statement, FenceStatement):
            instructions.extend(_generate_fence(statement))
            continue

        if isinstance(statement, ExpressionStatement):
            instructions.extend(
                _generate_expression(
                    statement.expression, local_offsets, analysis, label_ids
                )
            )
            continue

        if isinstance(statement, BlockStatement):
            instructions.extend(
                _generate_control_flow_block(
                    statement.body,
                    local_offsets,
                    label_ids,
                    slot_offsets,
                    needs_frame,
                    break_label=None,
                    continue_label=None,
                    analysis=analysis,
                )
            )
            continue

        if isinstance(statement, IfStatement):
            instructions.extend(
                _generate_if_statement(
                    statement,
                    local_offsets,
                    label_ids,
                    slot_offsets,
                    needs_frame,
                    break_label=None,
                    continue_label=None,
                    analysis=analysis,
                )
            )
            continue

        if isinstance(statement, ForStatement):
            instructions.extend(
                _generate_for_statement(
                    statement, local_offsets, label_ids, slot_offsets,
                    needs_frame, analysis,
                )
            )
            continue
        if isinstance(statement, WhileStatement):
            instructions.extend(
                _generate_while_statement(
                    statement,
                    local_offsets,
                    label_ids,
                    slot_offsets,
                    needs_frame,
                    analysis,
                )
            )
            continue

        if isinstance(statement, ReturnStatement):
            instructions.extend(
                _generate_return(
                    statement,
                    local_offsets,
                    needs_frame,
                    analysis,
                    label_ids,
                )
            )
            continue

        raise TypeError(f"unsupported statement: {type(statement).__name__}")

    body = "\n".join(
        instruction if instruction.endswith(":") else f"    {instruction}"
        for instruction in instructions
    )

    return "\n".join([f"{function.name}:", body])


class _IROffsets(dict[object, int]):
    """Per-instruction lexical frame and folded subexpression values."""

    def __init__(self, base: dict[object, int], folded: dict[int, ScalarConstant]):
        super().__init__(base)
        self.folded = folded


def _generate_graph(
    graph: Graph,
    slots: dict[Slot, int],
    base: dict[object, int],
    label_ids: Iterator[int],
    needs_frame: bool,
    analysis: Analysis,
) -> list[str]:
    """Emit CFG edges directly, reusing the reference ABI and expression selector."""
    labels = {i: f".Lbb{next(label_ids)}" for i in graph.blocks}
    order = list(graph.blocks)
    result = []
    for pos, index in enumerate(order):
        block = graph.blocks[index]
        next_block = order[pos + 1] if pos + 1 < len(order) else None
        result.append(f"{labels[index]}:")
        for op in block.body:
            offsets = _IROffsets(base, op.folded)
            for value in op.inputs():
                if value.slot:
                    offsets[value.slot.name] = slots[value.slot]
            if op.opcode == "branch":
                result.extend(
                    _generate_expression(op.roots[0].source, offsets, analysis, label_ids)
                )
                yes, no = block.successors
                result.append("test rax, rax")
                if next_block == yes:
                    result.append(f"jz {labels[no]}")
                else:
                    result.append(f"jnz {labels[yes]}")
                    if next_block != no:
                        result.append(f"jmp {labels[no]}")
            else:
                # A declaration's initializer still sees the previous binding.
                if op.opcode == "set":
                    offsets[op.target.name] = slots[op.target]
                storage = (slots[op.target],) if op.opcode == "init" else ()
                result.extend(_generate_control_flow_block(
                    Block((op.source,)), offsets, label_ids, iter(storage), needs_frame,
                    None, None, analysis, new_scope=False,
                ))
        if len(block.successors) == 1 and block.successors[0] != next_block:
            result.append(f"jmp {labels[block.successors[0]]}")
        elif not block.successors and (
            not block.body or block.body[-1].opcode != "return"
        ):
            result.append("ud2")
    return result


def _block_contains_call(block: Block) -> bool:
    for statement in block.statements:
        if isinstance(statement, VariableDeclaration) and _expression_contains_call(
            statement.initializer
        ):
            return True
        if isinstance(statement, AssignmentStatement) and (
            _expression_contains_call(statement.target)
            or _expression_contains_call(statement.expression)
        ):
            return True
        if isinstance(statement, VolatileStoreStatement) and (
            _expression_contains_call(statement.pointer)
            or _expression_contains_call(statement.value)
        ):
            return True
        if isinstance(statement, AtomicStoreStatement) and (
            _expression_contains_call(statement.pointer)
            or _expression_contains_call(statement.value)
        ):
            return True
        if isinstance(statement, ExpressionStatement) and _expression_contains_call(
            statement.expression
        ):
            return True
        if isinstance(statement, ReturnStatement) and _expression_contains_call(
            statement.expression
        ):
            return True
        if isinstance(statement, BlockStatement) and _block_contains_call(
            statement.body
        ):
            return True
        if isinstance(statement, IfStatement):
            if _expression_contains_call(statement.condition):
                return True
            if _block_contains_call(statement.then_body):
                return True
            if statement.else_body is not None and _block_contains_call(
                statement.else_body
            ):
                return True
        if isinstance(statement, ForStatement):
            if statement.initializer is not None and _block_contains_call(
                Block((statement.initializer,))
            ):
                return True
            if statement.condition is not None and _expression_contains_call(
                statement.condition
            ):
                return True
            if statement.update is not None and _block_contains_call(
                Block((statement.update,))
            ):
                return True
            if _block_contains_call(statement.body):
                return True
        if isinstance(statement, WhileStatement):
            if _expression_contains_call(statement.condition):
                return True
            if _block_contains_call(statement.body):
                return True
    return False


def _expression_contains_call(expression: Expression) -> bool:
    if isinstance(expression, CallExpression):
        return True
    if isinstance(expression, BinaryExpression):
        return _expression_contains_call(expression.left) or _expression_contains_call(
            expression.right
        )
    if isinstance(expression, ConversionExpression | UnaryExpression):
        return _expression_contains_call(expression.operand)
    if isinstance(expression, VolatileLoadExpression):
        return _expression_contains_call(expression.pointer)
    if isinstance(expression, AtomicLoadExpression):
        return _expression_contains_call(expression.pointer)
    if isinstance(expression, AtomicExchangeExpression):
        return _expression_contains_call(
            expression.pointer
        ) or _expression_contains_call(expression.value)
    if isinstance(expression, AtomicCompareExchangeExpression):
        return (
            _expression_contains_call(expression.pointer)
            or _expression_contains_call(expression.expected)
            or _expression_contains_call(expression.desired)
        )
    if isinstance(expression, AtomicFetchExpression):
        return _expression_contains_call(
            expression.pointer
        ) or _expression_contains_call(expression.operand)
    if isinstance(expression, FieldAccessExpression):
        return _expression_contains_call(expression.base)
    if isinstance(expression, StructLiteralExpression):
        return any(
            _expression_contains_call(initializer.expression)
            for initializer in expression.fields
        )
    if isinstance(expression, ArrayLiteralExpression):
        return any(
            _expression_contains_call(element) for element in expression.elements
        )
    if isinstance(expression, IndexExpression):
        return _expression_contains_call(expression.base) or _expression_contains_call(
            expression.index
        )
    return False


def _memory_width(type_: Type) -> int:
    type_ = unqualified(type_)
    if isinstance(type_, PointerType | FunctionType):
        return 64
    if isinstance(type_, BoolType):
        return 8
    if isinstance(type_, IntegerType):
        return type_.width
    raise TypeError(f"unsupported memory type: {type(type_).__name__}")


def _load_from_address(type_: Type) -> list[str]:
    type_ = unqualified(type_)
    width = _memory_width(type_)
    if width == 64:
        return ["mov rax, qword ptr [rax]"]
    if width == 32:
        if _is_unsigned_integer(type_):
            return ["mov eax, dword ptr [rax]"]
        return ["movsxd rax, dword ptr [rax]"]
    size_names = {8: "byte", 16: "word"}
    try:
        size_name = size_names[width]
    except KeyError as error:
        raise TypeError(f"unsupported memory width: {width}") from error
    instruction = (
        "movzx"
        if isinstance(type_, BoolType) or _is_unsigned_integer(type_)
        else "movsx"
    )
    return [f"{instruction} rax, {size_name} ptr [rax]"]


def _store_to_address(type_: Type) -> str:
    width = _memory_width(type_)
    sizes_and_registers = {
        8: ("byte", "al"),
        16: ("word", "ax"),
        32: ("dword", "eax"),
        64: ("qword", "rax"),
    }
    try:
        size_name, source_register = sizes_and_registers[width]
    except KeyError as error:
        raise TypeError(f"unsupported memory width: {width}") from error
    return f"mov {size_name} ptr [rcx], {source_register}"


def _memory_operand(type_: Type, address_register: str) -> str:
    size_names = {8: "byte", 16: "word", 32: "dword", 64: "qword"}
    width = _memory_width(type_)
    try:
        size_name = size_names[width]
    except KeyError as error:
        raise TypeError(f"unsupported atomic memory width: {width}") from error
    return f"{size_name} ptr [{address_register}]"


def _register_for_width(register: str, type_: Type) -> str:
    registers = {
        "rax": {8: "al", 16: "ax", 32: "eax", 64: "rax"},
        "rdx": {8: "dl", 16: "dx", 32: "edx", 64: "rdx"},
        "r8": {8: "r8b", 16: "r8w", 32: "r8d", 64: "r8"},
    }
    width = _memory_width(type_)
    try:
        return registers[register][width]
    except KeyError as error:
        raise TypeError(
            f"unsupported atomic register {register!r} or width {width}"
        ) from error


def _atomic_alignment_guard(
    type_: Type,
    label_ids: Iterator[int],
    address_register: str = "rax",
) -> list[str]:
    alignment = _memory_width(type_) // 8
    if alignment == 1:
        return []
    aligned_label = f".Latomic_aligned_{next(label_ids)}"
    return [
        f"test {address_register}, {alignment - 1}",
        f"je {aligned_label}",
        "ud2",
        f"{aligned_label}:",
    ]


def _local_address(
    offset: int,
    field_offset: int = 0,
    register: str = "rax",
) -> str:
    displacement = field_offset - offset
    if displacement == 0:
        return f"lea {register}, [rbp]"
    operator = "+" if displacement > 0 else "-"
    return f"lea {register}, [rbp {operator} {abs(displacement)}]"


def _copy_aggregate_value(size: int) -> list[str]:
    instructions: list[str] = []
    offset = 0
    widths = (
        (8, "qword", "r10"),
        (4, "dword", "r10d"),
        (2, "word", "r10w"),
        (1, "byte", "r10b"),
    )
    for width, size_name, register in widths:
        while size - offset >= width:
            suffix = "" if offset == 0 else f" + {offset}"
            instructions.extend(
                [
                    f"mov {register}, {size_name} ptr [rax{suffix}]",
                    f"mov {size_name} ptr [rcx{suffix}], {register}",
                ]
            )
            offset += width
    return instructions


def _generate_struct_literal_into_local(
    expression: Expression,
    offset: int,
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
    field_base: int = 0,
) -> list[str]:
    if not isinstance(expression, StructLiteralExpression):
        raise TypeError("struct values currently require a struct literal initializer")
    struct_type = analysis.type_of(expression)
    if not isinstance(struct_type, StructType):
        raise TypeError("struct literal must have a struct type")
    layout = analysis.layout_of(struct_type)
    instructions: list[str] = []
    for initializer in expression.fields:
        field = layout.field(initializer.name)
        if field is None:
            raise TypeError(f"unknown struct field: {initializer.name}")
        destination_offset = field_base + field.offset
        if _is_aggregate_type(field.type):
            instructions.extend(
                [
                    *_generate_expression(
                        initializer.expression,
                        local_offsets,
                        analysis,
                        label_ids,
                    ),
                    _local_address(
                        offset,
                        destination_offset,
                        register="rcx",
                    ),
                    *_copy_aggregate_value(analysis.size_of(field.type)),
                ]
            )
            continue
        instructions.extend(
            [
                _local_address(offset, destination_offset),
                "push rax",
                *_generate_expression(
                    initializer.expression,
                    local_offsets,
                    analysis,
                    label_ids,
                    stack_depth=1,
                ),
                "pop rcx",
                _store_to_address(field.type),
            ]
        )
    instructions.append(_local_address(offset, field_base))
    return instructions


def _generate_array_literal_into_local(
    expression: ArrayLiteralExpression,
    offset: int,
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
    stack_depth: int = 0,
) -> list[str]:
    array_type = analysis.type_of(expression)
    if not isinstance(array_type, ArrayType):
        raise TypeError("array literal must have an array type")
    element_type = array_type.element_type
    element_size = analysis.size_of(element_type)
    instructions: list[str] = []

    if expression.repeat_count is not None:
        if len(expression.elements) != 1:
            raise TypeError("array repetition must contain one element")
        instructions.extend(
            _generate_expression(
                expression.elements[0],
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            )
        )
        instructions.append("push rax")
        for index in range(array_type.length):
            destination_offset = index * element_size
            instructions.append("mov rax, qword ptr [rsp]")
            if _is_aggregate_type(element_type):
                instructions.extend(
                    [
                        _local_address(
                            offset,
                            destination_offset,
                            register="rcx",
                        ),
                        *_copy_aggregate_value(element_size),
                    ]
                )
            else:
                instructions.extend(
                    [
                        _local_address(
                            offset,
                            destination_offset,
                            register="rcx",
                        ),
                        _store_to_address(element_type),
                    ]
                )
        instructions.append("add rsp, 8")
        instructions.append(_local_address(offset))
        return instructions

    for index, element in enumerate(expression.elements):
        destination_offset = index * element_size
        instructions.extend(
            _generate_expression(
                element,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            )
        )
        if _is_aggregate_type(element_type):
            instructions.extend(
                [
                    _local_address(
                        offset,
                        destination_offset,
                        register="rcx",
                    ),
                    *_copy_aggregate_value(element_size),
                ]
            )
        else:
            instructions.extend(
                [
                    "push rax",
                    _local_address(
                        offset,
                        destination_offset,
                        register="rcx",
                    ),
                    "pop rax",
                    _store_to_address(element_type),
                ]
            )
    instructions.append(_local_address(offset))
    return instructions


def _generate_index_address(
    expression: IndexExpression,
    base_instructions: list[str],
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
    stack_depth: int,
) -> list[str]:
    base_type = analysis.type_of(expression.base)
    if isinstance(base_type, ArrayType):
        element_type = base_type.element_type
        in_bounds_label = f".Lindex_in_bounds{next(label_ids)}"
        bounds_check = [
            f"cmp rax, {base_type.length}",
            f"jb {in_bounds_label}",
            "ud2",
            f"{in_bounds_label}:",
        ]
    elif isinstance(base_type, PointerType):
        element_type = base_type.pointee
        bounds_check = []
    else:
        raise TypeError("index base must have an array or pointer type")
    element_size = analysis.size_of(element_type)
    scale = [] if element_size == 1 else [f"imul rax, {element_size}"]
    return [
        *base_instructions,
        "push rax",
        *_generate_expression(
            expression.index,
            local_offsets,
            analysis,
            label_ids,
            stack_depth + 1,
        ),
        *bounds_check,
        *scale,
        "pop rcx",
        "add rax, rcx",
    ]


def _generate_place_address(
    expression: Expression,
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
    stack_depth: int = 0,
) -> list[str]:
    if isinstance(expression, StringLiteral):
        return [f"lea rax, [rip + {analysis.literal_symbol(expression)}]"]
    if isinstance(expression, NameExpression):
        if analysis.is_global_reference(expression):
            return [f"lea rax, [rip + {expression.name}]"]
        try:
            offset = local_offsets[expression.name]
        except KeyError as error:
            raise TypeError(f"unknown variable: {expression.name}") from error
        return [_local_address(offset)]
    if isinstance(expression, IndexExpression):
        base_type = analysis.type_of(expression.base)
        if isinstance(base_type, ArrayType):
            base_instructions = _generate_place_address(
                expression.base, local_offsets, analysis, label_ids, stack_depth
            )
        elif isinstance(base_type, PointerType):
            base_instructions = _generate_expression(
                expression.base, local_offsets, analysis, label_ids, stack_depth
            )
        else:
            raise TypeError("index base must have an array or pointer type")
        return _generate_index_address(
            expression,
            base_instructions,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        )
    if isinstance(expression, FieldAccessExpression):
        base_type = analysis.type_of(expression.base)
        if not isinstance(base_type, StructType):
            raise TypeError("field base must have a struct type")
        field = analysis.field_of(base_type, expression.field)
        if field is None:
            raise TypeError(f"unknown struct field: {expression.field}")
        instructions = _generate_place_address(
            expression.base,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        )
        if field.offset:
            instructions.append(f"add rax, {field.offset}")
        return instructions
    if (
        isinstance(expression, UnaryExpression)
        and expression.operator is UnaryOperator.DEREFERENCE
    ):
        return _generate_expression(
            expression.operand,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        )
    raise TypeError(f"unsupported storage location: {type(expression).__name__}")


def _generate_assignment(
    statement: AssignmentStatement,
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
) -> list[str]:
    target_type = analysis.type_of(statement.target)
    if (
        isinstance(statement.target, NameExpression)
        and not analysis.is_global_reference(statement.target)
        and not isinstance(target_type, StructType | ArrayType)
    ):
        try:
            offset = local_offsets[statement.target.name]
        except KeyError as error:
            raise TypeError(f"unknown variable: {statement.target.name}") from error
        return [
            *_generate_expression(
                statement.expression,
                local_offsets,
                analysis,
                label_ids,
            ),
            f"mov qword ptr [rbp - {offset}], rax",
        ]
    if isinstance(
        statement.target, NameExpression | FieldAccessExpression | IndexExpression
    ) or (
        isinstance(statement.target, UnaryExpression)
        and statement.target.operator is UnaryOperator.DEREFERENCE
    ):
        instructions = [
            *_generate_place_address(
                statement.target,
                local_offsets,
                analysis,
                label_ids,
            ),
            "push rax",
            *_generate_expression(
                statement.expression,
                local_offsets,
                analysis,
                label_ids,
                stack_depth=1,
            ),
            "pop rcx",
        ]
        if _is_aggregate_type(target_type):
            return [
                *instructions,
                *_copy_aggregate_value(analysis.size_of(target_type)),
            ]
        return [*instructions, _store_to_address(target_type)]
    raise TypeError(f"unsupported assignment target: {type(statement.target).__name__}")


def _generate_volatile_store(
    statement: VolatileStoreStatement,
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
) -> list[str]:
    pointer_type = analysis.type_of(statement.pointer)
    if not isinstance(pointer_type, PointerType):
        raise TypeError("volatile store requires a pointer")
    return [
        *_generate_expression(
            statement.pointer,
            local_offsets,
            analysis,
            label_ids,
        ),
        "push rax",
        *_generate_expression(
            statement.value,
            local_offsets,
            analysis,
            label_ids,
            stack_depth=1,
        ),
        "pop rcx",
        _store_to_address(pointer_type.pointee),
    ]


def _generate_atomic_store(
    statement: AtomicStoreStatement,
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
) -> list[str]:
    pointer_type = analysis.type_of(statement.pointer)
    if not isinstance(pointer_type, PointerType):
        raise TypeError("atomic store requires a pointer")
    pointee_type = pointer_type.pointee
    instructions = [
        *_generate_expression(
            statement.pointer,
            local_offsets,
            analysis,
            label_ids,
        ),
        "push rax",
        *_generate_expression(
            statement.value,
            local_offsets,
            analysis,
            label_ids,
            stack_depth=1,
        ),
        "pop rcx",
        *_atomic_alignment_guard(
            pointee_type,
            label_ids,
            address_register="rcx",
        ),
    ]
    if statement.order is MemoryOrder.SEQ_CST:
        return [
            *instructions,
            f"xchg {_memory_operand(pointee_type, 'rcx')}, "
            f"{_register_for_width('rax', pointee_type)}",
        ]
    return [*instructions, _store_to_address(pointee_type)]


def _generate_fence(statement: FenceStatement) -> list[str]:
    order = statement.order.name.lower()
    if statement.kind is FenceKind.COMPILER:
        return [f"# compiler_fence {order}"]
    if statement.order is MemoryOrder.SEQ_CST:
        return ["mfence"]
    return [f"# thread_fence {order} (no x86-64 instruction required)"]


def _generate_atomic_load(
    expression: AtomicLoadExpression,
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
    stack_depth: int,
) -> list[str]:
    pointer_type = analysis.type_of(expression.pointer)
    if not isinstance(pointer_type, PointerType):
        raise TypeError("atomic load requires a pointer")
    return [
        *_generate_expression(
            expression.pointer,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        ),
        *_atomic_alignment_guard(pointer_type.pointee, label_ids),
        *_load_from_address(pointer_type.pointee),
    ]


def _generate_atomic_exchange(
    expression: AtomicExchangeExpression,
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
    stack_depth: int,
) -> list[str]:
    pointer_type = analysis.type_of(expression.pointer)
    if not isinstance(pointer_type, PointerType):
        raise TypeError("atomic exchange requires a pointer")
    pointee_type = pointer_type.pointee
    return [
        *_generate_expression(
            expression.pointer,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        ),
        "push rax",
        *_generate_expression(
            expression.value,
            local_offsets,
            analysis,
            label_ids,
            stack_depth + 1,
        ),
        "pop rcx",
        *_atomic_alignment_guard(
            pointee_type,
            label_ids,
            address_register="rcx",
        ),
        f"xchg {_memory_operand(pointee_type, 'rcx')}, "
        f"{_register_for_width('rax', pointee_type)}",
        *_integer_normalization(pointee_type),
    ]


def _generate_atomic_compare_exchange(
    expression: AtomicCompareExchangeExpression,
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
    stack_depth: int,
) -> list[str]:
    pointer_type = analysis.type_of(expression.pointer)
    if not isinstance(pointer_type, PointerType):
        raise TypeError("atomic compare-exchange requires a pointer")
    pointee_type = pointer_type.pointee
    return [
        *_generate_expression(
            expression.pointer,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        ),
        "push rax",
        *_generate_expression(
            expression.expected,
            local_offsets,
            analysis,
            label_ids,
            stack_depth + 1,
        ),
        "push rax",
        *_generate_expression(
            expression.desired,
            local_offsets,
            analysis,
            label_ids,
            stack_depth + 2,
        ),
        "mov rdx, rax",
        "pop rax",
        "pop rcx",
        *_atomic_alignment_guard(
            pointee_type,
            label_ids,
            address_register="rcx",
        ),
        f"lock cmpxchg {_memory_operand(pointee_type, 'rcx')}, "
        f"{_register_for_width('rdx', pointee_type)}",
        *_integer_normalization(pointee_type),
    ]


def _generate_atomic_fetch(
    expression: AtomicFetchExpression,
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
    stack_depth: int,
) -> list[str]:
    pointer_type = analysis.type_of(expression.pointer)
    if not isinstance(pointer_type, PointerType):
        raise TypeError("atomic fetch operation requires a pointer")
    pointee_type = pointer_type.pointee
    instructions = [
        *_generate_expression(
            expression.pointer,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        ),
        "push rax",
        *_generate_expression(
            expression.operand,
            local_offsets,
            analysis,
            label_ids,
            stack_depth + 1,
        ),
        "pop rcx",
        *_atomic_alignment_guard(
            pointee_type,
            label_ids,
            address_register="rcx",
        ),
    ]
    if expression.operator in {
        AtomicFetchOperator.ADD,
        AtomicFetchOperator.SUBTRACT,
    }:
        if expression.operator is AtomicFetchOperator.SUBTRACT:
            instructions.append("neg rax")
        return [
            *instructions,
            f"lock xadd {_memory_operand(pointee_type, 'rcx')}, "
            f"{_register_for_width('rax', pointee_type)}",
            *_integer_normalization(pointee_type),
        ]

    operations = {
        AtomicFetchOperator.BITWISE_AND: "and",
        AtomicFetchOperator.BITWISE_OR: "or",
        AtomicFetchOperator.BITWISE_XOR: "xor",
    }
    retry_label = f".Latomic_fetch_retry_{next(label_ids)}"
    return [
        *instructions,
        "mov rdx, rax",
        "mov rax, rcx",
        *_load_from_address(pointee_type),
        f"{retry_label}:",
        "mov r8, rax",
        f"{operations[expression.operator]} r8, rdx",
        f"lock cmpxchg {_memory_operand(pointee_type, 'rcx')}, "
        f"{_register_for_width('r8', pointee_type)}",
        f"jne {retry_label}",
        *_integer_normalization(pointee_type),
    ]


def _generate_return(
    statement: ReturnStatement,
    local_offsets: dict[object, int],
    needs_frame: bool,
    analysis: Analysis,
    label_ids: Iterator[int],
) -> list[str]:
    instructions = _generate_expression(
        statement.expression,
        local_offsets,
        analysis,
        label_ids,
    )
    return_type = analysis.type_of(statement.expression)
    if _is_aggregate_type(return_type):
        try:
            return_pointer_offset = local_offsets[_RETURN_POINTER_KEY]
        except KeyError as error:
            raise TypeError("missing hidden aggregate return pointer") from error
        instructions.extend(
            [
                f"mov rcx, qword ptr [rbp - {return_pointer_offset}]",
                *_copy_aggregate_value(analysis.size_of(return_type)),
                "mov rax, rcx",
            ]
        )
    if needs_frame:
        instructions.extend(
            [
                "mov rsp, rbp",
                "pop rbp",
            ]
        )
    instructions.append("ret")
    return instructions


def _generate_control_flow_block(
    block: Block,
    local_offsets: dict[object, int],
    label_ids: Iterator[int],
    slot_offsets: Iterator[int],
    needs_frame: bool,
    break_label: str | None,
    continue_label: str | None,
    analysis: Analysis,
    *,
    new_scope: bool = True,
) -> list[str]:
    block_offsets = local_offsets.copy() if new_scope else local_offsets
    instructions: list[str] = []
    for statement in block.statements:
        if isinstance(statement, ConstantDeclaration):
            continue
        if isinstance(statement, VariableDeclaration):
            offset = next(slot_offsets)
            declared_type = analysis.resolve(statement.type_syntax)
            instructions.extend(
                _generate_expression(
                    statement.initializer, block_offsets, analysis, label_ids
                )
            )
            if _is_aggregate_type(declared_type):
                instructions.extend(
                    [
                        _local_address(offset, register="rcx"),
                        *_copy_aggregate_value(analysis.size_of(declared_type)),
                    ]
                )
            else:
                instructions.append(f"mov qword ptr [rbp - {offset}], rax")
            block_offsets[statement.name] = offset
            continue
        if isinstance(statement, AssignmentStatement):
            instructions.extend(
                _generate_assignment(statement, block_offsets, analysis, label_ids)
            )
            continue
        if isinstance(statement, VolatileStoreStatement):
            instructions.extend(
                _generate_volatile_store(
                    statement,
                    block_offsets,
                    analysis,
                    label_ids,
                )
            )
            continue
        if isinstance(statement, AtomicStoreStatement):
            instructions.extend(
                _generate_atomic_store(
                    statement,
                    block_offsets,
                    analysis,
                    label_ids,
                )
            )
            continue
        if isinstance(statement, FenceStatement):
            instructions.extend(_generate_fence(statement))
            continue
        if isinstance(statement, ExpressionStatement):
            instructions.extend(
                _generate_expression(
                    statement.expression, block_offsets, analysis, label_ids
                )
            )
            continue
        if isinstance(statement, BlockStatement):
            instructions.extend(
                _generate_control_flow_block(
                    statement.body,
                    block_offsets,
                    label_ids,
                    slot_offsets,
                    needs_frame,
                    break_label,
                    continue_label,
                    analysis,
                )
            )
            continue
        if isinstance(statement, IfStatement):
            instructions.extend(
                _generate_if_statement(
                    statement,
                    block_offsets,
                    label_ids,
                    slot_offsets,
                    needs_frame,
                    break_label,
                    continue_label,
                    analysis,
                )
            )
            continue
        if isinstance(statement, BreakStatement):
            if break_label is None:
                raise TypeError("break statement outside loop")
            instructions.append(f"jmp {break_label}")
            continue
        if isinstance(statement, ContinueStatement):
            if continue_label is None:
                raise TypeError("continue statement outside loop")
            instructions.append(f"jmp {continue_label}")
            continue
        if isinstance(statement, ForStatement):
            instructions.extend(
                _generate_for_statement(
                    statement, block_offsets, label_ids, slot_offsets,
                    needs_frame, analysis,
                )
            )
            continue
        if isinstance(statement, WhileStatement):
            instructions.extend(
                _generate_while_statement(
                    statement,
                    block_offsets,
                    label_ids,
                    slot_offsets,
                    needs_frame,
                    analysis,
                )
            )
            continue
        if isinstance(statement, ReturnStatement):
            instructions.extend(
                _generate_return(
                    statement,
                    block_offsets,
                    needs_frame,
                    analysis,
                    label_ids,
                )
            )
            continue
        raise TypeError(
            f"unsupported control-flow statement: {type(statement).__name__}"
        )
    return instructions


def _generate_if_statement(
    statement: IfStatement,
    local_offsets: dict[object, int],
    label_ids: Iterator[int],
    slot_offsets: Iterator[int],
    needs_frame: bool,
    break_label: str | None,
    continue_label: str | None,
    analysis: Analysis,
) -> list[str]:
    label_id = next(label_ids)
    else_label = f".Lelse{label_id}"
    end_label = f".Lend{label_id}"
    false_label = else_label if statement.else_body is not None else end_label
    instructions = [
        *_generate_expression(statement.condition, local_offsets, analysis, label_ids),
        "cmp rax, 0",
        f"je {false_label}",
        *_generate_control_flow_block(
            statement.then_body,
            local_offsets,
            label_ids,
            slot_offsets,
            needs_frame,
            break_label,
            continue_label,
            analysis,
        ),
    ]
    if statement.else_body is not None:
        instructions.extend([f"jmp {end_label}", f"{else_label}:"])
        instructions.extend(
            _generate_control_flow_block(
                statement.else_body,
                local_offsets,
                label_ids,
                slot_offsets,
                needs_frame,
                break_label,
                continue_label,
                analysis,
            )
        )
    instructions.append(f"{end_label}:")
    return instructions


def _generate_for_statement(
    statement: ForStatement,
    local_offsets: dict[object, int],
    label_ids: Iterator[int],
    slot_offsets: Iterator[int],
    needs_frame: bool,
    analysis: Analysis,
) -> list[str]:
    label_id = next(label_ids)
    condition_label = f".Lfor_condition{label_id}"
    update_label = f".Lfor_update{label_id}"
    end_label = f".Lfor_end{label_id}"
    loop_offsets = local_offsets.copy()
    instructions: list[str] = []
    if statement.initializer is not None:
        instructions.extend(
            _generate_control_flow_block(
                Block((statement.initializer,)), loop_offsets, label_ids,
                slot_offsets, needs_frame, None, None, analysis, new_scope=False,
            )
        )
    instructions.append(f"{condition_label}:")
    if statement.condition is not None:
        instructions.extend(
            _generate_expression(
                statement.condition, loop_offsets, analysis, label_ids,
            )
        )
        instructions.extend(["cmp rax, 0", f"je {end_label}"])
    instructions.extend(
        _generate_control_flow_block(
            statement.body, loop_offsets, label_ids, slot_offsets, needs_frame,
            break_label=end_label, continue_label=update_label, analysis=analysis,
        )
    )
    instructions.append(f"{update_label}:")
    if statement.update is not None:
        instructions.extend(
            _generate_control_flow_block(
                Block((statement.update,)), loop_offsets, label_ids,
                slot_offsets, needs_frame, None, None, analysis, new_scope=False,
            )
        )
    instructions.extend([f"jmp {condition_label}", f"{end_label}:"])
    return instructions


def _generate_while_statement(
    statement: WhileStatement,
    local_offsets: dict[object, int],
    label_ids: Iterator[int],
    slot_offsets: Iterator[int],
    needs_frame: bool,
    analysis: Analysis,
) -> list[str]:
    label_id = next(label_ids)
    while_label = f".Lwhile{label_id}"
    end_label = f".Lend{label_id}"
    return [
        f"{while_label}:",
        *_generate_expression(statement.condition, local_offsets, analysis, label_ids),
        "cmp rax, 0",
        f"je {end_label}",
        *_generate_control_flow_block(
            statement.body,
            local_offsets,
            label_ids,
            slot_offsets,
            needs_frame,
            break_label=end_label,
            continue_label=while_label,
            analysis=analysis,
        ),
        f"jmp {while_label}",
        f"{end_label}:",
    ]


def _generate_win64_call(
    expression: CallExpression,
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
    stack_depth: int,
) -> list[str]:
    result_type = analysis.type_of(expression)
    if _is_aggregate_type(result_type):
        raise TypeError("Win64 aggregate returns are not supported")

    instructions: list[str] = []
    for index, argument in enumerate(expression.arguments):
        instructions.extend(
            _generate_expression(
                argument,
                local_offsets,
                analysis,
                label_ids,
                stack_depth + index,
            )
        )
        instructions.append("push rax")

    argument_count = len(expression.arguments)
    if argument_count:
        instructions.append("mov r10, rsp")
    for index, register in enumerate(
        _WIN64_ARGUMENT_REGISTERS[: min(argument_count, 4)]
    ):
        source_offset = (argument_count - 1 - index) * 8
        source = (
            "qword ptr [r10]"
            if source_offset == 0
            else f"qword ptr [r10 + {source_offset}]"
        )
        instructions.append(f"mov {register}, {source}")

    stack_argument_count = max(0, argument_count - 4)
    call_slot_count = 4 + stack_argument_count
    needs_padding = (stack_depth + argument_count + call_slot_count) % 2
    call_space = (call_slot_count + needs_padding) * 8
    instructions.append(f"sub rsp, {call_space}")

    for index in range(4, argument_count):
        source_offset = (argument_count - 1 - index) * 8
        source = (
            "qword ptr [r10]"
            if source_offset == 0
            else f"qword ptr [r10 + {source_offset}]"
        )
        destination_offset = 32 + (index - 4) * 8
        instructions.extend(
            [
                f"mov rax, {source}",
                f"mov qword ptr [rsp + {destination_offset}], rax",
            ]
        )

    instructions.append(f"call {expression.name}")
    cleanup_size = argument_count * 8 + call_space
    instructions.append(f"add rsp, {cleanup_size}")
    if isinstance(result_type, BoolType):
        instructions.append("movzx rax, al")
    else:
        instructions.extend(_integer_normalization(result_type))
    return instructions


def _generate_expression(
    expression: Expression,
    local_offsets: dict[object, int],
    analysis: Analysis,
    label_ids: Iterator[int],
    stack_depth: int = 0,
) -> list[str]:
    if isinstance(local_offsets, _IROffsets):
        folded = local_offsets.folded.get(id(expression))
        if folded is not None:
            return [f"mov rax, {int(folded.value)}"]

    if isinstance(expression, FunctionReference):
        return [f"lea rax, [rip + {expression.name}]"]
    if isinstance(expression, StringLiteral):
        return [f"lea rax, [rip + {analysis.literal_symbol(expression)}]"]
    if isinstance(expression, IntegerLiteral | CharacterLiteral):
        return [f"mov rax, {expression.value}"]

    if isinstance(expression, BooleanLiteral):
        return [f"mov rax, {int(expression.value)}"]

    if isinstance(expression, LengthExpression):
        array = analysis.type_of(expression.operand)
        assert isinstance(array, ArrayType)
        return [f"mov rax, {array.length}"]

    if isinstance(expression, LayoutQueryExpression):
        queried_type = analysis.resolve(expression.type_syntax)
        value = (
            analysis.size_of(queried_type)
            if expression.operator is LayoutOperator.SIZEOF
            else analysis.alignment_of(queried_type)
        )
        return [f"mov rax, {value}"]

    if isinstance(expression, VolatileLoadExpression):
        pointer_type = analysis.type_of(expression.pointer)
        if not isinstance(pointer_type, PointerType):
            raise TypeError("volatile load requires a pointer")
        return [
            *_generate_expression(
                expression.pointer,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            *_load_from_address(pointer_type.pointee),
        ]

    if isinstance(expression, AtomicLoadExpression):
        return _generate_atomic_load(
            expression,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        )

    if isinstance(expression, AtomicExchangeExpression):
        return _generate_atomic_exchange(
            expression,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        )

    if isinstance(expression, AtomicCompareExchangeExpression):
        return _generate_atomic_compare_exchange(
            expression,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        )

    if isinstance(expression, AtomicFetchExpression):
        return _generate_atomic_fetch(
            expression,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        )

    if isinstance(expression, ArrayLiteralExpression):
        try:
            offset = local_offsets[id(expression)]
        except KeyError as error:
            raise TypeError("missing stack storage for array literal") from error
        return _generate_array_literal_into_local(
            expression,
            offset,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        )

    if isinstance(expression, StructLiteralExpression):
        try:
            offset = local_offsets[id(expression)]
        except KeyError as error:
            raise TypeError("missing stack storage for struct literal") from error
        return _generate_struct_literal_into_local(
            expression,
            offset,
            local_offsets,
            analysis,
            label_ids,
        )

    if isinstance(expression, NameExpression):
        expression_type = analysis.type_of(expression)
        constant = analysis.constant_reference(expression)
        if constant is not None:
            return [f"mov rax, {int(constant.value)}"]
        if analysis.is_global_reference(expression):
            instructions = [f"lea rax, [rip + {expression.name}]"]
            if _is_aggregate_type(expression_type):
                return instructions
            return [*instructions, *_load_from_address(expression_type)]
        try:
            offset = local_offsets[expression.name]
        except KeyError as error:
            raise TypeError(f"unknown variable: {expression.name}") from error
        if _is_aggregate_type(expression_type):
            return [_local_address(offset)]
        return [
            f"mov rax, qword ptr [rbp - {offset}]",
            *_integer_normalization(expression_type),
        ]

    if isinstance(expression, IndexExpression):
        element_type = analysis.type_of(expression)
        instructions = _generate_index_address(
            expression,
            _generate_expression(
                expression.base,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        )
        if _is_aggregate_type(element_type):
            return instructions
        return [*instructions, *_load_from_address(element_type)]

    if isinstance(expression, FieldAccessExpression):
        field_type = analysis.type_of(expression)
        instructions = _generate_expression(
            expression.base,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        )
        base_type = analysis.type_of(expression.base)
        if not isinstance(base_type, StructType):
            raise TypeError("field base must have a struct type")
        field = analysis.field_of(base_type, expression.field)
        if field is None:
            raise TypeError(f"unknown struct field: {expression.field}")
        if field.offset:
            instructions.append(f"add rax, {field.offset}")
        if _is_aggregate_type(field_type):
            return instructions
        return [*instructions, *_load_from_address(field_type)]

    if isinstance(expression, CallExpression):
        if expression.callee is None and analysis.function_abi(expression.name) == "win64":
            return _generate_win64_call(
                expression,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            )
        instructions = []
        # Capture the target once before any nested argument calls. Its saved
        # slot sits below the arguments and contributes to the alignment depth.
        indirect = expression.callee is not None
        if expression.callee is not None:
            instructions.extend(_generate_expression(
                expression.callee, local_offsets, analysis, label_ids, stack_depth,
            ))
            instructions.append("push rax")
            stack_depth += 1
        call = "call r11" if indirect else f"call {expression.name}"
        result_type = analysis.type_of(expression)
        has_hidden_return = _is_aggregate_type(result_type)
        if has_hidden_return:
            try:
                result_offset = local_offsets[id(expression)]
            except KeyError as error:
                raise TypeError("missing stack storage for aggregate call") from error
            instructions.extend([_local_address(result_offset), "push rax"])
        for index, argument in enumerate(expression.arguments):
            instructions.extend(
                _generate_expression(
                    argument,
                    local_offsets,
                    analysis,
                    label_ids,
                    stack_depth + index + int(has_hidden_return),
                )
            )
            instructions.append("push rax")
        argument_count = len(expression.arguments) + int(has_hidden_return)
        register_count = min(argument_count, len(_ARGUMENT_REGISTERS))
        if argument_count <= len(_ARGUMENT_REGISTERS):
            for register in reversed(_ARGUMENT_REGISTERS[:register_count]):
                instructions.append(f"pop {register}")
            if indirect:
                instructions.append("mov r11, qword ptr [rsp]")
            if stack_depth % 2:
                instructions.append("sub rsp, 8")
            instructions.append(call)
            cleanup = (stack_depth % 2 + int(indirect)) * 8
            if cleanup:
                instructions.append(f"add rsp, {cleanup}")
            if has_hidden_return:
                instructions.append(_local_address(result_offset))
            return instructions

        instructions.append("mov r10, rsp")
        for index, register in enumerate(_ARGUMENT_REGISTERS):
            source_offset = (argument_count - 1 - index) * 8
            instructions.append(f"mov {register}, qword ptr [r10 + {source_offset}]")

        stack_argument_count = argument_count - len(_ARGUMENT_REGISTERS)
        temporary_slot_count = argument_count + stack_argument_count
        needs_padding = (stack_depth + temporary_slot_count) % 2
        if needs_padding:
            instructions.append("sub rsp, 8")
        for index in reversed(range(len(_ARGUMENT_REGISTERS), argument_count)):
            source_offset = (argument_count - 1 - index) * 8
            source = (
                "qword ptr [r10]"
                if source_offset == 0
                else f"qword ptr [r10 + {source_offset}]"
            )
            instructions.extend([f"mov rax, {source}", "push rax"])
        if indirect:
            instructions.append(f"mov r11, qword ptr [r10 + {argument_count * 8}]")
        instructions.append(call)
        cleanup_size = (temporary_slot_count + needs_padding + int(indirect)) * 8
        instructions.append(f"add rsp, {cleanup_size}")
        if has_hidden_return:
            instructions.append(_local_address(result_offset))
        return instructions

    if isinstance(expression, ConversionExpression) and expression.operator in {
        ConversionOperator.BITCAST,
        ConversionOperator.WIDEN,
        ConversionOperator.TRUNCATE,
        ConversionOperator.TO_ADDRESS,
        ConversionOperator.FROM_ADDRESS,
        ConversionOperator.PTRCAST,
    }:
        return _normalize_expression_result(
            _generate_expression(
                expression.operand,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            expression,
            analysis,
        )

    if (
        isinstance(expression, UnaryExpression)
        and expression.operator is UnaryOperator.ADDRESS_OF
    ):
        return _generate_place_address(
            expression.operand,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        )

    if (
        isinstance(expression, UnaryExpression)
        and expression.operator is UnaryOperator.DEREFERENCE
    ):
        instructions = _generate_expression(
            expression.operand,
            local_offsets,
            analysis,
            label_ids,
            stack_depth,
        )
        result_type = analysis.type_of(expression)
        if _is_aggregate_type(result_type):
            return instructions
        return [*instructions, *_load_from_address(result_type)]
    if (
        isinstance(expression, UnaryExpression)
        and expression.operator is UnaryOperator.NEGATE
    ):
        return _normalize_expression_result(
            [
                *_generate_expression(
                    expression.operand,
                    local_offsets,
                    analysis,
                    label_ids,
                    stack_depth,
                ),
                "neg rax",
            ],
            expression,
            analysis,
        )

    if (
        isinstance(expression, UnaryExpression)
        and expression.operator is UnaryOperator.BITWISE_NOT
    ):
        return _normalize_expression_result(
            [
                *_generate_expression(
                    expression.operand,
                    local_offsets,
                    analysis,
                    label_ids,
                    stack_depth,
                ),
                "not rax",
            ],
            expression,
            analysis,
        )

    if (
        isinstance(expression, UnaryExpression)
        and expression.operator is UnaryOperator.LOGICAL_NOT
    ):
        return [
            *_generate_expression(
                expression.operand,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            "cmp rax, 0",
            "sete al",
            "movzx rax, al",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.LOGICAL_AND
    ):
        label_id = next(label_ids)
        false_label = f".Llogical_false{label_id}"
        end_label = f".Llogical_end{label_id}"
        return [
            *_generate_expression(
                expression.left,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            "cmp rax, 0",
            f"je {false_label}",
            *_generate_expression(
                expression.right,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            f"jmp {end_label}",
            f"{false_label}:",
            "xor rax, rax",
            f"{end_label}:",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.LOGICAL_OR
    ):
        label_id = next(label_ids)
        true_label = f".Llogical_true{label_id}"
        end_label = f".Llogical_end{label_id}"
        return [
            *_generate_expression(
                expression.left,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            "cmp rax, 0",
            f"jne {true_label}",
            *_generate_expression(
                expression.right,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            f"jmp {end_label}",
            f"{true_label}:",
            "mov rax, 1",
            f"{end_label}:",
        ]

    if isinstance(expression, BinaryExpression) and expression.operator in {
        BinaryOperator.SHIFT_LEFT,
        BinaryOperator.SHIFT_RIGHT,
    }:
        instructions = [
            *_generate_expression(
                expression.left,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            "push rax",
            *_generate_expression(
                expression.right,
                local_offsets,
                analysis,
                label_ids,
                stack_depth + 1,
            ),
            "mov rcx, rax",
            "pop rax",
        ]
        result_type = analysis.type_of(expression)
        if not isinstance(result_type, IntegerType):
            raise TypeError("shift expression must have an integer type")
        width = result_type.width
        normalization = _integer_normalization(result_type)
        if expression.operator is BinaryOperator.SHIFT_LEFT:
            return [
                *instructions,
                "shl rax, cl",
                *normalization,
                "xor rdx, rdx",
                f"cmp rcx, {width}",
                "cmovae rax, rdx",
            ]
        if _is_unsigned_integer(result_type):
            return [
                *instructions,
                "shr rax, cl",
                *normalization,
                "xor rdx, rdx",
                f"cmp rcx, {width}",
                "cmovae rax, rdx",
            ]
        return [
            *instructions,
            "mov rdx, rax",
            "sar rdx, 63",
            "sar rax, cl",
            *normalization,
            f"cmp rcx, {width}",
            "cmovae rax, rdx",
        ]

    bitwise_instructions = {
        BinaryOperator.BITWISE_AND: "and",
        BinaryOperator.BITWISE_XOR: "xor",
        BinaryOperator.BITWISE_OR: "or",
    }
    if (
        isinstance(expression, BinaryExpression)
        and expression.operator in bitwise_instructions
    ):
        instruction = bitwise_instructions[expression.operator]
        return _normalize_expression_result(
            [
                *_generate_expression(
                    expression.left,
                    local_offsets,
                    analysis,
                    label_ids,
                    stack_depth,
                ),
                "push rax",
                *_generate_expression(
                    expression.right,
                    local_offsets,
                    analysis,
                    label_ids,
                    stack_depth + 1,
                ),
                "pop rcx",
                f"{instruction} rax, rcx",
            ],
            expression,
            analysis,
        )

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator in {BinaryOperator.ADD, BinaryOperator.SUBTRACT}
        and isinstance(analysis.type_of(expression.left), PointerType)
    ):
        pointer_type = analysis.type_of(expression.left)
        if not isinstance(pointer_type, PointerType):
            raise TypeError("pointer arithmetic requires a pointer left operand")
        element_size = analysis.size_of(pointer_type.pointee)
        scale = [] if element_size == 1 else [f"imul rax, {element_size}"]
        instructions = [
            *_generate_expression(
                expression.left,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            "push rax",
            *_generate_expression(
                expression.right,
                local_offsets,
                analysis,
                label_ids,
                stack_depth + 1,
            ),
            *scale,
            "pop rcx",
        ]
        if expression.operator is BinaryOperator.ADD:
            return [*instructions, "add rax, rcx"]
        return [*instructions, "sub rcx, rax", "mov rax, rcx"]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.ADD
    ):
        return _normalize_expression_result(
            [
                *_generate_expression(
                    expression.left,
                    local_offsets,
                    analysis,
                    label_ids,
                    stack_depth,
                ),
                "push rax",
                *_generate_expression(
                    expression.right,
                    local_offsets,
                    analysis,
                    label_ids,
                    stack_depth + 1,
                ),
                "pop rcx",
                "add rax, rcx",
            ],
            expression,
            analysis,
        )

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.SUBTRACT
    ):
        return _normalize_expression_result(
            [
                *_generate_expression(
                    expression.left,
                    local_offsets,
                    analysis,
                    label_ids,
                    stack_depth,
                ),
                "push rax",
                *_generate_expression(
                    expression.right,
                    local_offsets,
                    analysis,
                    label_ids,
                    stack_depth + 1,
                ),
                "pop rcx",
                "sub rcx, rax",
                "mov rax, rcx",
            ],
            expression,
            analysis,
        )

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.MULTIPLY
    ):
        return _normalize_expression_result(
            [
                *_generate_expression(
                    expression.left,
                    local_offsets,
                    analysis,
                    label_ids,
                    stack_depth,
                ),
                "push rax",
                *_generate_expression(
                    expression.right,
                    local_offsets,
                    analysis,
                    label_ids,
                    stack_depth + 1,
                ),
                "pop rcx",
                "imul rax, rcx",
            ],
            expression,
            analysis,
        )

    if isinstance(expression, BinaryExpression) and expression.operator in {
        BinaryOperator.DIVIDE,
        BinaryOperator.REMAINDER,
    }:
        instructions = [
            *_generate_expression(
                expression.left,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            "push rax",
            *_generate_expression(
                expression.right,
                local_offsets,
                analysis,
                label_ids,
                stack_depth + 1,
            ),
            "mov rcx, rax",
            "pop rax",
        ]
        result_type = analysis.type_of(expression)
        wants_remainder = expression.operator is BinaryOperator.REMAINDER
        result_move = ["mov rax, rdx"] if wants_remainder else []
        normalization = _integer_normalization(result_type)
        if _is_unsigned_integer(result_type):
            return [
                *instructions,
                "xor rdx, rdx",
                "div rcx",
                *result_move,
                *normalization,
            ]
        if result_type != I64:
            return [
                *instructions,
                "cqo",
                "idiv rcx",
                *result_move,
                *normalization,
            ]
        label_id = next(label_ids)
        divide_label = f".Ldivide{label_id}"
        end_label = f".Ldivide_end{label_id}"
        overflow_result = ["xor rax, rax"] if wants_remainder else []
        return [
            *instructions,
            "mov rdx, 9223372036854775808",
            "cmp rax, rdx",
            f"jne {divide_label}",
            "cmp rcx, -1",
            f"jne {divide_label}",
            *overflow_result,
            f"jmp {end_label}",
            f"{divide_label}:",
            "cqo",
            "idiv rcx",
            *result_move,
            f"{end_label}:",
        ]

    signed_relational_instructions = {
        BinaryOperator.LESS: "setl",
        BinaryOperator.LESS_EQUAL: "setle",
        BinaryOperator.GREATER: "setg",
        BinaryOperator.GREATER_EQUAL: "setge",
    }
    unsigned_relational_instructions = {
        BinaryOperator.LESS: "setb",
        BinaryOperator.LESS_EQUAL: "setbe",
        BinaryOperator.GREATER: "seta",
        BinaryOperator.GREATER_EQUAL: "setae",
    }
    if (
        isinstance(expression, BinaryExpression)
        and expression.operator in signed_relational_instructions
    ):
        instructions = (
            unsigned_relational_instructions
            if _is_unsigned_integer(analysis.type_of(expression.left))
            else signed_relational_instructions
        )
        return [
            *_generate_expression(
                expression.left,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            "push rax",
            *_generate_expression(
                expression.right,
                local_offsets,
                analysis,
                label_ids,
                stack_depth + 1,
            ),
            "pop rcx",
            "cmp rcx, rax",
            f"{instructions[expression.operator]} al",
            "movzx rax, al",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.EQUAL
    ):
        return [
            *_generate_expression(
                expression.left,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            "push rax",
            *_generate_expression(
                expression.right,
                local_offsets,
                analysis,
                label_ids,
                stack_depth + 1,
            ),
            "pop rcx",
            "cmp rcx, rax",
            "sete al",
            "movzx rax, al",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.NOT_EQUAL
    ):
        return [
            *_generate_expression(
                expression.left,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            "push rax",
            *_generate_expression(
                expression.right,
                local_offsets,
                analysis,
                label_ids,
                stack_depth + 1,
            ),
            "pop rcx",
            "cmp rcx, rax",
            "setne al",
            "movzx rax, al",
        ]

    raise TypeError(f"unsupported expression: {type(expression).__name__}")
