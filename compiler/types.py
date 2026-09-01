"""Resolved types understood by MyLang semantic analysis."""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping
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


@dataclass(frozen=True, slots=True)
class StructType:
    """A nominal structure type."""

    name: str


Type: TypeAlias = IntegerType | BoolType | PointerType | StructType


@dataclass(frozen=True, slots=True)
class StructField:
    """A resolved structure field and its byte offset."""

    name: str
    type: Type
    offset: int


@dataclass(frozen=True, slots=True)
class StructLayout:
    """The resolved natural layout of a structure."""

    type: StructType
    fields: tuple[StructField, ...]
    size: int
    alignment: int

    def field(self, name: str) -> StructField | None:
        """Return a field by name, if it exists."""

        return next((field for field in self.fields if field.name == name), None)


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
    if isinstance(type_, StructType):
        return type_.name
    raise TypeError(f"unsupported resolved type: {type(type_).__name__}")


def resolve_type_syntax(
    type_syntax: TypeSyntax,
    named_types: Mapping[str, Type] | None = None,
) -> Type:
    """Resolve parsed type syntax to the corresponding semantic type."""

    if isinstance(type_syntax, NamedTypeSyntax):
        if type_syntax.name in BUILTIN_TYPES:
            return BUILTIN_TYPES[type_syntax.name]
        if named_types is not None and type_syntax.name in named_types:
            return named_types[type_syntax.name]
        raise TypeError(f"unknown type name: {type_syntax.name}")
    if isinstance(type_syntax, PointerTypeSyntax):
        return PointerType(resolve_type_syntax(type_syntax.pointee, named_types))
    raise TypeError(f"unsupported type syntax: {type(type_syntax).__name__}")
