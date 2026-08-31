"""Generate textual x86-64 assembly from a MyLang syntax tree."""

from collections.abc import Iterator
from itertools import count

from compiler.ast import (
    AssignmentStatement,
    BinaryExpression,
    BinaryOperator,
    Block,
    BlockStatement,
    BooleanLiteral,
    BreakStatement,
    CallExpression,
    ContinueStatement,
    ConversionExpression,
    ConversionOperator,
    Expression,
    ExpressionStatement,
    Function,
    IfStatement,
    IntegerLiteral,
    NameExpression,
    Program,
    ReturnStatement,
    UnaryExpression,
    UnaryOperator,
    VariableDeclaration,
    WhileStatement,
)
from compiler.types import BoolType, I64, IntegerType, PointerType, Type
from compiler.semantic import Analysis, analyze

_ARGUMENT_REGISTERS = ("rdi", "rsi", "rdx", "rcx", "r8", "r9")


def _is_unsigned_integer(type_: Type) -> bool:
    return isinstance(type_, IntegerType) and not type_.signed


def _integer_normalization(type_: Type) -> list[str]:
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


def generate(program: Program, analysis: Analysis | None = None) -> str:
    """Generate Intel-syntax x86-64 assembly for a complete program."""

    if analysis is None:
        analysis = analyze(program)
    label_ids = count()
    functions = [
        _generate_function(function, label_ids, analysis)
        for function in program.functions
    ]
    return "\n".join(
        [
            ".intel_syntax noprefix",
            ".text",
            ".globl main",
            *functions,
            "",
        ]
    )


def _generate_function(
    function: Function,
    label_ids: Iterator[int],
    analysis: Analysis,
) -> str:
    statements = function.body.statements
    local_count = _count_variable_declarations(function.body)
    stack_slot_count = len(function.parameters) + local_count
    local_offsets = {
        parameter.name: (index + 1) * 8
        for index, parameter in enumerate(function.parameters)
    }
    slot_offsets = count(start=(len(function.parameters) + 1) * 8, step=8)
    instructions: list[str] = []
    needs_frame = bool(stack_slot_count) or _block_contains_call(function.body)

    if needs_frame:
        instructions.extend(
            [
                "push rbp",
                "mov rbp, rsp",
            ]
        )
        if stack_slot_count:
            stack_size = ((stack_slot_count * 8 + 15) // 16) * 16
            instructions.append(f"sub rsp, {stack_size}")
        for index, parameter in enumerate(function.parameters):
            offset = local_offsets[parameter.name]
            if index < len(_ARGUMENT_REGISTERS):
                register = _ARGUMENT_REGISTERS[index]
                instructions.append(f"mov qword ptr [rbp - {offset}], {register}")
            else:
                incoming_offset = 16 + (index - len(_ARGUMENT_REGISTERS)) * 8
                instructions.extend(
                    [
                        f"mov rax, qword ptr [rbp + {incoming_offset}]",
                        f"mov qword ptr [rbp - {offset}], rax",
                    ]
                )

    for statement in statements:
        if isinstance(statement, VariableDeclaration):
            instructions.extend(
                _generate_expression(
                    statement.initializer, local_offsets, analysis, label_ids
                )
            )
            offset = next(slot_offsets)
            instructions.append(f"mov qword ptr [rbp - {offset}], rax")
            local_offsets[statement.name] = offset
            continue

        if isinstance(statement, AssignmentStatement):
            instructions.extend(
                _generate_assignment(statement, local_offsets, analysis, label_ids)
            )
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
        if isinstance(statement, WhileStatement):
            if _expression_contains_call(statement.condition):
                return True
            if _block_contains_call(statement.body):
                return True
    return False


def _count_variable_declarations(block: Block) -> int:
    count_in_block = 0
    for statement in block.statements:
        if isinstance(statement, VariableDeclaration):
            count_in_block += 1
        elif isinstance(statement, BlockStatement):
            count_in_block += _count_variable_declarations(statement.body)
        elif isinstance(statement, IfStatement):
            count_in_block += _count_variable_declarations(statement.then_body)
            if statement.else_body is not None:
                count_in_block += _count_variable_declarations(statement.else_body)
        elif isinstance(statement, WhileStatement):
            count_in_block += _count_variable_declarations(statement.body)
    return count_in_block


def _expression_contains_call(expression: Expression) -> bool:
    if isinstance(expression, CallExpression):
        return True
    if isinstance(expression, BinaryExpression):
        return _expression_contains_call(expression.left) or _expression_contains_call(
            expression.right
        )
    if isinstance(expression, ConversionExpression):
        return _expression_contains_call(expression.operand)
    if isinstance(expression, UnaryExpression):
        return _expression_contains_call(expression.operand)
    return False


def _memory_width(type_: Type) -> int:
    if isinstance(type_, PointerType):
        return 64
    if isinstance(type_, BoolType):
        return 8
    if isinstance(type_, IntegerType):
        return type_.width
    raise TypeError(f"unsupported memory type: {type(type_).__name__}")


def _load_from_address(type_: Type) -> list[str]:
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


def _generate_place_address(
    expression: Expression,
    local_offsets: dict[str, int],
    analysis: Analysis,
    label_ids: Iterator[int],
    stack_depth: int = 0,
) -> list[str]:
    if isinstance(expression, NameExpression):
        try:
            offset = local_offsets[expression.name]
        except KeyError as error:
            raise TypeError(f"unknown variable: {expression.name}") from error
        return [f"lea rax, [rbp - {offset}]"]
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
    local_offsets: dict[str, int],
    analysis: Analysis,
    label_ids: Iterator[int],
) -> list[str]:
    if isinstance(statement.target, NameExpression):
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
    if (
        isinstance(statement.target, UnaryExpression)
        and statement.target.operator is UnaryOperator.DEREFERENCE
    ):
        return [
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
            _store_to_address(analysis.type_of(statement.target)),
        ]
    raise TypeError(f"unsupported assignment target: {type(statement.target).__name__}")


def _generate_return(
    statement: ReturnStatement,
    local_offsets: dict[str, int],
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
    local_offsets: dict[str, int],
    label_ids: Iterator[int],
    slot_offsets: Iterator[int],
    needs_frame: bool,
    break_label: str | None,
    continue_label: str | None,
    analysis: Analysis,
) -> list[str]:
    block_offsets = local_offsets.copy()
    instructions: list[str] = []
    for statement in block.statements:
        if isinstance(statement, VariableDeclaration):
            instructions.extend(
                _generate_expression(
                    statement.initializer, block_offsets, analysis, label_ids
                )
            )
            offset = next(slot_offsets)
            instructions.append(f"mov qword ptr [rbp - {offset}], rax")
            block_offsets[statement.name] = offset
            continue
        if isinstance(statement, AssignmentStatement):
            instructions.extend(
                _generate_assignment(statement, block_offsets, analysis, label_ids)
            )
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
    local_offsets: dict[str, int],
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


def _generate_while_statement(
    statement: WhileStatement,
    local_offsets: dict[str, int],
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


def _generate_expression(
    expression: Expression,
    local_offsets: dict[str, int],
    analysis: Analysis,
    label_ids: Iterator[int],
    stack_depth: int = 0,
) -> list[str]:
    if isinstance(expression, IntegerLiteral):
        return [f"mov rax, {expression.value}"]

    if isinstance(expression, BooleanLiteral):
        return [f"mov rax, {int(expression.value)}"]

    if isinstance(expression, NameExpression):
        try:
            offset = local_offsets[expression.name]
        except KeyError as error:
            raise TypeError(f"unknown variable: {expression.name}") from error
        return [
            f"mov rax, qword ptr [rbp - {offset}]",
            *_integer_normalization(analysis.type_of(expression)),
        ]

    if isinstance(expression, CallExpression):
        instructions = []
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
        register_count = min(argument_count, len(_ARGUMENT_REGISTERS))
        if argument_count <= len(_ARGUMENT_REGISTERS):
            for register in reversed(_ARGUMENT_REGISTERS[:register_count]):
                instructions.append(f"pop {register}")
            if stack_depth % 2:
                instructions.append("sub rsp, 8")
            instructions.append(f"call {expression.name}")
            if stack_depth % 2:
                instructions.append("add rsp, 8")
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
        instructions.append(f"call {expression.name}")
        cleanup_size = (temporary_slot_count + needs_padding) * 8
        instructions.append(f"add rsp, {cleanup_size}")
        return instructions

    if isinstance(expression, ConversionExpression) and expression.operator in {
        ConversionOperator.BITCAST,
        ConversionOperator.WIDEN,
        ConversionOperator.TRUNCATE,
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
        return [
            *_generate_expression(
                expression.operand,
                local_offsets,
                analysis,
                label_ids,
                stack_depth,
            ),
            *_load_from_address(analysis.type_of(expression)),
        ]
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
