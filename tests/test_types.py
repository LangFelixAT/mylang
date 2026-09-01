from compiler.types import BOOL, I64, U8, PointerType, StructType, format_type


def test_formats_resolved_scalar_and_nested_pointer_types() -> None:
    assert format_type(I64) == "i64"
    assert format_type(U8) == "u8"
    assert format_type(BOOL) == "bool"
    assert format_type(PointerType(PointerType(I64))) == "**i64"
    assert format_type(StructType("Pair")) == "Pair"
