"""Shared metadata for fixed-width integer types."""

INTEGER_MAXIMUMS = {
    "i8": 2**7 - 1,
    "u8": 2**8 - 1,
    "i16": 2**15 - 1,
    "u16": 2**16 - 1,
    "i32": 2**31 - 1,
    "u32": 2**32 - 1,
    "i64": 2**63 - 1,
    "u64": 2**64 - 1,
}

INTEGER_MINIMUMS = {
    "i8": -(2**7),
    "u8": 0,
    "i16": -(2**15),
    "u16": 0,
    "i32": -(2**31),
    "u32": 0,
    "i64": -(2**63),
    "u64": 0,
}

INTEGER_WIDTHS = {
    "i8": 8,
    "u8": 8,
    "i16": 16,
    "u16": 16,
    "i32": 32,
    "u32": 32,
    "i64": 64,
    "u64": 64,
}

INTEGER_TYPES = frozenset(INTEGER_WIDTHS)


def is_unsigned_integer(type_name: str) -> bool:
    """Return whether type_name names a supported unsigned integer type."""
    return type_name in INTEGER_TYPES and type_name.startswith("u")
