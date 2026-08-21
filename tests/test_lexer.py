import pytest

from compiler.lexer import LexerError, tokenize
from compiler.tokens import Token, TokenKind


def test_tokenizes_version_zero_program() -> None:
    source = """fn main() -> i64 {
    return 6 * 7;
}
"""

    tokens = tokenize(source)

    assert [(token.kind, token.lexeme, token.value) for token in tokens] == [
        (TokenKind.FN, "fn", None),
        (TokenKind.IDENTIFIER, "main", None),
        (TokenKind.LEFT_PAREN, "(", None),
        (TokenKind.RIGHT_PAREN, ")", None),
        (TokenKind.ARROW, "->", None),
        (TokenKind.I64, "i64", None),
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
    source = """fn main() -> i64 {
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


def test_distinguishes_arrow_from_minus() -> None:
    tokens = tokenize("-> -")

    assert [token.kind for token in tokens] == [
        TokenKind.ARROW,
        TokenKind.MINUS,
        TokenKind.EOF,
    ]


def test_empty_source_produces_eof() -> None:
    assert tokenize("") == [
        Token(TokenKind.EOF, "", line=1, column=1),
    ]
