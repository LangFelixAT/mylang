"""Validate meaning that cannot be checked by the parser alone."""

from compiler.ast import (
    AssignmentStatement,
    BinaryExpression,
    Expression,
    IntegerLiteral,
    NameExpression,
    Program,
    ReturnStatement,
    VariableDeclaration,
)


class SemanticError(ValueError):
    """Raised when a syntactically valid program has invalid meaning."""


def analyze(program: Program) -> None:
    """Validate names and types in a complete program."""

    names: set[str] = set()
    for statement in program.function.body.statements:
        if isinstance(statement, VariableDeclaration):
            if statement.name in names:
                location = statement.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"duplicate variable {statement.name!r}"
                )
            _analyze_expression(statement.initializer, names)
            names.add(statement.name)
            continue
        if isinstance(statement, AssignmentStatement):
            if statement.name not in names:
                location = statement.location
                raise SemanticError(
                    f"{location.line}:{location.column}: "
                    f"unknown variable {statement.name!r}"
                )
            _analyze_expression(statement.expression, names)
            continue
        if isinstance(statement, ReturnStatement):
            _analyze_expression(statement.expression, names)
            continue
        raise TypeError(f"unsupported statement: {type(statement).__name__}")


def _analyze_expression(expression: Expression, names: set[str]) -> None:
    if isinstance(expression, IntegerLiteral):
        return

    if isinstance(expression, NameExpression):
        if expression.name not in names:
            location = expression.location
            raise SemanticError(
                f"{location.line}:{location.column}: "
                f"unknown variable {expression.name!r}"
            )
        return

    if isinstance(expression, BinaryExpression):
        _analyze_expression(expression.left, names)
        _analyze_expression(expression.right, names)
        return

    raise TypeError(f"unsupported expression: {type(expression).__name__}")
