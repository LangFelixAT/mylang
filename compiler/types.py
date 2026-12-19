"""Resolved types understood by MyLang semantic analysis."""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Callable, Mapping
from typing import TypeAlias

from compiler.ast import (
    ArrayTypeSyntax,
    SliceTypeSyntax,
    ConstTypeSyntax,
    Expression,
    FunctionTypeSyntax,
    NamedTypeSyntax,
    PointerTypeSyntax,
    TypeSyntax,
)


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
class EnumType(IntegerType):
    """Nominal 32-bit unsigned integer with named discriminants."""

    members: tuple[str, ...]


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


@dataclass(frozen=True, slots=True)
class SliceType(StructType):
    """Borrowed, bounded storage with a compiler-owned descriptor layout."""

    element_type: Type

    def __init__(self, element_type: Type):
        object.__setattr__(self, "name", f"slice<{format_type(element_type)}>")
        object.__setattr__(self, "element_type", element_type)


@dataclass(frozen=True, slots=True)
class ConstType:
    """Read-only storage; its representation is identical to the inner type."""

    inner: Type


@dataclass(frozen=True, slots=True)
class FunctionType:
    """A MyLang-ABI code address. This is not a data pointer."""
    parameters: tuple[Type, ...]
    result: Type


Type: TypeAlias = (
    IntegerType | BoolType | PointerType | ArrayType | StructType | ConstType | FunctionType
)


def unqualified(type_: Type) -> Type:
    """Remove outer storage qualification, keeping all nested permissions."""

    return type_.inner if isinstance(type_, ConstType) else type_


def qualified(type_: Type) -> ConstType:
    """Apply idempotent read-only storage qualification."""

    return ConstType(unqualified(type_))


def can_initialize(source: Type, target: Type) -> bool:
    """Allow a value copy or an immediate, never deep, pointer permission reduction."""

    source, target = unqualified(source), unqualified(target)
    if isinstance(source, SliceType) and isinstance(target, SliceType):
        return source == target or (
            isinstance(target.element_type, ConstType)
            and source.element_type == target.element_type.inner
        )
    return source == target or (
        isinstance(source, PointerType)
        and isinstance(target, PointerType)
        and isinstance(target.pointee, ConstType)
        and unqualified(source.pointee) == target.pointee.inner
    )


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

    if isinstance(type_, ConstType):
        return f"const {format_type(type_.inner)}"
    if isinstance(type_, IntegerType):
        return type_.spelling
    if isinstance(type_, FunctionType):
        args = ", ".join(format_type(t) for t in type_.parameters)
        return f"fnptr({args}):{format_type(type_.result)}"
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
    resolve_count: Callable[[int | Expression | None], int] | None = None,
    resolve_child: Callable[[TypeSyntax], Type] | None = None,
) -> Type:
    """Resolve parsed type syntax to the corresponding semantic type."""

    def child(syntax: TypeSyntax) -> Type:
        if resolve_child is not None:
            return resolve_child(syntax)
        return resolve_type_syntax(syntax, named_types, resolve_count)

    if isinstance(type_syntax, SliceTypeSyntax):
        return SliceType(child(type_syntax.element_type))
    if isinstance(type_syntax, FunctionTypeSyntax):
        return FunctionType(tuple(child(t) for t in type_syntax.parameters), child(type_syntax.result))
    if isinstance(type_syntax, ConstTypeSyntax):
        return qualified(child(type_syntax.inner))
    if isinstance(type_syntax, NamedTypeSyntax):
        if type_syntax.name in BUILTIN_TYPES:
            return BUILTIN_TYPES[type_syntax.name]
        if named_types is not None and type_syntax.name in named_types:
            return named_types[type_syntax.name]
        raise TypeError(f"unknown type name: {type_syntax.name}")
    if isinstance(type_syntax, PointerTypeSyntax):
        return PointerType(child(type_syntax.pointee))
    if isinstance(type_syntax, ArrayTypeSyntax):
        element = child(type_syntax.element_type)
        length = type_syntax.length
        if resolve_count is not None:
            length = resolve_count(length)
        if not isinstance(length, int):
            raise TypeError("array length expression requires semantic analysis")
        array = ArrayType(
            length=length,
            element_type=unqualified(element),
        )
        return qualified(array) if isinstance(element, ConstType) else array
    raise TypeError(f"unsupported type syntax: {type(type_syntax).__name__}")
