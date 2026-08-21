"""Turn a stream of MyLang tokens into an abstract syntax tree."""

from __future__ import annotations

from compiler.ast import (
    BinaryExpression,
    BinaryOperator,
    Expression,
    Function,
    IntegerLiteral,
    Program,
    ReturnStatement,
)
from compiler.tokens import Token, TokenKind

_TOKEN_NAMES = {
    TokenKind.EOF: "end of file",
    TokenKind.SEMICOLON: "';'",
}


class ParserError(ValueError):
    """Raised when a token does not match the language grammar."""


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = tokens
        self._current = 0

    def parse_program(self) -> Program:
        self._consume(TokenKind.FN)
        name = self._consume(TokenKind.IDENTIFIER)
        if name.lexeme != "main":
            self._error(name, "expected 'main'")
        self._consume(TokenKind.LEFT_PAREN)
        self._consume(TokenKind.RIGHT_PAREN)
        self._consume(TokenKind.ARROW)
        return_type = self._consume(TokenKind.I64)
        self._consume(TokenKind.LEFT_BRACE)
        self._consume(TokenKind.RETURN)
        expression = self._parse_expression()
        self._consume(TokenKind.SEMICOLON)
        self._consume(TokenKind.RIGHT_BRACE)
        self._consume(TokenKind.EOF)

        return Program(
            function=Function(
                name=name.lexeme,
                return_type=return_type.lexeme,
                body=ReturnStatement(expression=expression),
            )
        )

    def _parse_expression(self) -> Expression:
        expression = self._parse_term()

        while self._check(TokenKind.PLUS) or self._check(TokenKind.MINUS):
            operator_token = self._advance()
            operator = (
                BinaryOperator.ADD
                if operator_token.kind is TokenKind.PLUS
                else BinaryOperator.SUBTRACT
            )
            expression = BinaryExpression(
                left=expression,
                operator=operator,
                right=self._parse_term(),
            )

        return expression

    def _parse_term(self) -> Expression:
        expression = self._parse_primary()

        while self._check(TokenKind.STAR):
            self._advance()
            expression = BinaryExpression(
                left=expression,
                operator=BinaryOperator.MULTIPLY,
                right=self._parse_primary(),
            )

        return expression

    def _parse_primary(self) -> Expression:
        if self._check(TokenKind.LEFT_PAREN):
            self._advance()
            expression = self._parse_expression()
            self._consume(TokenKind.RIGHT_PAREN)
            return expression

        token = self._consume(TokenKind.INTEGER)
        assert token.value is not None
        return IntegerLiteral(value=token.value)

    def _consume(self, kind: TokenKind) -> Token:
        token = self._peek()
        if token.kind is not kind:
            expected = _TOKEN_NAMES.get(kind, kind.name)
            found = repr(token.lexeme) if token.lexeme else "end of file"
            self._error(token, f"expected {expected}, found {found}")
        return self._advance()

    def _check(self, kind: TokenKind) -> bool:
        return self._peek().kind is kind

    def _advance(self) -> Token:
        token = self._peek()
        self._current += 1
        return token

    def _peek(self) -> Token:
        return self._tokens[self._current]

    @staticmethod
    def _error(token: Token, message: str) -> None:
        raise ParserError(f"{token.line}:{token.column}: {message}")


def parse(tokens: list[Token]) -> Program:
    """Parse a complete version-zero MyLang program."""

    return _Parser(tokens).parse_program()
