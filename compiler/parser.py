"""Turn a stream of MyLang tokens into an abstract syntax tree."""

from __future__ import annotations

from compiler.ast import (
    AssignmentStatement,
    BinaryExpression,
    BinaryOperator,
    Block,
    BooleanLiteral,
    CallExpression,
    Expression,
    Function,
    IntegerLiteral,
    IfStatement,
    NameExpression,
    Parameter,
    Program,
    ReturnStatement,
    SourceLocation,
    VariableDeclaration,
    WhileStatement,
)
from compiler.tokens import Token, TokenKind

_TOKEN_NAMES = {
    TokenKind.EOF: "end of file",
    TokenKind.EQUAL: "'='",
    TokenKind.SEMICOLON: "';'",
}


class ParserError(ValueError):
    """Raised when a token does not match the language grammar."""


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self._tokens = tokens
        self._current = 0

    def parse_program(self) -> Program:
        functions = [self._parse_function()]
        while self._check(TokenKind.I64):
            functions.append(self._parse_function())
        self._consume(TokenKind.EOF)
        return Program(functions=tuple(functions))

    def _parse_function(self) -> Function:
        return_type = self._consume(TokenKind.I64)
        name = self._consume(TokenKind.IDENTIFIER)
        self._consume(TokenKind.LEFT_PAREN)
        parameters = []
        if not self._check(TokenKind.RIGHT_PAREN):
            while True:
                type_token = self._consume(TokenKind.I64)
                parameter_name = self._consume(TokenKind.IDENTIFIER)
                parameters.append(
                    Parameter(
                        name=parameter_name.lexeme,
                        type_name=type_token.lexeme,
                        location=SourceLocation(
                            line=parameter_name.line,
                            column=parameter_name.column,
                        ),
                    )
                )
                if not self._check(TokenKind.COMMA):
                    break
                self._advance()
        self._consume(TokenKind.RIGHT_PAREN)
        self._consume(TokenKind.LEFT_BRACE)
        statements = []
        while (
            self._check(TokenKind.I64)
            or self._check(TokenKind.BOOL)
            or self._check(TokenKind.IDENTIFIER)
            or self._check(TokenKind.IF)
            or self._check(TokenKind.WHILE)
        ):
            if self._check(TokenKind.I64) or self._check(TokenKind.BOOL):
                statements.append(self._parse_variable_declaration())
            elif self._check(TokenKind.IF):
                statements.append(self._parse_if_statement())
            elif self._check(TokenKind.WHILE):
                statements.append(self._parse_while_statement())
            else:
                statements.append(self._parse_assignment_statement())
        statements.append(self._parse_return_statement())
        self._consume(TokenKind.RIGHT_BRACE)
        return Function(
            name=name.lexeme,
            return_type=return_type.lexeme,
            parameters=tuple(parameters),
            body=Block(statements=tuple(statements)),
            location=SourceLocation(line=name.line, column=name.column),
        )

    def _parse_variable_declaration(self) -> VariableDeclaration:
        if self._check(TokenKind.BOOL):
            type_token = self._advance()
        else:
            type_token = self._consume(TokenKind.I64)
        name = self._consume(TokenKind.IDENTIFIER)
        self._consume(TokenKind.EQUAL)
        initializer = self._parse_expression()
        self._consume(TokenKind.SEMICOLON)
        return VariableDeclaration(
            name=name.lexeme,
            type_name=type_token.lexeme,
            initializer=initializer,
            location=SourceLocation(line=name.line, column=name.column),
        )

    def _parse_return_statement(self) -> ReturnStatement:
        return_token = self._consume(TokenKind.RETURN)
        expression = self._parse_expression()
        self._consume(TokenKind.SEMICOLON)
        return ReturnStatement(
            expression=expression,
            location=SourceLocation(line=return_token.line, column=return_token.column),
        )

    def _parse_assignment_statement(self) -> AssignmentStatement:
        name = self._consume(TokenKind.IDENTIFIER)
        self._consume(TokenKind.EQUAL)
        expression = self._parse_expression()
        self._consume(TokenKind.SEMICOLON)
        return AssignmentStatement(
            name=name.lexeme,
            expression=expression,
            location=SourceLocation(line=name.line, column=name.column),
        )

    def _parse_if_statement(self) -> IfStatement:
        if_token = self._consume(TokenKind.IF)
        self._consume(TokenKind.LEFT_PAREN)
        condition = self._parse_expression()
        self._consume(TokenKind.RIGHT_PAREN)
        then_body = self._parse_control_flow_block()
        else_body = None
        if self._check(TokenKind.ELSE):
            self._advance()
            else_body = self._parse_control_flow_block()
        return IfStatement(
            condition=condition,
            then_body=then_body,
            else_body=else_body,
            location=SourceLocation(line=if_token.line, column=if_token.column),
        )

    def _parse_control_flow_block(self) -> Block:
        self._consume(TokenKind.LEFT_BRACE)
        statements = []
        while (
            self._check(TokenKind.IDENTIFIER)
            or self._check(TokenKind.IF)
            or self._check(TokenKind.WHILE)
        ):
            if self._check(TokenKind.IF):
                statements.append(self._parse_if_statement())
            elif self._check(TokenKind.WHILE):
                statements.append(self._parse_while_statement())
            else:
                statements.append(self._parse_assignment_statement())
        self._consume(TokenKind.RIGHT_BRACE)
        return Block(statements=tuple(statements))

    def _parse_while_statement(self) -> WhileStatement:
        while_token = self._consume(TokenKind.WHILE)
        self._consume(TokenKind.LEFT_PAREN)
        condition = self._parse_expression()
        self._consume(TokenKind.RIGHT_PAREN)
        body = self._parse_control_flow_block()
        return WhileStatement(
            condition=condition,
            body=body,
            location=SourceLocation(line=while_token.line, column=while_token.column),
        )

    def _parse_expression(self) -> Expression:
        expression = self._parse_comparison()

        while self._check(TokenKind.EQUAL_EQUAL) or self._check(TokenKind.BANG_EQUAL):
            operator = (
                BinaryOperator.EQUAL
                if self._advance().kind is TokenKind.EQUAL_EQUAL
                else BinaryOperator.NOT_EQUAL
            )
            expression = BinaryExpression(
                left=expression,
                operator=operator,
                right=self._parse_comparison(),
            )

        return expression

    def _parse_comparison(self) -> Expression:
        expression = self._parse_additive()

        while self._check(TokenKind.LESS):
            self._advance()
            expression = BinaryExpression(
                left=expression,
                operator=BinaryOperator.LESS,
                right=self._parse_additive(),
            )

        return expression

    def _parse_additive(self) -> Expression:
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

        if self._check(TokenKind.IDENTIFIER):
            token = self._advance()
            location = SourceLocation(line=token.line, column=token.column)
            if self._check(TokenKind.LEFT_PAREN):
                self._advance()
                arguments = []
                if not self._check(TokenKind.RIGHT_PAREN):
                    while True:
                        arguments.append(self._parse_expression())
                        if not self._check(TokenKind.COMMA):
                            break
                        self._advance()
                self._consume(TokenKind.RIGHT_PAREN)
                return CallExpression(
                    name=token.lexeme,
                    arguments=tuple(arguments),
                    location=location,
                )
            return NameExpression(
                name=token.lexeme,
                location=location,
            )

        if self._check(TokenKind.TRUE) or self._check(TokenKind.FALSE):
            token = self._advance()
            return BooleanLiteral(value=token.kind is TokenKind.TRUE)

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
