"""Generate textual x86-64 assembly from a MyLang syntax tree."""

from collections.abc import Iterator
from itertools import count

from compiler.ast import (
    AssignmentStatement,
    BinaryExpression,
    BinaryOperator,
    Block,
    BooleanLiteral,
    Expression,
    IfStatement,
    IntegerLiteral,
    NameExpression,
    Program,
    ReturnStatement,
    VariableDeclaration,
    WhileStatement,
)


def generate(program: Program) -> str:
    """Generate Intel-syntax x86-64 assembly for a complete program."""

    statements = program.function.body.statements
    local_count = sum(
        isinstance(statement, VariableDeclaration) for statement in statements
    )
    local_offsets: dict[str, int] = {}
    instructions: list[str] = []
    label_ids = count()

    if local_count:
        stack_size = ((local_count * 8 + 15) // 16) * 16
        instructions.extend(
            [
                "push rbp",
                "mov rbp, rsp",
                f"sub rsp, {stack_size}",
            ]
        )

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

    if local_count:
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

    return "\n".join(
        [
            ".intel_syntax noprefix",
            ".text",
            ".globl main",
            "main:",
            body,
            "",
        ]
    )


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

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.ADD
    ):
        return [
            *_generate_expression(expression.left, local_offsets),
            "push rax",
            *_generate_expression(expression.right, local_offsets),
            "pop rcx",
            "add rax, rcx",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.SUBTRACT
    ):
        return [
            *_generate_expression(expression.left, local_offsets),
            "push rax",
            *_generate_expression(expression.right, local_offsets),
            "pop rcx",
            "sub rcx, rax",
            "mov rax, rcx",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.MULTIPLY
    ):
        return [
            *_generate_expression(expression.left, local_offsets),
            "push rax",
            *_generate_expression(expression.right, local_offsets),
            "pop rcx",
            "imul rax, rcx",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.LESS
    ):
        return [
            *_generate_expression(expression.left, local_offsets),
            "push rax",
            *_generate_expression(expression.right, local_offsets),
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
            *_generate_expression(expression.left, local_offsets),
            "push rax",
            *_generate_expression(expression.right, local_offsets),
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
            *_generate_expression(expression.left, local_offsets),
            "push rax",
            *_generate_expression(expression.right, local_offsets),
            "pop rcx",
            "cmp rcx, rax",
            "setne al",
            "movzx rax, al",
        ]

    raise TypeError(f"unsupported expression: {type(expression).__name__}")
