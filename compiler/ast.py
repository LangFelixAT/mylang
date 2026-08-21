"""Abstract syntax tree nodes for MyLang."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import TypeAlias


class BinaryOperator(Enum):
    """Binary operations supported by the language."""

    ADD = auto()
    SUBTRACT = auto()
    MULTIPLY = auto()


@dataclass(frozen=True, slots=True)
class IntegerLiteral:
    value: int


@dataclass(frozen=True, slots=True)
class BinaryExpression:
    left: Expression
    operator: BinaryOperator
    right: Expression


Expression: TypeAlias = IntegerLiteral | BinaryExpression


@dataclass(frozen=True, slots=True)
class ReturnStatement:
    expression: Expression


@dataclass(frozen=True, slots=True)
class Function:
    name: str
    return_type: str
    body: ReturnStatement


@dataclass(frozen=True, slots=True)
class Program:
    function: Function
