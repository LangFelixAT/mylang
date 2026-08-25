"""Generate textual x86-64 assembly from a MyLang syntax tree."""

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
    next_label_id = 0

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
            label_id = next_label_id
            next_label_id += 1
            else_label = f".Lelse{label_id}"
            end_label = f".Lend{label_id}"
            instructions.extend(
                _generate_expression(statement.condition, local_offsets)
            )
            false_label = else_label if statement.else_body is not None else end_label
            instructions.extend(["cmp rax, 0", f"je {false_label}"])
            instructions.extend(
                _generate_assignment_block(statement.then_body, local_offsets)
            )
            if statement.else_body is not None:
                instructions.extend([f"jmp {end_label}", f"{else_label}:"])
                instructions.extend(
                    _generate_assignment_block(statement.else_body, local_offsets)
                )
            instructions.append(f"{end_label}:")
            continue

        if isinstance(statement, WhileStatement):
            label_id = next_label_id
            next_label_id += 1
            while_label = f".Lwhile{label_id}"
            end_label = f".Lend{label_id}"
            instructions.append(f"{while_label}:")
            instructions.extend(
                _generate_expression(statement.condition, local_offsets)
            )
            instructions.extend(["cmp rax, 0", f"je {end_label}"])
            instructions.extend(
                _generate_assignment_block(statement.body, local_offsets)
            )
            instructions.extend([f"jmp {while_label}", f"{end_label}:"])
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


def _generate_assignment_block(
    block: Block,
    local_offsets: dict[str, int],
) -> list[str]:
    instructions: list[str] = []
    for statement in block.statements:
        if not isinstance(statement, AssignmentStatement):
            raise TypeError(f"unsupported branch statement: {type(statement).__name__}")
        instructions.extend(_generate_assignment(statement, local_offsets))
    return instructions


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
