import pytest

from compiler.ast import (
    BinaryExpression,
    BinaryOperator,
    Function,
    IntegerLiteral,
    Program,
    ReturnStatement,
)
from compiler.lexer import tokenize
from compiler.parser import ParserError, parse


def test_parses_complete_program() -> None:
    source = "fn main() -> i64 { return 6 * 7; }"

    assert parse(tokenize(source)) == Program(
        function=Function(
            name="main",
            return_type="i64",
            body=ReturnStatement(
                expression=BinaryExpression(
                    left=IntegerLiteral(value=6),
                    operator=BinaryOperator.MULTIPLY,
                    right=IntegerLiteral(value=7),
                )
            ),
        )
    )


def test_multiplication_has_higher_precedence_than_addition() -> None:
    source = "fn main() -> i64 { return 1 + 2 * 3; }"

    expression = parse(tokenize(source)).function.body.expression

    assert expression == BinaryExpression(
        left=IntegerLiteral(value=1),
        operator=BinaryOperator.ADD,
        right=BinaryExpression(
            left=IntegerLiteral(value=2),
            operator=BinaryOperator.MULTIPLY,
            right=IntegerLiteral(value=3),
        ),
    )


def test_parentheses_override_operator_precedence() -> None:
    source = "fn main() -> i64 { return (1 + 2) * 3; }"

    expression = parse(tokenize(source)).function.body.expression

    assert expression == BinaryExpression(
        left=BinaryExpression(
            left=IntegerLiteral(value=1),
            operator=BinaryOperator.ADD,
            right=IntegerLiteral(value=2),
        ),
        operator=BinaryOperator.MULTIPLY,
        right=IntegerLiteral(value=3),
    )


def test_subtraction_is_left_associative() -> None:
    source = "fn main() -> i64 { return 10 - 3 - 2; }"

    expression = parse(tokenize(source)).function.body.expression

    assert expression == BinaryExpression(
        left=BinaryExpression(
            left=IntegerLiteral(value=10),
            operator=BinaryOperator.SUBTRACT,
            right=IntegerLiteral(value=3),
        ),
        operator=BinaryOperator.SUBTRACT,
        right=IntegerLiteral(value=2),
    )


def test_reports_the_location_of_a_missing_semicolon() -> None:
    source = """fn main() -> i64 {
    return 42
}
"""

    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert str(error.value) == "3:1: expected ';', found '}'"


def test_rejects_tokens_after_the_function() -> None:
    source = """fn main() -> i64 { return 42; }
trailing"""

    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert str(error.value) == "2:1: expected end of file, found 'trailing'"
