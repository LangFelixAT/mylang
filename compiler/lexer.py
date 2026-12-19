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
    "enum": TokenKind.ENUM,
    "switch": TokenKind.SWITCH,
    "case": TokenKind.CASE,
    "default": TokenKind.DEFAULT,
    "fnptr": TokenKind.FNPTR,
    "fnref": TokenKind.FNREF,
    "invoke": TokenKind.INVOKE,
    "alias": TokenKind.ALIAS,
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
    "for": TokenKind.FOR,
    "break": TokenKind.BREAK,
    "continue": TokenKind.CONTINUE,
    "bitcast": TokenKind.BITCAST,
    "widen": TokenKind.WIDEN,
    "truncate": TokenKind.TRUNCATE,
    "to_address": TokenKind.TO_ADDRESS,
    "from_address": TokenKind.FROM_ADDRESS,
    "ptrcast": TokenKind.PTRCAST,
    "slice": TokenKind.SLICE,
    "len": TokenKind.LEN,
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
        # Limit the conversion itself so Python's decimal digit limit cannot
        # replace a source diagnostic or reject a valid zero-padded literal.
        digits = lexeme[prefix_length:].replace("_", "").lstrip("0") or "0"
        max_digits = {2: 64, 10: 20, 16: 16}[base]
        value = int(digits, base) if len(digits) <= max_digits else None
        if value is None or value > _U64_MAX:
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

        prefix = ""
        if (
            character in "bc"
            and index + 1 < len(source)
            and (
                source[index + 1] == '"'
                or (character == "b" and source[index + 1] == "'")
            )
        ):
            prefix = advance()
            character = source[index]
        if character in "\"'":
            quote = advance()
            literal_kind = "string" if quote == '"' else "character"
            values: list[int] = []
            decoded: int | bytes

            def literal_error(message: str) -> None:
                raise LexerError(f"{start_line}:{start_column}: {message}")

            while index < len(source) and source[index] != quote:
                if source[index] in "\r\n":
                    literal_error(f"unterminated {literal_kind} literal")
                current = advance()
                if current != "\\":
                    value = ord(current)
                    if prefix == "b" and value > 127:
                        literal_error("byte literals require ASCII characters; use \\xNN")
                else:
                    if index == len(source):
                        literal_error(f"unterminated {literal_kind} literal")
                    escape = advance()
                    simple = {
                        "\\": 92, '"': 34, "'": 39, "n": 10,
                        "r": 13, "t": 9, "0": 0,
                    }
                    if escape in simple:
                        value = simple[escape]
                    elif escape == "x":
                        digits = source[index:index + 2]
                        if len(digits) != 2 or any(
                            digit not in _HEXADECIMAL_DIGITS for digit in digits
                        ):
                            literal_error("\\x escape requires exactly two hex digits")
                        advance()
                        advance()
                        value = int(digits, 16)
                        if prefix != "b" and value > 127:
                            literal_error("text \\x escapes must be ASCII; use \\u{...}")
                    elif escape == "u":
                        if prefix == "b":
                            literal_error("Unicode escapes are not allowed in byte literals")
                        if index == len(source) or source[index] != "{":
                            literal_error("Unicode escape requires \\u{hex digits}")
                        advance()
                        digits_start = index
                        while index < len(source) and source[index] in _HEXADECIMAL_DIGITS:
                            advance()
                            if index - digits_start > 6:
                                literal_error("Unicode escape requires one to six hex digits")
                        digits = source[digits_start:index]
                        if not digits or index == len(source) or source[index] != "}":
                            literal_error("Unicode escape requires one to six hex digits in braces")
                        advance()
                        value = int(digits, 16)
                    else:
                        literal_error(f"unknown escape sequence \\{escape}")
                if value > 0x10FFFF or 0xD800 <= value <= 0xDFFF:
                    literal_error("literal contains an invalid Unicode scalar value")
                values.append(value)
            if index == len(source):
                literal_error(f"unterminated {literal_kind} literal")
            advance()
            if quote == "'":
                if len(values) != 1:
                    literal_error("character literal must contain exactly one scalar or byte")
                kind = TokenKind.BYTE_CHARACTER if prefix == "b" else TokenKind.CHARACTER
                decoded = values[0]
            else:
                decoded = (
                    bytes(values) if prefix == "b"
                    else "".join(chr(value) for value in values).encode("utf-8")
                )
                kind = {
                    "": TokenKind.STRING,
                    "b": TokenKind.BYTE_STRING,
                    "c": TokenKind.C_STRING,
                }[prefix]
                if prefix == "c":
                    if 0 in decoded:
                        literal_error("C string literal cannot contain an embedded zero")
                    decoded += b"\0"
            tokens.append(Token(
                kind, source[start_index:index], start_line, start_column, decoded,
            ))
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
