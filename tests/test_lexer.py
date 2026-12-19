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
    tokens = tokenize("->")

    assert [token.kind for token in tokens] == [
        TokenKind.MINUS,
        TokenKind.GREATER,
        TokenKind.EOF,
    ]


def test_tokenizes_variable_initializer_operator() -> None:
    tokens = tokenize("=")

    assert [token.kind for token in tokens] == [
        TokenKind.EQUAL,
        TokenKind.EOF,
    ]


def test_tokenizes_array_punctuation() -> None:
    tokens = tokenize("[4]u64 values = [0; 4];")

    assert [token.kind for token in tokens] == [
        TokenKind.LEFT_BRACKET,
        TokenKind.INTEGER,
        TokenKind.RIGHT_BRACKET,
        TokenKind.U64,
        TokenKind.IDENTIFIER,
        TokenKind.EQUAL,
        TokenKind.LEFT_BRACKET,
        TokenKind.INTEGER,
        TokenKind.SEMICOLON,
        TokenKind.INTEGER,
        TokenKind.RIGHT_BRACKET,
        TokenKind.SEMICOLON,
        TokenKind.EOF,
    ]


def test_usize_is_not_a_reserved_primitive_type() -> None:
    tokens = tokenize("usize")

    assert [token.kind for token in tokens] == [
        TokenKind.IDENTIFIER,
        TokenKind.EOF,
    ]


def test_tokenizes_explicit_address_conversion_keywords() -> None:
    tokens = tokenize("to_address from_address ptrcast")

    assert [token.kind for token in tokens] == [
        TokenKind.TO_ADDRESS,
        TokenKind.FROM_ADDRESS,
        TokenKind.PTRCAST,
        TokenKind.EOF,
    ]


def test_tokenizes_layout_query_keywords() -> None:
    tokens = tokenize("sizeof alignof")

    assert [token.kind for token in tokens] == [
        TokenKind.SIZEOF,
        TokenKind.ALIGNOF,
        TokenKind.EOF,
    ]


def test_tokenizes_volatile_access_keywords() -> None:
    tokens = tokenize("volatile_load volatile_store")

    assert [token.kind for token in tokens] == [
        TokenKind.VOLATILE_LOAD,
        TokenKind.VOLATILE_STORE,
        TokenKind.EOF,
    ]


def test_tokenizes_atomic_access_and_order_keywords() -> None:
    tokens = tokenize(
        "atomic_load atomic_store atomic_exchange atomic_compare_exchange "
        "atomic_fetch_add atomic_fetch_sub atomic_fetch_and atomic_fetch_or "
        "atomic_fetch_xor compiler_fence thread_fence relaxed acquire release "
        "acq_rel seq_cst"
    )

    assert [token.kind for token in tokens] == [
        TokenKind.ATOMIC_LOAD,
        TokenKind.ATOMIC_STORE,
        TokenKind.ATOMIC_EXCHANGE,
        TokenKind.ATOMIC_COMPARE_EXCHANGE,
        TokenKind.ATOMIC_FETCH_ADD,
        TokenKind.ATOMIC_FETCH_SUB,
        TokenKind.ATOMIC_FETCH_AND,
        TokenKind.ATOMIC_FETCH_OR,
        TokenKind.ATOMIC_FETCH_XOR,
        TokenKind.COMPILER_FENCE,
        TokenKind.THREAD_FENCE,
        TokenKind.RELAXED,
        TokenKind.ACQUIRE,
        TokenKind.RELEASE,
        TokenKind.ACQ_REL,
        TokenKind.SEQ_CST,
        TokenKind.EOF,
    ]


def test_tokenizes_external_declaration_abi_string() -> None:
    tokens = tokenize('extern "mylang" i64 answer();')

    assert [token.kind for token in tokens] == [
        TokenKind.EXTERN,
        TokenKind.STRING,
        TokenKind.I64,
        TokenKind.IDENTIFIER,
        TokenKind.LEFT_PAREN,
        TokenKind.RIGHT_PAREN,
        TokenKind.SEMICOLON,
        TokenKind.EOF,
    ]
    assert tokens[1].lexeme == '"mylang"'


def test_tokenizes_exported_function_prefix() -> None:
    tokens = tokenize('export "mylang" i64 answer() { return 42; }')

    assert [token.kind for token in tokens[:4]] == [
        TokenKind.EXPORT,
        TokenKind.STRING,
        TokenKind.I64,
        TokenKind.IDENTIFIER,
    ]
    assert tokens[1].lexeme == '"mylang"'


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ('extern "mylang', "1:8: unterminated string literal"),
        ('extern "my\\lang"', "1:8: unknown escape sequence \\l"),
        ('extern "my\nlang"', "1:8: unterminated string literal"),
    ],
)
def test_rejects_invalid_abi_strings(source: str, message: str) -> None:
    with pytest.raises(LexerError) as error:
        tokenize(source)

    assert str(error.value) == message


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


def test_tokenizes_bitwise_operators() -> None:
    tokens = tokenize("& | ^ ~")

    assert [token.kind for token in tokens] == [
        TokenKind.AMPERSAND,
        TokenKind.PIPE,
        TokenKind.CARET,
        TokenKind.TILDE,
        TokenKind.EOF,
    ]


def test_tokenizes_shift_operators_without_changing_single_angle_brackets() -> None:
    tokens = tokenize("< << >>")

    assert [token.kind for token in tokens] == [
        TokenKind.LESS,
        TokenKind.LEFT_SHIFT,
        TokenKind.RIGHT_SHIFT,
        TokenKind.EOF,
    ]


def test_tokenizes_bitcast_with_a_type_argument() -> None:
    tokens = tokenize("bitcast<u64>(value)")

    assert [token.kind for token in tokens] == [
        TokenKind.BITCAST,
        TokenKind.LESS,
        TokenKind.U64,
        TokenKind.GREATER,
        TokenKind.LEFT_PAREN,
        TokenKind.IDENTIFIER,
        TokenKind.RIGHT_PAREN,
        TokenKind.EOF,
    ]


def test_tokenizes_eight_bit_integer_type_keywords() -> None:
    tokens = tokenize("i8 signed = 0; u8 unsigned = 255;")

    assert [token.kind for token in tokens] == [
        TokenKind.I8,
        TokenKind.IDENTIFIER,
        TokenKind.EQUAL,
        TokenKind.INTEGER,
        TokenKind.SEMICOLON,
        TokenKind.U8,
        TokenKind.IDENTIFIER,
        TokenKind.EQUAL,
        TokenKind.INTEGER,
        TokenKind.SEMICOLON,
        TokenKind.EOF,
    ]


def test_tokenizes_sixteen_and_thirty_two_bit_integer_type_keywords() -> None:
    tokens = tokenize("i16 a = 0; u16 b = 0; i32 c = 0; u32 d = 0;")

    assert [token.kind for token in tokens] == [
        TokenKind.I16,
        TokenKind.IDENTIFIER,
        TokenKind.EQUAL,
        TokenKind.INTEGER,
        TokenKind.SEMICOLON,
        TokenKind.U16,
        TokenKind.IDENTIFIER,
        TokenKind.EQUAL,
        TokenKind.INTEGER,
        TokenKind.SEMICOLON,
        TokenKind.I32,
        TokenKind.IDENTIFIER,
        TokenKind.EQUAL,
        TokenKind.INTEGER,
        TokenKind.SEMICOLON,
        TokenKind.U32,
        TokenKind.IDENTIFIER,
        TokenKind.EQUAL,
        TokenKind.INTEGER,
        TokenKind.SEMICOLON,
        TokenKind.EOF,
    ]


def test_tokenizes_named_width_conversion_operations() -> None:
    tokens = tokenize("widen<u64>(small) truncate<u8>(large)")

    assert [token.kind for token in tokens] == [
        TokenKind.WIDEN,
        TokenKind.LESS,
        TokenKind.U64,
        TokenKind.GREATER,
        TokenKind.LEFT_PAREN,
        TokenKind.IDENTIFIER,
        TokenKind.RIGHT_PAREN,
        TokenKind.TRUNCATE,
        TokenKind.LESS,
        TokenKind.U8,
        TokenKind.GREATER,
        TokenKind.LEFT_PAREN,
        TokenKind.IDENTIFIER,
        TokenKind.RIGHT_PAREN,
        TokenKind.EOF,
    ]


def test_tokenizes_complete_relational_operator_family() -> None:
    tokens = tokenize("a < b <= c > d >= e")

    assert [token.kind for token in tokens] == [
        TokenKind.IDENTIFIER,
        TokenKind.LESS,
        TokenKind.IDENTIFIER,
        TokenKind.LESS_EQUAL,
        TokenKind.IDENTIFIER,
        TokenKind.GREATER,
        TokenKind.IDENTIFIER,
        TokenKind.GREATER_EQUAL,
        TokenKind.IDENTIFIER,
        TokenKind.EOF,
    ]


def test_tokenizes_boolean_logical_operators_without_breaking_not_equal() -> None:
    tokens = tokenize("!a && b || c != d")

    assert [token.kind for token in tokens] == [
        TokenKind.BANG,
        TokenKind.IDENTIFIER,
        TokenKind.AMPERSAND_AMPERSAND,
        TokenKind.IDENTIFIER,
        TokenKind.PIPE_PIPE,
        TokenKind.IDENTIFIER,
        TokenKind.BANG_EQUAL,
        TokenKind.IDENTIFIER,
        TokenKind.EOF,
    ]


def test_tokenizes_division_and_remainder_without_breaking_comments() -> None:
    tokens = tokenize("left / right % modulus // ignored / %\n42")

    assert [token.kind for token in tokens] == [
        TokenKind.IDENTIFIER,
        TokenKind.SLASH,
        TokenKind.IDENTIFIER,
        TokenKind.PERCENT,
        TokenKind.IDENTIFIER,
        TokenKind.INTEGER,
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


def test_tokenizes_hexadecimal_integer_literals() -> None:
    tokens = tokenize("0x2a 0XFF")

    assert tokens[:2] == [
        Token(TokenKind.INTEGER, "0x2a", line=1, column=1, value=42),
        Token(TokenKind.INTEGER, "0XFF", line=1, column=6, value=255),
    ]


def test_tokenizes_binary_integer_literals() -> None:
    tokens = tokenize("0b101010 0B11111111")

    assert tokens[:2] == [
        Token(TokenKind.INTEGER, "0b101010", line=1, column=1, value=42),
        Token(TokenKind.INTEGER, "0B11111111", line=1, column=10, value=255),
    ]


def test_allows_digit_separators_between_digits_in_every_base() -> None:
    tokens = tokenize("1_000 0xff_ff 0b1010_1010")

    assert [(token.lexeme, token.value) for token in tokens[:-1]] == [
        ("1_000", 1000),
        ("0xff_ff", 65535),
        ("0b1010_1010", 170),
    ]


def test_leading_zeroes_do_not_create_octal_literals() -> None:
    token = tokenize("010")[0]

    assert token.value == 10


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("1_", "1:2: digit separator must appear between digits"),
        ("1__0", "1:2: digit separator must appear between digits"),
        ("0x_ff", "1:3: digit separator must appear between digits"),
        ("0xff_", "1:5: digit separator must appear between digits"),
        ("0b_1", "1:3: digit separator must appear between digits"),
        ("0b1__0", "1:4: digit separator must appear between digits"),
    ],
)
def test_rejects_misplaced_digit_separators(source: str, expected: str) -> None:
    with pytest.raises(LexerError) as error:
        tokenize(source)

    assert str(error.value) == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "0x",
            "1:1: hexadecimal integer literal requires at least one digit",
        ),
        (
            "0b",
            "1:1: binary integer literal requires at least one digit",
        ),
        (
            "0x1g",
            "1:4: invalid digit 'g' in hexadecimal integer literal",
        ),
        (
            "0b102",
            "1:5: invalid digit '2' in binary integer literal",
        ),
    ],
)
def test_rejects_missing_or_invalid_prefixed_digits(
    source: str,
    expected: str,
) -> None:
    with pytest.raises(LexerError) as error:
        tokenize(source)

    assert str(error.value) == expected


def test_rejects_an_integer_literal_above_the_u64_maximum() -> None:
    with pytest.raises(LexerError) as error:
        tokenize("18446744073709551616")

    assert str(error.value) == (
        "1:1: integer literal exceeds maximum supported value 18446744073709551615"
    )


@pytest.mark.parametrize(
    "source",
    [
        "0x1_0000_0000_0000_0000",
        (
            "0b1_0000_0000_0000_0000_0000_0000_0000_0000"
            "_0000_0000_0000_0000_0000_0000_0000_0000"
        ),
    ],
)
def test_rejects_nondecimal_literals_above_the_u64_maximum(source: str) -> None:
    with pytest.raises(LexerError) as error:
        tokenize(source)

    assert str(error.value) == (
        "1:1: integer literal exceeds maximum supported value 18446744073709551615"
    )


def test_long_decimal_literals_use_language_limits() -> None:
    padded = "0" * 5000 + "42"
    token = tokenize(padded)[0]
    assert token.value == 42
    assert token.lexeme == padded
    with pytest.raises(LexerError, match="2:3: integer literal exceeds maximum"):
        tokenize("\n  " + "9" * 5000)
