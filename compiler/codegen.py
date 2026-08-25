"""Generate textual x86-64 assembly from a MyLang syntax tree."""

from collections.abc import Iterator
from itertools import count

from compiler.ast import (
    AssignmentStatement,
    BinaryExpression,
    BinaryOperator,
    Block,
    BooleanLiteral,
    CallExpression,
    Expression,
    Function,
    IfStatement,
    IntegerLiteral,
    NameExpression,
    Program,
    ReturnStatement,
    VariableDeclaration,
    WhileStatement,
)

_ARGUMENT_REGISTERS = ("rdi", "rsi", "rdx", "rcx", "r8", "r9")


def generate(program: Program) -> str:
    """Generate Intel-syntax x86-64 assembly for a complete program."""

    label_ids = count()
    functions = [
        _generate_function(function, label_ids) for function in program.functions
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
) -> str:
    statements = function.body.statements
    local_count = sum(
        isinstance(statement, VariableDeclaration) for statement in statements
    )
    stack_slot_count = len(function.parameters) + local_count
    local_offsets = {
        parameter.name: (index + 1) * 8
        for index, parameter in enumerate(function.parameters)
    }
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
            register = _ARGUMENT_REGISTERS[index]
            instructions.append(f"mov qword ptr [rbp - {offset}], {register}")

    for statement in statements:
        if isinstance(statement, VariableDeclaration):
            instructions.extend(
                _generate_expression(statement.initializer, local_offsets)
            )
            offset = (len(local_offsets) + 1) * 8
            instructions.append(f"mov qword ptr [rbp - {offset}], rax")
            local_offsets[statement.name] = offset
            continue

        if isinstance(statement, AssignmentStatement):
            instructions.extend(_generate_assignment(statement, local_offsets))
            continue

        if isinstance(statement, IfStatement):
            instructions.extend(
                _generate_if_statement(statement, local_offsets, label_ids)
            )
            continue

        if isinstance(statement, WhileStatement):
            instructions.extend(
                _generate_while_statement(statement, local_offsets, label_ids)
            )
            continue

        if isinstance(statement, ReturnStatement):
            instructions.extend(
                _generate_expression(statement.expression, local_offsets)
            )
            continue

        raise TypeError(f"unsupported statement: {type(statement).__name__}")

    if needs_frame:
        instructions.extend(
            [
                "mov rsp, rbp",
                "pop rbp",
            ]
        )
    instructions.append("ret")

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
        if isinstance(statement, AssignmentStatement) and _expression_contains_call(
            statement.expression
        ):
            return True
        if isinstance(statement, ReturnStatement) and _expression_contains_call(
            statement.expression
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


def _expression_contains_call(expression: Expression) -> bool:
    if isinstance(expression, CallExpression):
        return True
    if isinstance(expression, BinaryExpression):
        return _expression_contains_call(expression.left) or _expression_contains_call(
            expression.right
        )
    return False


def _generate_assignment(
    statement: AssignmentStatement,
    local_offsets: dict[str, int],
) -> list[str]:
    try:
        offset = local_offsets[statement.name]
    except KeyError as error:
        raise TypeError(f"unknown variable: {statement.name}") from error
    return [
        *_generate_expression(statement.expression, local_offsets),
        f"mov qword ptr [rbp - {offset}], rax",
    ]


def _generate_control_flow_block(
    block: Block,
    local_offsets: dict[str, int],
    label_ids: Iterator[int],
) -> list[str]:
    instructions: list[str] = []
    for statement in block.statements:
        if isinstance(statement, AssignmentStatement):
            instructions.extend(_generate_assignment(statement, local_offsets))
            continue
        if isinstance(statement, IfStatement):
            instructions.extend(
                _generate_if_statement(statement, local_offsets, label_ids)
            )
            continue
        if isinstance(statement, WhileStatement):
            instructions.extend(
                _generate_while_statement(statement, local_offsets, label_ids)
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
) -> list[str]:
    label_id = next(label_ids)
    else_label = f".Lelse{label_id}"
    end_label = f".Lend{label_id}"
    false_label = else_label if statement.else_body is not None else end_label
    instructions = [
        *_generate_expression(statement.condition, local_offsets),
        "cmp rax, 0",
        f"je {false_label}",
        *_generate_control_flow_block(statement.then_body, local_offsets, label_ids),
    ]
    if statement.else_body is not None:
        instructions.extend([f"jmp {end_label}", f"{else_label}:"])
        instructions.extend(
            _generate_control_flow_block(statement.else_body, local_offsets, label_ids)
        )
    instructions.append(f"{end_label}:")
    return instructions


def _generate_while_statement(
    statement: WhileStatement,
    local_offsets: dict[str, int],
    label_ids: Iterator[int],
) -> list[str]:
    label_id = next(label_ids)
    while_label = f".Lwhile{label_id}"
    end_label = f".Lend{label_id}"
    return [
        f"{while_label}:",
        *_generate_expression(statement.condition, local_offsets),
        "cmp rax, 0",
        f"je {end_label}",
        *_generate_control_flow_block(statement.body, local_offsets, label_ids),
        f"jmp {while_label}",
        f"{end_label}:",
    ]


def _generate_expression(
    expression: Expression,
    local_offsets: dict[str, int],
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
        return [f"mov rax, qword ptr [rbp - {offset}]"]

    if isinstance(expression, CallExpression):
        instructions = []
        for index, argument in enumerate(expression.arguments):
            instructions.extend(
                _generate_expression(
                    argument,
                    local_offsets,
                    stack_depth + index,
                )
            )
            instructions.append("push rax")
        for register in reversed(_ARGUMENT_REGISTERS[: len(expression.arguments)]):
            instructions.append(f"pop {register}")
        if stack_depth % 2:
            instructions.append("sub rsp, 8")
        instructions.append(f"call {expression.name}")
        if stack_depth % 2:
            instructions.append("add rsp, 8")
        return instructions

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.ADD
    ):
        return [
            *_generate_expression(expression.left, local_offsets, stack_depth),
            "push rax",
            *_generate_expression(expression.right, local_offsets, stack_depth + 1),
            "pop rcx",
            "add rax, rcx",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.SUBTRACT
    ):
        return [
            *_generate_expression(expression.left, local_offsets, stack_depth),
            "push rax",
            *_generate_expression(expression.right, local_offsets, stack_depth + 1),
            "pop rcx",
            "sub rcx, rax",
            "mov rax, rcx",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.MULTIPLY
    ):
        return [
            *_generate_expression(expression.left, local_offsets, stack_depth),
            "push rax",
            *_generate_expression(expression.right, local_offsets, stack_depth + 1),
            "pop rcx",
            "imul rax, rcx",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.LESS
    ):
        return [
            *_generate_expression(expression.left, local_offsets, stack_depth),
            "push rax",
            *_generate_expression(expression.right, local_offsets, stack_depth + 1),
            "pop rcx",
            "cmp rcx, rax",
            "setl al",
            "movzx rax, al",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.EQUAL
    ):
        return [
            *_generate_expression(expression.left, local_offsets, stack_depth),
            "push rax",
            *_generate_expression(expression.right, local_offsets, stack_depth + 1),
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
            *_generate_expression(expression.left, local_offsets, stack_depth),
            "push rax",
            *_generate_expression(expression.right, local_offsets, stack_depth + 1),
            "pop rcx",
            "cmp rcx, rax",
            "setne al",
            "movzx rax, al",
        ]

    raise TypeError(f"unsupported expression: {type(expression).__name__}")
