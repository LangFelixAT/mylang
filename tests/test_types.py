from compiler.types import (
    BOOL,
    I64,
    U8,
    U64,
    USIZE,
    ArrayType,
    PointerType,
    StructType,
    format_type,
)


def test_formats_resolved_scalar_and_nested_pointer_types() -> None:
    assert format_type(I64) == "i64"
    assert format_type(U8) == "u8"
    assert format_type(BOOL) == "bool"
    assert format_type(PointerType(PointerType(I64))) == "**i64"
    assert format_type(StructType("Pair")) == "Pair"


def test_formats_arrays_and_keeps_usize_distinct_from_u64() -> None:
    array_type = ArrayType(length=2, element_type=PointerType(ArrayType(4, U8)))

    assert format_type(array_type) == "[2]*[4]u8"
    assert format_type(USIZE) == "usize"
    assert USIZE != U64
