"""Convert MyLang source text into tokens."""

from __future__ import annotations

from compiler.tokens import Token, TokenKind

_U64_MAX = 2**64 - 1


_KEYWORDS = {
    "return": TokenKind.RETURN,
    "i64": TokenKind.I64,
    "u64": TokenKind.U64,
    "bool": TokenKind.BOOL,
    "true": TokenKind.TRUE,
    "false": TokenKind.FALSE,
    "if": TokenKind.IF,
    "else": TokenKind.ELSE,
    "while": TokenKind.WHILE,
    "break": TokenKind.BREAK,
    "continue": TokenKind.CONTINUE,
}

_DOUBLE_CHARACTER_TOKENS = {
    "==": TokenKind.EQUAL_EQUAL,
    "!=": TokenKind.BANG_EQUAL,
}

_SINGLE_CHARACTER_TOKENS = {
    "(": TokenKind.LEFT_PAREN,
    ")": TokenKind.RIGHT_PAREN,
    "{": TokenKind.LEFT_BRACE,
    "}": TokenKind.RIGHT_BRACE,
    "+": TokenKind.PLUS,
    "-": TokenKind.MINUS,
    "*": TokenKind.STAR,
    "=": TokenKind.EQUAL,
    "<": TokenKind.LESS,
    ",": TokenKind.COMMA,
    ";": TokenKind.SEMICOLON,
}


class LexerError(ValueError):
    """Raised when source text contains an unsupported character."""


def tokenize(source: str) -> list[Token]:
    """Tokenize MyLang source code."""
    tokens: list[Token] = []
    index = 0
    line = 1
    column = 1

    def advance() -> str:
        nonlocal index, line, column
        character = source[index]
        index += 1
        if character == "\n":
            line += 1
            column = 1
        else:
            column += 1
        return character

    while index < len(source):
        character = source[index]

        if character.isspace():
            advance()
            continue

        if source[index : index + 2] == "//":
            while index < len(source) and source[index] != "\n":
                advance()
            continue

        start_index = index
        start_line = line
        start_column = column

        if "0" <= character <= "9":
            while index < len(source) and "0" <= source[index] <= "9":
                advance()
            lexeme = source[start_index:index]
            value = int(lexeme)
            if value > _U64_MAX:
                raise LexerError(
                    f"{start_line}:{start_column}: "
                    f"integer literal exceeds maximum supported value {_U64_MAX}"
                )
            tokens.append(
                Token(
                    TokenKind.INTEGER,
                    lexeme,
                    start_line,
                    start_column,
                    value,
                )
            )
            continue

        if character == "_" or character.isalpha():
            while index < len(source):
                current = source[index]
                if current != "_" and not current.isalnum():
                    break
                advance()
            lexeme = source[start_index:index]
            kind = _KEYWORDS.get(lexeme, TokenKind.IDENTIFIER)
            tokens.append(Token(kind, lexeme, start_line, start_column))
            continue

        two_characters = source[index : index + 2]
        if kind := _DOUBLE_CHARACTER_TOKENS.get(two_characters):
            advance()
            advance()
            tokens.append(Token(kind, two_characters, start_line, start_column))
            continue

        if kind := _SINGLE_CHARACTER_TOKENS.get(character):
            advance()
            tokens.append(Token(kind, character, start_line, start_column))
            continue

        raise LexerError(
            f"{start_line}:{start_column}: unexpected character {character!r}"
        )

    tokens.append(Token(TokenKind.EOF, "", line, column))
    return tokens
