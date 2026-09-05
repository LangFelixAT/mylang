"""Convert MyLang source text into tokens."""

from __future__ import annotations

from compiler.tokens import Token, TokenKind

_U64_MAX = 2**64 - 1
_BINARY_DIGITS = frozenset("01")
_DECIMAL_DIGITS = frozenset("0123456789")
_HEXADECIMAL_DIGITS = frozenset("0123456789abcdefABCDEF")


_KEYWORDS = {
    "const": TokenKind.CONST,
    "constexpr": TokenKind.CONSTEXPR,
    "struct": TokenKind.STRUCT,
    "extern": TokenKind.EXTERN,
    "export": TokenKind.EXPORT,
    "return": TokenKind.RETURN,
    "i8": TokenKind.I8,
    "u8": TokenKind.U8,
    "i16": TokenKind.I16,
    "u16": TokenKind.U16,
    "i32": TokenKind.I32,
    "u32": TokenKind.U32,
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
    "bitcast": TokenKind.BITCAST,
    "widen": TokenKind.WIDEN,
    "truncate": TokenKind.TRUNCATE,
    "to_address": TokenKind.TO_ADDRESS,
    "from_address": TokenKind.FROM_ADDRESS,
    "ptrcast": TokenKind.PTRCAST,
    "sizeof": TokenKind.SIZEOF,
    "alignof": TokenKind.ALIGNOF,
    "volatile_load": TokenKind.VOLATILE_LOAD,
    "volatile_store": TokenKind.VOLATILE_STORE,
    "atomic_load": TokenKind.ATOMIC_LOAD,
    "atomic_store": TokenKind.ATOMIC_STORE,
    "atomic_exchange": TokenKind.ATOMIC_EXCHANGE,
    "atomic_compare_exchange": TokenKind.ATOMIC_COMPARE_EXCHANGE,
    "atomic_fetch_add": TokenKind.ATOMIC_FETCH_ADD,
    "atomic_fetch_sub": TokenKind.ATOMIC_FETCH_SUB,
    "atomic_fetch_and": TokenKind.ATOMIC_FETCH_AND,
    "atomic_fetch_or": TokenKind.ATOMIC_FETCH_OR,
    "atomic_fetch_xor": TokenKind.ATOMIC_FETCH_XOR,
    "compiler_fence": TokenKind.COMPILER_FENCE,
    "thread_fence": TokenKind.THREAD_FENCE,
    "relaxed": TokenKind.RELAXED,
    "acquire": TokenKind.ACQUIRE,
    "release": TokenKind.RELEASE,
    "acq_rel": TokenKind.ACQ_REL,
    "seq_cst": TokenKind.SEQ_CST,
}

_DOUBLE_CHARACTER_TOKENS = {
    "==": TokenKind.EQUAL_EQUAL,
    "!=": TokenKind.BANG_EQUAL,
    "<=": TokenKind.LESS_EQUAL,
    ">=": TokenKind.GREATER_EQUAL,
    "<<": TokenKind.LEFT_SHIFT,
    ">>": TokenKind.RIGHT_SHIFT,
    "&&": TokenKind.AMPERSAND_AMPERSAND,
    "||": TokenKind.PIPE_PIPE,
}

_SINGLE_CHARACTER_TOKENS = {
    "(": TokenKind.LEFT_PAREN,
    ")": TokenKind.RIGHT_PAREN,
    "{": TokenKind.LEFT_BRACE,
    "}": TokenKind.RIGHT_BRACE,
    "[": TokenKind.LEFT_BRACKET,
    "]": TokenKind.RIGHT_BRACKET,
    "+": TokenKind.PLUS,
    "-": TokenKind.MINUS,
    "*": TokenKind.STAR,
    "/": TokenKind.SLASH,
    "%": TokenKind.PERCENT,
    "=": TokenKind.EQUAL,
    "<": TokenKind.LESS,
    ">": TokenKind.GREATER,
    "&": TokenKind.AMPERSAND,
    "|": TokenKind.PIPE,
    "^": TokenKind.CARET,
    "~": TokenKind.TILDE,
    "!": TokenKind.BANG,
    ",": TokenKind.COMMA,
    ";": TokenKind.SEMICOLON,
    ":": TokenKind.COLON,
    ".": TokenKind.DOT,
}


class LexerError(ValueError):
    """Raised when source text cannot be tokenized."""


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

    def consume_digits(valid_digits: frozenset[str]) -> int:
        digit_count = 0
        while index < len(source) and (
            source[index] in valid_digits or source[index] == "_"
        ):
            if source[index] == "_":
                next_index = index + 1
                if (
                    digit_count == 0
                    or next_index == len(source)
                    or source[next_index] not in valid_digits
                ):
                    raise LexerError(
                        f"{line}:{column}: digit separator must appear between digits"
                    )
            else:
                digit_count += 1
            advance()
        return digit_count

    def reject_invalid_prefixed_digit(literal_kind: str) -> None:
        if index < len(source) and source[index].isalnum():
            raise LexerError(
                f"{line}:{column}: invalid digit {source[index]!r} "
                f"in {literal_kind} integer literal"
            )

    def append_integer_token(
        start_index: int,
        start_line: int,
        start_column: int,
        *,
        base: int,
        prefix_length: int = 0,
    ) -> None:
        lexeme = source[start_index:index]
        digits = lexeme[prefix_length:].replace("_", "")
        value = int(digits, base=base)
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

        if character == '"':
            advance()
            while index < len(source) and source[index] != '"':
                if source[index] == "\n":
                    raise LexerError(
                        f"{start_line}:{start_column}: unterminated string literal"
                    )
                if source[index] == "\\":
                    raise LexerError(
                        f"{line}:{column}: string escape sequences are not supported"
                    )
                advance()
            if index == len(source):
                raise LexerError(
                    f"{start_line}:{start_column}: unterminated string literal"
                )
            advance()
            tokens.append(
                Token(
                    TokenKind.STRING,
                    source[start_index:index],
                    start_line,
                    start_column,
                )
            )
            continue

        if source[index : index + 2].lower() == "0x":
            advance()
            advance()
            digit_count = consume_digits(_HEXADECIMAL_DIGITS)
            reject_invalid_prefixed_digit("hexadecimal")
            if digit_count == 0:
                raise LexerError(
                    f"{start_line}:{start_column}: "
                    "hexadecimal integer literal requires at least one digit"
                )
            append_integer_token(
                start_index,
                start_line,
                start_column,
                base=16,
                prefix_length=2,
            )
            continue

        if source[index : index + 2].lower() == "0b":
            advance()
            advance()
            digit_count = consume_digits(_BINARY_DIGITS)
            reject_invalid_prefixed_digit("binary")
            if digit_count == 0:
                raise LexerError(
                    f"{start_line}:{start_column}: "
                    "binary integer literal requires at least one digit"
                )
            append_integer_token(
                start_index,
                start_line,
                start_column,
                base=2,
                prefix_length=2,
            )
            continue

        if "0" <= character <= "9":
            consume_digits(_DECIMAL_DIGITS)
            append_integer_token(
                start_index,
                start_line,
                start_column,
                base=10,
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
