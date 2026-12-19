"""Token definitions shared by the MyLang lexer and parser."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto


class TokenKind(Enum):
    """Kinds of tokens recognized by MyLang."""

    ENUM = auto()
    SWITCH = auto()
    CASE = auto()
    DEFAULT = auto()
    FNPTR = auto()
    FNREF = auto()
    INVOKE = auto()
    ALIAS = auto()
    STRUCT = auto()
    CONST = auto()
    CONSTEXPR = auto()
    EXTERN = auto()
    EXPORT = auto()
    RETURN = auto()
    I8 = auto()
    U8 = auto()
    I16 = auto()
    U16 = auto()
    I32 = auto()
    U32 = auto()
    I64 = auto()
    U64 = auto()
    BOOL = auto()
    TRUE = auto()
    FALSE = auto()
    IF = auto()
    ELSE = auto()
    WHILE = auto()
    FOR = auto()
    BREAK = auto()
    CONTINUE = auto()
    BITCAST = auto()
    WIDEN = auto()
    TRUNCATE = auto()
    TO_ADDRESS = auto()
    FROM_ADDRESS = auto()
    PTRCAST = auto()
    SLICE = auto()
    LEN = auto()
    SIZEOF = auto()
    ALIGNOF = auto()
    VOLATILE_LOAD = auto()
    VOLATILE_STORE = auto()
    ATOMIC_LOAD = auto()
    ATOMIC_STORE = auto()
    ATOMIC_EXCHANGE = auto()
    ATOMIC_COMPARE_EXCHANGE = auto()
    ATOMIC_FETCH_ADD = auto()
    ATOMIC_FETCH_SUB = auto()
    ATOMIC_FETCH_AND = auto()
    ATOMIC_FETCH_OR = auto()
    ATOMIC_FETCH_XOR = auto()
    COMPILER_FENCE = auto()
    THREAD_FENCE = auto()
    RELAXED = auto()
    ACQUIRE = auto()
    RELEASE = auto()
    ACQ_REL = auto()
    SEQ_CST = auto()

    IDENTIFIER = auto()
    INTEGER = auto()
    STRING = auto()
    BYTE_STRING = auto()
    C_STRING = auto()
    CHARACTER = auto()
    BYTE_CHARACTER = auto()

    LEFT_PAREN = auto()
    RIGHT_PAREN = auto()
    LEFT_BRACE = auto()
    RIGHT_BRACE = auto()
    LEFT_BRACKET = auto()
    RIGHT_BRACKET = auto()
    PLUS = auto()
    MINUS = auto()
    STAR = auto()
    SLASH = auto()
    PERCENT = auto()
    EQUAL = auto()
    EQUAL_EQUAL = auto()
    BANG_EQUAL = auto()
    LESS = auto()
    LESS_EQUAL = auto()
    GREATER = auto()
    GREATER_EQUAL = auto()
    LEFT_SHIFT = auto()
    RIGHT_SHIFT = auto()
    AMPERSAND = auto()
    AMPERSAND_AMPERSAND = auto()
    PIPE = auto()
    PIPE_PIPE = auto()
    CARET = auto()
    TILDE = auto()
    BANG = auto()
    COMMA = auto()
    SEMICOLON = auto()
    COLON = auto()
    DOT = auto()

    EOF = auto()


@dataclass(frozen=True, slots=True)
class Token:
    """A categorized piece of source text and its starting location."""

    kind: TokenKind
    lexeme: str
    line: int
    column: int
    value: int | bytes | None = None
