"""Resolved types understood by MyLang semantic analysis."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TypeAlias

from compiler.ast import NamedTypeSyntax, PointerTypeSyntax, TypeSyntax


@dataclass(frozen=True, slots=True)
class IntegerType:
    """A fixed-width signed or unsigned integer type."""

    width: int
    signed: bool

    @property
    def minimum(self) -> int:
        """Return the smallest value represented by this type."""

        return -(2 ** (self.width - 1)) if self.signed else 0

    @property
    def maximum(self) -> int:
        """Return the largest value represented by this type."""

        value_bits = self.width - 1 if self.signed else self.width
        return 2**value_bits - 1


@dataclass(frozen=True, slots=True)
class BoolType:
    """The Boolean value type."""


@dataclass(frozen=True, slots=True)
class PointerType:
    """A raw pointer to another resolved type."""

    pointee: Type


Type: TypeAlias = IntegerType | BoolType | PointerType

I8 = IntegerType(width=8, signed=True)
U8 = IntegerType(width=8, signed=False)
I16 = IntegerType(width=16, signed=True)
U16 = IntegerType(width=16, signed=False)
I32 = IntegerType(width=32, signed=True)
U32 = IntegerType(width=32, signed=False)
I64 = IntegerType(width=64, signed=True)
U64 = IntegerType(width=64, signed=False)
BOOL = BoolType()

BUILTIN_TYPES: dict[str, Type] = {
    "i8": I8,
    "u8": U8,
    "i16": I16,
    "u16": U16,
    "i32": I32,
    "u32": U32,
    "i64": I64,
    "u64": U64,
    "bool": BOOL,
}


def format_type(type_: Type) -> str:
    """Return the canonical MyLang spelling of a resolved type."""

    if isinstance(type_, IntegerType):
        prefix = "i" if type_.signed else "u"
        return f"{prefix}{type_.width}"
    if isinstance(type_, BoolType):
        return "bool"
    if isinstance(type_, PointerType):
        return f"*{format_type(type_.pointee)}"
    raise TypeError(f"unsupported resolved type: {type(type_).__name__}")


def resolve_type_syntax(type_syntax: TypeSyntax) -> Type:
    """Resolve parsed type syntax to the corresponding semantic type."""

    if isinstance(type_syntax, NamedTypeSyntax):
        try:
            return BUILTIN_TYPES[type_syntax.name]
        except KeyError as error:
            raise TypeError(f"unknown type name: {type_syntax.name}") from error
    if isinstance(type_syntax, PointerTypeSyntax):
        return PointerType(resolve_type_syntax(type_syntax.pointee))
    raise TypeError(f"unsupported type syntax: {type(type_syntax).__name__}")
