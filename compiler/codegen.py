"""Generate textual x86-64 assembly from a MyLang syntax tree."""

from compiler.ast import (
    BinaryExpression,
    BinaryOperator,
    Expression,
    IntegerLiteral,
    Program,
)


def generate(program: Program) -> str:
    """Generate Intel-syntax x86-64 assembly for a complete program."""

    instructions = _generate_expression(program.function.body.expression)
    body = "\n".join(f"    {instruction}" for instruction in instructions)

    return "\n".join(
        [
            ".intel_syntax noprefix",
            ".text",
            ".globl main",
            "main:",
            body,
            "    ret",
            "",
        ]
    )


def _generate_expression(expression: Expression) -> list[str]:
    if isinstance(expression, IntegerLiteral):
        return [f"mov rax, {expression.value}"]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.ADD
    ):
        return [
            *_generate_expression(expression.left),
            "push rax",
            *_generate_expression(expression.right),
            "pop rcx",
            "add rax, rcx",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.SUBTRACT
    ):
        return [
            *_generate_expression(expression.left),
            "push rax",
            *_generate_expression(expression.right),
            "pop rcx",
            "sub rcx, rax",
            "mov rax, rcx",
        ]

    if (
        isinstance(expression, BinaryExpression)
        and expression.operator is BinaryOperator.MULTIPLY
    ):
        return [
            *_generate_expression(expression.left),
            "push rax",
            *_generate_expression(expression.right),
            "pop rcx",
            "imul rax, rcx",
        ]

    raise TypeError(f"unsupported expression: {type(expression).__name__}")
