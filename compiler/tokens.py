"""Token definitions shared by the MyLang lexer and parser."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto


class TokenKind(Enum):
    """Kinds of tokens recognized by the version-zero language."""

    FN = auto()
    RETURN = auto()
    I64 = auto()

    IDENTIFIER = auto()
    INTEGER = auto()

    LEFT_PAREN = auto()
    RIGHT_PAREN = auto()
    LEFT_BRACE = auto()
    RIGHT_BRACE = auto()
    ARROW = auto()
    PLUS = auto()
    MINUS = auto()
    STAR = auto()
    SEMICOLON = auto()

    EOF = auto()


@dataclass(frozen=True, slots=True)
class Token:
    """A categorized piece of source text and its starting location."""

    kind: TokenKind
    lexeme: str
    line: int
    column: int
    value: int | None = None
