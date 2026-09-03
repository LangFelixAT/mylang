"""Resolved types understood by MyLang semantic analysis."""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping
from typing import TypeAlias

from compiler.ast import ArrayTypeSyntax, NamedTypeSyntax, PointerTypeSyntax, TypeSyntax


@dataclass(frozen=True, slots=True)
class IntegerType:
    """A fixed-width signed or unsigned integer type."""

    width: int
    signed: bool
    spelling: str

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
class ArrayType:
    """A fixed number of contiguously stored values."""

    length: int
    element_type: Type


@dataclass(frozen=True, slots=True)
class StructType:
    """A nominal structure type."""

    name: str


Type: TypeAlias = IntegerType | BoolType | PointerType | ArrayType | StructType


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


I8 = IntegerType(width=8, signed=True, spelling="i8")
U8 = IntegerType(width=8, signed=False, spelling="u8")
I16 = IntegerType(width=16, signed=True, spelling="i16")
U16 = IntegerType(width=16, signed=False, spelling="u16")
I32 = IntegerType(width=32, signed=True, spelling="i32")
U32 = IntegerType(width=32, signed=False, spelling="u32")
I64 = IntegerType(width=64, signed=True, spelling="i64")
U64 = IntegerType(width=64, signed=False, spelling="u64")
USIZE = IntegerType(width=64, signed=False, spelling="usize")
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
    "usize": USIZE,
}


def format_type(type_: Type) -> str:
    """Return the canonical MyLang spelling of a resolved type."""

    if isinstance(type_, IntegerType):
        return type_.spelling
    if isinstance(type_, BoolType):
        return "bool"
    if isinstance(type_, PointerType):
        return f"*{format_type(type_.pointee)}"
    if isinstance(type_, StructType):
        return type_.name
    if isinstance(type_, ArrayType):
        return f"[{type_.length}]{format_type(type_.element_type)}"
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
    if isinstance(type_syntax, ArrayTypeSyntax):
        return ArrayType(
            length=type_syntax.length,
            element_type=resolve_type_syntax(type_syntax.element_type, named_types),
        )
    raise TypeError(f"unsupported type syntax: {type(type_syntax).__name__}")
