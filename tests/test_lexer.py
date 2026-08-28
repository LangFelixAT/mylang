import pytest

from compiler.lexer import LexerError, tokenize
from compiler.tokens import Token, TokenKind


def test_tokenizes_version_zero_program() -> None:
    source = """i64 main() {
    return 6 * 7;
}
"""

    tokens = tokenize(source)

    assert [(token.kind, token.lexeme, token.value) for token in tokens] == [
        (TokenKind.I64, "i64", None),
        (TokenKind.IDENTIFIER, "main", None),
        (TokenKind.LEFT_PAREN, "(", None),
        (TokenKind.RIGHT_PAREN, ")", None),
        (TokenKind.LEFT_BRACE, "{", None),
        (TokenKind.RETURN, "return", None),
        (TokenKind.INTEGER, "6", 6),
        (TokenKind.STAR, "*", None),
        (TokenKind.INTEGER, "7", 7),
        (TokenKind.SEMICOLON, ";", None),
        (TokenKind.RIGHT_BRACE, "}", None),
        (TokenKind.EOF, "", None),
    ]


def test_reports_location_of_unexpected_character() -> None:
    source = """i64 main() {
    return 6 @ 7;
}
"""

    with pytest.raises(LexerError) as error:
        tokenize(source)

    assert str(error.value) == "2:14: unexpected character '@'"


def test_tracks_locations_while_ignoring_whitespace() -> None:
    tokens = tokenize("1 +\n  2")

    assert [(token.kind, token.line, token.column) for token in tokens] == [
        (TokenKind.INTEGER, 1, 1),
        (TokenKind.PLUS, 1, 3),
        (TokenKind.INTEGER, 2, 3),
        (TokenKind.EOF, 2, 4),
    ]


def test_fn_is_not_a_reserved_keyword() -> None:
    tokens = tokenize("fn")

    assert tokens[0].kind is TokenKind.IDENTIFIER


def test_arrow_is_not_an_operator() -> None:
    with pytest.raises(LexerError) as error:
        tokenize("->")

    assert str(error.value) == "1:2: unexpected character '>'"


def test_tokenizes_variable_initializer_operator() -> None:
    tokens = tokenize("=")

    assert [token.kind for token in tokens] == [
        TokenKind.EQUAL,
        TokenKind.EOF,
    ]


def test_tokenizes_boolean_syntax_and_comparison_operators() -> None:
    tokens = tokenize("bool flag = true == false != 1 < 2;")

    assert [token.kind for token in tokens] == [
        TokenKind.BOOL,
        TokenKind.IDENTIFIER,
        TokenKind.EQUAL,
        TokenKind.TRUE,
        TokenKind.EQUAL_EQUAL,
        TokenKind.FALSE,
        TokenKind.BANG_EQUAL,
        TokenKind.INTEGER,
        TokenKind.LESS,
        TokenKind.INTEGER,
        TokenKind.SEMICOLON,
        TokenKind.EOF,
    ]


def test_tokenizes_u64_as_a_type_keyword() -> None:
    tokens = tokenize("u64 value = 42;")

    assert [token.kind for token in tokens] == [
        TokenKind.U64,
        TokenKind.IDENTIFIER,
        TokenKind.EQUAL,
        TokenKind.INTEGER,
        TokenKind.SEMICOLON,
        TokenKind.EOF,
    ]


def test_tokenizes_control_flow_keywords() -> None:
    tokens = tokenize("if else while")

    assert [token.kind for token in tokens] == [
        TokenKind.IF,
        TokenKind.ELSE,
        TokenKind.WHILE,
        TokenKind.EOF,
    ]


def test_tokenizes_parameter_separator() -> None:
    tokens = tokenize(",")

    assert [token.kind for token in tokens] == [
        TokenKind.COMMA,
        TokenKind.EOF,
    ]


def test_ignores_line_comments() -> None:
    tokens = tokenize(
        """// whole line
return // after a token
42;
"""
    )

    assert [token.kind for token in tokens] == [
        TokenKind.RETURN,
        TokenKind.INTEGER,
        TokenKind.SEMICOLON,
        TokenKind.EOF,
    ]
    assert tokens[1].line == 3


def test_tokenizes_loop_control_keywords() -> None:
    tokens = tokenize("break continue")

    assert [token.kind for token in tokens] == [
        TokenKind.BREAK,
        TokenKind.CONTINUE,
        TokenKind.EOF,
    ]


def test_empty_source_produces_eof() -> None:
    assert tokenize("") == [
        Token(TokenKind.EOF, "", line=1, column=1),
    ]


def test_tokenizes_an_integer_literal_through_the_u64_maximum() -> None:
    tokens = tokenize("18446744073709551615")

    assert tokens[0] == Token(
        TokenKind.INTEGER,
        "18446744073709551615",
        line=1,
        column=1,
        value=18446744073709551615,
    )


def test_rejects_an_integer_literal_above_the_u64_maximum() -> None:
    with pytest.raises(LexerError) as error:
        tokenize("18446744073709551616")

    assert str(error.value) == (
        "1:1: integer literal exceeds maximum supported value 18446744073709551615"
    )
