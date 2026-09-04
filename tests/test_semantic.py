import pytest

from compiler.lexer import tokenize
from compiler.parser import parse
from compiler.semantic import SemanticError, analyze
from compiler.types import BOOL, I8, I64, U8, U64, ArrayType, PointerType, StructType


def test_analysis_resolves_struct_fields_and_natural_layout() -> None:
    program = parse(
        tokenize(
            """struct Record {
    u8 tag;
    i64 value;
    bool ready;
}

i64 main() {
    Record record = Record { tag: 1, value: 42, ready: true };
    return record.value;
}
"""
        )
    )

    analysis = analyze(program)
    struct_type = StructType(name="Record")
    layout = analysis.layout_of(struct_type)
    declaration = program.functions[0].body.statements[0]
    return_statement = program.functions[0].body.statements[1]

    assert layout.size == 24
    assert layout.alignment == 8
    assert [(field.name, field.type, field.offset) for field in layout.fields] == [
        ("tag", U8, 0),
        ("value", I64, 8),
        ("ready", BOOL, 16),
    ]
    assert analysis.type_of(declaration.initializer) == struct_type
    assert analysis.type_of(return_statement.expression) == I64


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (
            """struct Pair { i64 value; }
struct Pair { i64 value; }
i64 main() { return 42; }
""",
            "duplicate type 'Pair'",
        ),
        (
            """struct Empty {}
i64 main() { return 42; }
""",
            "struct 'Empty' must declare at least one field",
        ),
        (
            """struct Pair { i64 value; i64 value; }
i64 main() { return 42; }
""",
            "duplicate field 'value' in struct 'Pair'",
        ),
        (
            """struct Wrapper { Missing value; }
i64 main() { return 42; }
""",
            "unknown type 'Missing'",
        ),
        (
            """struct Node { Node next; }
i64 main() { return 42; }
""",
            "struct 'Node' contains a recursive value",
        ),
        (
            """struct Node { [1]Node children; }
i64 main() { return 42; }
""",
            "struct 'Node' contains a recursive value",
        ),
    ],
)
def test_rejects_invalid_struct_definitions(source: str, message: str) -> None:
    with pytest.raises(SemanticError) as error:
        analyze(parse(tokenize(source)))

    assert message in str(error.value)


def test_allows_recursive_structs_through_pointers() -> None:
    program = parse(
        tokenize(
            """struct Node {
    i64 value;
    *Node next;
}

i64 main() {
    return 42;
}
"""
        )
    )

    layout = analyze(program).layout_of(StructType("Node"))

    assert layout.size == 16
    assert layout.alignment == 8


@pytest.mark.parametrize(
    ("initializer", "message"),
    [
        ("Pair { left: 20 }", "missing initializer for field 'right'"),
        (
            "Pair { left: 20, left: 21, right: 22 }",
            "duplicate initializer for field 'left'",
        ),
        (
            "Pair { left: 20, middle: 21, right: 22 }",
            "struct 'Pair' has no field 'middle'",
        ),
        (
            "Pair { left: true, right: 22 }",
            "field 'left' requires 'i64', found 'bool'",
        ),
    ],
)
def test_rejects_invalid_struct_initializers(
    initializer: str,
    message: str,
) -> None:
    source = f"""struct Pair {{
    i64 left;
    i64 right;
}}

i64 main() {{
    Pair pair = {initializer};
    return 42;
}}
"""

    with pytest.raises(SemanticError) as error:
        analyze(parse(tokenize(source)))

    assert message in str(error.value)


def test_rejects_unknown_fields_and_struct_equality() -> None:
    unknown_field = """struct Pair { i64 value; }
i64 main() {
    Pair pair = Pair { value: 42 };
    return pair.missing;
}
"""
    with pytest.raises(SemanticError) as field_error:
        analyze(parse(tokenize(unknown_field)))
    assert "struct 'Pair' has no field 'missing'" in str(field_error.value)

    equality = """struct Pair { i64 value; }
i64 main() {
    Pair left = Pair { value: 20 };
    Pair right = Pair { value: 22 };
    bool same = left == right;
    return 42;
}
"""
    with pytest.raises(SemanticError) as equality_error:
        analyze(parse(tokenize(equality)))
    assert "operator '==' is not defined for struct type 'Pair'" in str(
        equality_error.value
    )


def test_analysis_exposes_resolved_nested_pointer_types() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 value = 42;
    *i64 pointer = &value;
    **i64 pointer_to_pointer = &pointer;
    return **pointer_to_pointer;
}
"""
        )
    )

    analysis = analyze(program)
    pointer_initializer = program.functions[0].body.statements[2].initializer
    return_expression = program.functions[0].body.statements[3].expression

    assert analysis.type_of(pointer_initializer) == PointerType(PointerType(I64))
    assert analysis.type_of(return_expression) == I64


def test_reports_an_unknown_variable() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    return missing;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "2:12: unknown variable 'missing'"


def test_variable_is_not_visible_in_its_own_initializer() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 x = x + 1;
    return 0;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "2:13: unknown variable 'x'"


def test_reports_a_duplicate_variable() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 x = 20;
    i64 x = 22;
    return x;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "3:9: duplicate variable 'x'"


def test_reports_assignment_to_an_unknown_variable() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    missing = 42;
    return 0;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "2:5: unknown variable 'missing'"


def test_rejects_an_initializer_with_the_wrong_type() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool answer = 42;
    return 0;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:10: cannot initialize variable 'answer' of type 'bool' with 'i64'"
    )


def test_comparison_expression_has_boolean_type() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool answer = 20 < 22;
    return 0;
}
"""
        )
    )

    analyze(program)


def test_arithmetic_requires_integer_operands() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 answer = true + 1;
    return answer;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:23: operator '+' requires operands of the same integer type, "
        "found 'bool' and 'i64'"
    )


def test_bitwise_and_accepts_matching_integer_operands() -> None:
    program = parse(
        tokenize(
            """u64 mask(u64 value) {
    return value & 0xFF;
}

i64 main() {
    return 42;
}
"""
        )
    )

    analyze(program)


@pytest.mark.parametrize("operator", ["|", "^"])
def test_other_binary_bitwise_operators_accept_matching_integer_operands(
    operator: str,
) -> None:
    program = parse(
        tokenize(
            f"""i64 combine(i64 left, i64 right) {{
    return left {operator} right;
}}

i64 main() {{
    return 42;
}}
"""
        )
    )

    analyze(program)


def test_bitwise_complement_preserves_its_integer_type() -> None:
    program = parse(
        tokenize(
            """u64 invert(u64 value) {
    return ~value;
}

i64 main() {
    return 42;
}
"""
        )
    )

    analyze(program)


@pytest.mark.parametrize("operator", ["&", "^", "|"])
def test_binary_bitwise_operators_require_matching_integer_operands(
    operator: str,
) -> None:
    program = parse(
        tokenize(
            f"""i64 main() {{
    i64 integer = 1;
    bool flag = true;
    i64 result = integer {operator} flag;
    return result;
}}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        f"4:26: operator {operator!r} requires operands "
        "of the same integer type, found 'i64' and 'bool'"
    )


def test_bitwise_complement_requires_an_integer_operand() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool value = ~true;
    return 42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:18: operator '~' requires an integer operand, found 'bool'"
    )


def test_shifts_preserve_the_left_integer_type_and_use_u64_counts() -> None:
    program = parse(
        tokenize(
            """i64 shift_signed(i64 value, u64 count) {
    return value >> count;
}

u64 shift_unsigned(u64 value) {
    return value << 3;
}

i64 main() {
    return 42;
}
"""
        )
    )

    analyze(program)


def test_shift_count_must_be_u64() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 value = 1;
    i64 count = 1;
    return value << count;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "4:18: operator '<<' requires an integer left operand "
        "and a 'u64' shift count, found 'i64' and 'i64'"
    )


def test_shift_left_operand_must_be_an_integer() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool value = true;
    return value >> 1;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "3:18: operator '>>' requires an integer left operand "
        "and a 'u64' shift count, found 'bool' and 'u64'"
    )


def test_bitcast_changes_signedness_without_changing_integer_width() -> None:
    program = parse(
        tokenize(
            """u64 as_unsigned(i64 value) {
    return bitcast<u64>(value);
}

i64 as_signed(u64 value) {
    return bitcast<i64>(value);
}

i64 main() {
    return 42;
}
"""
        )
    )

    analyze(program)


def test_bitcast_target_does_not_contextually_type_its_literal_operand() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    u64 value = bitcast<u64>(0xffff_ffff_ffff_ffff);
    return 42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:30: integer literal 0xffff_ffff_ffff_ffff does not fit in type 'i64'"
    )


@pytest.mark.parametrize(
    ("source_type", "target_type"),
    [
        ("i64", "bool"),
        ("bool", "i64"),
    ],
)
def test_bitcast_requires_same_width_integer_types(
    source_type: str,
    target_type: str,
) -> None:
    program = parse(
        tokenize(
            f"""{target_type} invalid({source_type} value) {{
    return bitcast<{target_type}>(value);
}}

i64 main() {{
    return 42;
}}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:12: bitcast requires source and target integer types "
        f"of the same width, found {source_type!r} and {target_type!r}"
    )


def test_widen_accepts_exactly_lossless_integer_range_conversions() -> None:
    program = parse(
        tokenize(
            """u64 widen_unsigned(u8 value) {
    return widen<u64>(value);
}

i64 widen_unsigned_to_signed(u8 value) {
    return widen<i64>(value);
}

i64 widen_signed(i8 value) {
    return widen<i64>(value);
}

i64 main() {
    return 42;
}
"""
        )
    )

    analyze(program)


@pytest.mark.parametrize(
    ("source_type", "target_type"),
    [
        ("i8", "u64"),
        ("i16", "u32"),
        ("i32", "u64"),
        ("u32", "i32"),
        ("u64", "u8"),
        ("i64", "u64"),
        ("bool", "i64"),
        ("i8", "bool"),
    ],
)
def test_widen_requires_a_wider_target_containing_the_source_range(
    source_type: str,
    target_type: str,
) -> None:
    program = parse(
        tokenize(
            f"""{target_type} invalid({source_type} value) {{
    return widen<{target_type}>(value);
}}

i64 main() {{
    return 42;
}}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:12: widen requires a wider integer target whose range contains "
        f"the source type, found {source_type!r} and {target_type!r}"
    )


def test_truncate_accepts_narrower_integer_targets() -> None:
    program = parse(
        tokenize(
            """u8 truncate_unsigned(u64 value) {
    return truncate<u8>(value);
}

i8 truncate_signed(i64 value) {
    return truncate<i8>(value);
}

i8 truncate_mixed(u64 value) {
    return truncate<i8>(value);
}

i64 main() {
    return 42;
}
"""
        )
    )

    analyze(program)


@pytest.mark.parametrize(
    ("source_type", "target_type"),
    [
        ("u8", "u64"),
        ("u16", "u32"),
        ("u32", "u32"),
        ("i32", "u32"),
        ("i64", "u64"),
        ("bool", "i8"),
        ("u64", "bool"),
    ],
)
def test_truncate_requires_a_narrower_integer_target(
    source_type: str,
    target_type: str,
) -> None:
    program = parse(
        tokenize(
            f"""{target_type} invalid({source_type} value) {{
    return truncate<{target_type}>(value);
}}

i64 main() {{
    return 42;
}}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:12: truncate requires a narrower integer target, "
        f"found {source_type!r} and {target_type!r}"
    )


def test_width_conversion_targets_do_not_contextually_type_literals() -> None:
    valid_program = parse(
        tokenize(
            """u8 low_byte() {
    return truncate<u8>(0x1234);
}

i64 main() {
    return 42;
}
"""
        )
    )
    analyze(valid_program)

    invalid_program = parse(
        tokenize(
            """u64 invalid() {
    return widen<u64>(42);
}

i64 main() {
    return 42;
}
"""
        )
    )
    with pytest.raises(SemanticError) as error:
        analyze(invalid_program)

    assert str(error.value) == (
        "2:12: widen requires a wider integer target whose range contains "
        "the source type, found 'i64' and 'u64'"
    )


def test_sixteen_and_thirty_two_bit_integers_support_operations_and_conversions() -> (
    None
):
    program = parse(
        tokenize(
            """u16 add_u16(u16 left, u16 right) {
    return left + right;
}

i16 complement_i16(i16 value) {
    return ~value;
}

u32 shift_u32(u32 value, u64 count) {
    return value << count;
}

i32 compare_i32(i32 left, i32 right) {
    if (left < right) {
        return left;
    }
    return right;
}

u32 widen_u16(u16 value) {
    return widen<u32>(value);
}

i64 widen_u32(u32 value) {
    return widen<i64>(value);
}

u16 truncate_u32(u32 value) {
    return truncate<u16>(value);
}

i32 reinterpret_u32(u32 value) {
    return bitcast<i32>(value);
}

i64 main() {
    u16 maximum_u16 = 65535;
    i16 maximum_i16 = 32767;
    u32 maximum_u32 = 4294967295;
    i32 maximum_i32 = 2147483647;
    return 42;
}
"""
        )
    )

    analyze(program)


@pytest.mark.parametrize(
    ("type_name", "literal"),
    [
        ("i16", "32768"),
        ("u16", "65536"),
        ("i32", "2147483648"),
        ("u32", "4294967296"),
    ],
)
def test_rejects_out_of_range_sixteen_and_thirty_two_bit_literals(
    type_name: str,
    literal: str,
) -> None:
    program = parse(
        tokenize(
            f"""i64 main() {{
    {type_name} value = {literal};
    return 42;
}}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        f"2:{len(type_name) + 14}: integer literal {literal} "
        f"does not fit in type {type_name!r}"
    )


def test_eight_bit_integers_support_contextual_literals_and_operations() -> None:
    program = parse(
        tokenize(
            """u8 add_unsigned(u8 left, u8 right) {
    return left + right;
}

i8 add_signed(i8 left, i8 right) {
    return left + right;
}

i64 main() {
    u8 unsigned_maximum = 255;
    i8 signed_maximum = 127;
    bool unsigned_order = unsigned_maximum < 1;
    bool signed_order = signed_maximum < 1;
    return 42;
}
"""
        )
    )

    analyze(program)


@pytest.mark.parametrize(
    ("type_name", "literal"),
    [
        ("i8", "128"),
        ("u8", "256"),
    ],
)
def test_rejects_out_of_range_eight_bit_literals(
    type_name: str,
    literal: str,
) -> None:
    program = parse(
        tokenize(
            f"""i64 main() {{
    {type_name} value = {literal};
    return 42;
}}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        f"2:16: integer literal {literal} does not fit in type {type_name!r}"
    )


def test_division_and_remainder_require_matching_integer_operands() -> None:
    valid_program = parse(
        tokenize(
            """i32 quotient(i32 dividend, i32 divisor) {
    return dividend / divisor;
}

u16 remainder(u16 dividend, u16 divisor) {
    return dividend % divisor;
}

i64 main() {
    return 42;
}
"""
        )
    )
    analyze(valid_program)

    invalid_program = parse(
        tokenize(
            """i64 main() {
    bool invalid = true / false;
    return 42;
}
"""
        )
    )
    with pytest.raises(SemanticError) as error:
        analyze(invalid_program)

    assert str(error.value) == (
        "2:25: operator '/' requires operands of the same integer type, "
        "found 'bool' and 'bool'"
    )


def test_unary_negation_wraps_integers_and_allows_signed_minimum_literals() -> None:
    valid_program = parse(
        tokenize(
            """i8 minimum_i8() {
    return -128;
}

i16 minimum_i16() {
    return -32768;
}

i32 minimum_i32() {
    return -2147483648;
}

i64 minimum_i64() {
    return -9223372036854775808;
}

u8 unsigned_wrap() {
    return -1;
}

bool contextual_negative(i8 value) {
    return -1 < value;
}

i64 main() {
    return 42;
}
"""
        )
    )
    analyze(valid_program)

    invalid_program = parse(
        tokenize(
            """i64 main() {
    i64 invalid = -true;
    return 42;
}
"""
        )
    )
    with pytest.raises(SemanticError) as error:
        analyze(invalid_program)

    assert str(error.value) == (
        "2:19: operator '-' requires an integer operand, found 'bool'"
    )


def test_logical_operators_accept_only_boolean_operands() -> None:
    valid_program = parse(
        tokenize(
            """bool combine(bool left, bool right) {
    return !left || left && right;
}

i64 main() {
    return 42;
}
"""
        )
    )
    analyze(valid_program)

    invalid_program = parse(
        tokenize(
            """i64 main() {
    bool invalid = true && 1;
    return 42;
}
"""
        )
    )
    with pytest.raises(SemanticError) as error:
        analyze(invalid_program)

    assert str(error.value) == (
        "2:25: operator '&&' requires 'bool' operands, found 'bool' and 'i64'"
    )


def test_complete_relational_family_accepts_matching_integer_operands() -> None:
    program = parse(
        tokenize(
            """bool greater(i32 left, i32 right) {
    return left > right;
}

bool less_equal(u16 left, u16 right) {
    return left <= right;
}

bool greater_equal(i64 left, i64 right) {
    return left >= right;
}

i64 main() {
    return 42;
}
"""
        )
    )

    analyze(program)


def test_less_than_requires_integer_operands() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool answer = true < false;
    return 0;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:24: operator '<' requires operands of the same integer type, "
        "found 'bool' and 'bool'"
    )


def test_equality_requires_operands_of_the_same_type() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool answer = 1 == true;
    return 0;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:21: operator '==' requires operands of the same type, found 'i64' and 'bool'"
    )


def test_inequality_requires_operands_of_the_same_type() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool answer = false != 0;
    return 0;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:25: operator '!=' requires operands of the same type, found 'bool' and 'i64'"
    )


def test_rejects_assignment_with_the_wrong_type() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 answer = 0;
    answer = true;
    return answer;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "3:5: cannot assign 'bool' to variable 'answer' of type 'i64'"
    )


def test_return_expression_must_match_the_function_type() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    return true;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:5: cannot return 'bool' from a function returning 'i64'"
    )


def test_unreachable_code_is_still_analyzed() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    return 42;
    return missing;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "3:12: unknown variable 'missing'"


def test_contextually_types_an_integer_literal_as_u64_in_a_declaration() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    u64 value = 42;
    return 42;
}
"""
        )
    )

    analyze(program)


def test_contextually_types_u64_literals_in_returns_and_arguments() -> None:
    program = parse(
        tokenize(
            """u64 identity(u64 value) {
    return value;
}

u64 maximum() {
    return 18446744073709551615;
}

i64 main() {
    u64 value = identity(42);
    bool correct = value == maximum();
    if (correct) {
        return 42;
    }
    return 0;
}
"""
        )
    )

    analyze(program)


def test_contextually_types_a_u64_literal_in_an_assignment() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    u64 value = 0;
    value = 18446744073709551615;
    return 42;
}
"""
        )
    )

    analyze(program)


def test_contextually_types_literals_in_u64_arithmetic() -> None:
    program = parse(
        tokenize(
            """u64 add_twenty_two(u64 value) {
    return value + 22;
}

i64 main() {
    u64 answer = add_twenty_two(20);
    if (answer == 42) {
        return 42;
    }
    return 0;
}
"""
        )
    )

    analyze(program)


def test_rejects_a_literal_that_does_not_fit_its_contextual_type() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 value = 9223372036854775808;
    return 42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:17: integer literal 9223372036854775808 does not fit in type 'i64'"
    )


def test_preserves_a_nondecimal_literal_spelling_in_a_range_error() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 value = 0x8000_0000_0000_0000;
    return 42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:17: integer literal 0x8000_0000_0000_0000 does not fit in type 'i64'"
    )


def test_uses_the_concrete_operand_to_type_a_leading_literal() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    u64 value = 42;
    bool correct = 42 == value;
    if (correct) {
        return 42;
    }
    return 0;
}
"""
        )
    )

    analyze(program)


def test_accepts_ordered_comparisons_between_u64_values() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    u64 maximum = 18446744073709551615;
    bool wraps_before_zero = maximum < 1;
    return 42;
}
"""
        )
    )

    analyze(program)


def test_rejects_implicit_mixing_of_i64_and_u64_values() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    u64 unsigned = 1;
    i64 signed = 1;
    unsigned = unsigned + signed;
    return 0;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "4:25: operator '+' requires operands of the same integer type, "
        "found 'u64' and 'i64'"
    )


def test_if_condition_must_be_boolean() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    if (1) {
        result = 42;
    }
    return result;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == ("3:5: if condition must have type 'bool', found 'i64'")


def test_if_then_branch_is_analyzed() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    if (true) {
        missing = 42;
    }
    return result;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "4:9: unknown variable 'missing'"


def test_if_else_branch_is_analyzed() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    if (true) {
        result = 42;
    } else {
        result = false;
    }
    return result;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "6:9: cannot assign 'bool' to variable 'result' of type 'i64'"
    )


def test_while_condition_must_be_boolean() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    while (1) {
        result = result + 1;
    }
    return result;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "3:5: while condition must have type 'bool', found 'i64'"
    )


def test_while_body_is_analyzed() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    while (false) {
        result = true;
    }
    return result;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "4:9: cannot assign 'bool' to variable 'result' of type 'i64'"
    )


def test_nested_control_flow_is_analyzed() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    while (true) {
        if (true) {
            result = false;
        }
    }
    return result;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "5:13: cannot assign 'bool' to variable 'result' of type 'i64'"
    )


def test_call_to_a_function_declared_later_is_analyzed() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    return answer();
}

i64 answer() {
    return 42;
}
"""
        )
    )

    analyze(program)


def test_external_mylang_function_uses_normal_signature_checks() -> None:
    program = parse(
        tokenize(
            """extern "mylang" i64 external_add(i64 left, i64 right);

i64 main() {
    return external_add(20, 22);
}
"""
        )
    )

    analyze(program)


def test_exported_mylang_function_is_an_ordinary_typed_definition() -> None:
    program = parse(
        tokenize(
            """export "mylang" i64 exported_add(i64 left, i64 right) {
    return left + right;
}

i64 main() {
    return exported_add(20, 22);
}
"""
        )
    )

    analyze(program)


@pytest.mark.parametrize(
    ("prefix", "message"),
    [
        (
            'export "win64" i64 exported() { return 42; }',
            "unsupported export ABI 'win64'; only 'mylang' is currently supported",
        ),
        (
            'export "unknown" i64 exported() { return 42; }',
            "unsupported export ABI 'unknown'; only 'mylang' is currently supported",
        ),
        (
            'export "mylang" i64 main() { return 42; }',
            "main is exported implicitly and cannot have an explicit export",
        ),
    ],
)
def test_rejects_invalid_exported_function_abis(prefix: str, message: str) -> None:
    source = prefix if " main(" in prefix else f"{prefix}\ni64 main() {{ return 42; }}"
    program = parse(tokenize(source))

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert message in str(error.value)


def test_external_win64_function_accepts_scalar_signatures() -> None:
    program = parse(
        tokenize(
            """struct Value {
    i64 field;
}

extern "win64" bool scalar_values(
    i8 a, u16 b, i32 c, u64 d, bool flag, *Value pointer
);

i64 main() {
    Value value = Value { field: 42 };
    if (scalar_values(-1, 2, -3, 4, true, &value)) {
        return 42;
    }
    return 1;
}
"""
        )
    )

    analyze(program)


@pytest.mark.parametrize(
    ("declaration", "message"),
    [
        (
            'extern "win64" Pair make_pair();',
            "external ABI 'win64' does not yet support aggregate return type 'Pair'",
        ),
        (
            'extern "win64" i64 consume(Pair value);',
            "external ABI 'win64' does not yet support aggregate parameter 1 "
            "type 'Pair'",
        ),
        (
            'extern "win64" i64 consume([2]i64 value);',
            "external ABI 'win64' does not yet support aggregate parameter 1 "
            "type '[2]i64'",
        ),
    ],
)
def test_external_win64_function_rejects_aggregate_signatures(
    declaration: str, message: str
) -> None:
    program = parse(
        tokenize(
            f"""struct Pair {{
    i64 left;
    i64 right;
}}

{declaration}

i64 main() {{
    return 42;
}}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert message in str(error.value)


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (
            "external_add(20)",
            "function 'external_add' expects 2 arguments, found 1",
        ),
        (
            "external_add(true, 22)",
            "argument 1 to function 'external_add' must have type 'i64', found 'bool'",
        ),
    ],
)
def test_external_calls_reject_invalid_arguments(call: str, message: str) -> None:
    program = parse(
        tokenize(
            f"""extern "mylang" i64 external_add(i64 left, i64 right);

i64 main() {{
    return {call};
}}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert message in str(error.value)


def test_external_declaration_and_definition_cannot_share_a_name() -> None:
    program = parse(
        tokenize(
            """extern "mylang" i64 answer();

i64 answer() {
    return 42;
}

i64 main() {
    return answer();
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "3:5: duplicate function 'answer'"


def test_reports_an_unsupported_external_abi() -> None:
    program = parse(
        tokenize(
            """extern "unknown" i64 answer();

i64 main() {
    return answer();
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "1:22: unsupported external ABI 'unknown'; expected 'mylang' or 'win64'"
    )


def test_external_declaration_cannot_replace_the_main_definition() -> None:
    program = parse(tokenize('extern "mylang" i64 main();'))

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "program must define a 'main' function"


def test_reports_duplicate_parameters_in_an_external_declaration() -> None:
    program = parse(
        tokenize(
            """extern "mylang" i64 add(i64 value, i64 value);

i64 main() {
    return 42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "1:40: duplicate parameter 'value'"


def test_reports_a_call_to_an_unknown_function() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    return missing();
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "2:12: unknown function 'missing'"


def test_reports_a_duplicate_function() -> None:
    program = parse(
        tokenize(
            """i64 answer() {
    return 20;
}

i64 answer() {
    return 22;
}

i64 main() {
    return answer();
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "5:5: duplicate function 'answer'"


def test_requires_a_main_function() -> None:
    program = parse(
        tokenize(
            """i64 answer() {
    return 42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "program must define a 'main' function"


def test_parameters_are_mutable_function_local_variables() -> None:
    program = parse(
        tokenize(
            """i64 add(i64 left, i64 right) {
    left = left + right;
    return left;
}

i64 main() {
    return add(20, 22);
}
"""
        )
    )

    analyze(program)


def test_reports_a_duplicate_parameter() -> None:
    program = parse(
        tokenize(
            """i64 add(i64 x, i64 x) {
    return x;
}

i64 main() {
    return add(20, 22);
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "1:20: duplicate parameter 'x'"


def test_reports_the_wrong_number_of_arguments() -> None:
    program = parse(
        tokenize(
            """i64 add(i64 left, i64 right) {
    return left + right;
}

i64 main() {
    return add(42);
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == ("6:12: function 'add' expects 2 arguments, found 1")


def test_reports_an_argument_with_the_wrong_type() -> None:
    program = parse(
        tokenize(
            """i64 identity(i64 value) {
    return value;
}

i64 main() {
    return identity(true);
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "6:12: argument 1 to function 'identity' must have type 'i64', found 'bool'"
    )


def test_accepts_more_than_six_parameters() -> None:
    program = parse(
        tokenize(
            """i64 f(i64 a, i64 b, i64 c, i64 d, i64 e, i64 f, i64 g) {
    return a;
}

i64 main() {
    return 0;
}
"""
        )
    )

    analyze(program)


def test_main_cannot_have_parameters() -> None:
    program = parse(
        tokenize(
            """i64 main(i64 value) {
    return value;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "1:5: main function cannot have parameters"


def test_main_must_return_i64() -> None:
    program = parse(
        tokenize(
            """bool main() {
    return true;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "1:6: main function must return 'i64'"


def test_bool_function_accepts_and_returns_bool() -> None:
    program = parse(
        tokenize(
            """bool identity(bool value) {
    return value;
}

i64 main() {
    if (identity(true)) {
        return 42;
    }
    return 0;
}
"""
        )
    )

    analyze(program)


def test_nested_declaration_is_visible_inside_its_block() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    if (true) {
        i64 branch_value = 42;
        result = branch_value;
    }
    return result;
}
"""
        )
    )

    analyze(program)


def test_nested_declaration_is_not_visible_after_its_block() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    if (true) {
        i64 branch_value = 42;
    }
    return branch_value;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "5:12: unknown variable 'branch_value'"


def test_standalone_block_declaration_is_not_visible_after_the_block() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    {
        i64 hidden = 42;
    }
    return hidden;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "5:12: unknown variable 'hidden'"


def test_return_inside_a_nested_block_is_analyzed() -> None:
    program = parse(
        tokenize(
            """i64 choose(i64 value) {
    if (value == 0) {
        return 20;
    }
    return 22;
}

i64 main() {
    return choose(0);
}
"""
        )
    )

    analyze(program)


def test_reports_a_function_that_may_exit_without_returning() -> None:
    program = parse(
        tokenize(
            """i64 missing() {
    i64 value = 42;
}

i64 main() {
    return 42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "1:5: function 'missing' may exit without returning 'i64'"
    )


def test_accepts_a_function_that_never_reaches_its_end() -> None:
    program = parse(
        tokenize(
            """i64 forever() {
    while (true) {
    }
}

i64 main() {
    return 42;
}
"""
        )
    )

    analyze(program)


def test_ignores_an_unreachable_break_when_checking_an_infinite_loop() -> None:
    program = parse(
        tokenize(
            """i64 forever() {
    while (true) {
        if (false) {
            break;
        }
    }
}

i64 main() {
    return 42;
}
"""
        )
    )

    analyze(program)


def test_function_call_can_be_used_as_a_statement() -> None:
    program = parse(
        tokenize(
            """i64 helper() {
    return 0;
}

i64 main() {
    helper();
    return 42;
}
"""
        )
    )

    analyze(program)


def test_break_is_rejected_outside_a_loop() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    break;
    return 42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "2:5: 'break' is only valid inside a loop"


def test_continue_is_rejected_outside_a_loop() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    continue;
    return 42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == "2:5: 'continue' is only valid inside a loop"


def test_address_of_and_dereference_resolve_pointer_types() -> None:
    program = parse(
        tokenize(
            """*i64 identity(*i64 pointer) {
    return pointer;
}

i64 main() {
    i64 value = 42;
    *i64 pointer = &value;
    return *identity(pointer);
}
"""
        )
    )

    analyze(program)


def test_assignment_through_pointer_requires_the_pointee_type() -> None:
    valid_program = parse(
        tokenize(
            """i64 main() {
    i64 value = 0;
    *i64 pointer = &value;
    *pointer = 42;
    return value;
}
"""
        )
    )
    analyze(valid_program)

    invalid_program = parse(
        tokenize(
            """i64 main() {
    i64 value = 0;
    *i64 pointer = &value;
    *pointer = true;
    return value;
}
"""
        )
    )
    with pytest.raises(SemanticError) as error:
        analyze(invalid_program)

    assert str(error.value) == ("4:5: cannot assign 'bool' to storage of type 'i64'")


def test_dereference_rejects_a_non_pointer_operand_cleanly() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    return *42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "2:12: operator '*' requires a pointer operand, found 'i64'"
    )


def test_address_of_rejects_a_temporary_value() -> None:
    program = parse(
        tokenize(
            """i64 answer() {
    return 42;
}

i64 main() {
    *i64 pointer = &answer();
    return 42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "6:20: operator '&' requires an assignable storage location"
    )


def test_pointer_equality_requires_identical_pointer_types() -> None:
    valid_program = parse(
        tokenize(
            """bool same(*i64 left, *i64 right) {
    return left == right;
}

i64 main() {
    i64 value = 42;
    return value;
}
"""
        )
    )
    analyze(valid_program)

    invalid_program = parse(
        tokenize(
            """bool mismatched(*i64 left, *u64 right) {
    return left == right;
}

i64 main() {
    return 42;
}
"""
        )
    )
    with pytest.raises(SemanticError) as error:
        analyze(invalid_program)

    assert str(error.value) == (
        "2:17: operator '==' requires operands of the same type, "
        "found '*i64' and '*u64'"
    )


def test_pointer_offsets_indices_and_address_conversions_resolve_types() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    [3]i64 values = [20, 0, 22];
    *i64 base = &values[0];
    u64 index = 1;
    *(base + index) = 21;
    i64 backward = -1;
    *i64 first = base + index + backward;
    u64 address = to_address(first);
    *i64 restored = from_address<*i64>(address);
    *u8 bytes = ptrcast<*u8>(restored);
    *i64 typed = ptrcast<*i64>(bytes);
    *i64 zero_address = from_address<*i64>(0);
    from_address<*i64>(address)[0] = 20;
    return *typed + base[2];
}
"""
        )
    )

    analysis = analyze(program)
    statements = program.functions[0].body.statements

    assert analysis.type_of(statements[5].initializer) == PointerType(I64)
    assert analysis.type_of(statements[6].initializer) == U64
    assert analysis.type_of(statements[7].initializer) == PointerType(I64)
    assert analysis.type_of(statements[8].initializer) == PointerType(U8)
    assert analysis.type_of(statements[9].initializer) == PointerType(I64)
    assert analysis.type_of(statements[10].initializer) == PointerType(I64)


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (
            "*i64 result = pointer + true; return 42;",
            "pointer operator '+' requires an 'i64' or 'u64' offset, found 'bool'",
        ),
        (
            "*i64 result = pointer - pointer; return 42;",
            "pointer operator '-' requires an 'i64' or 'u64' offset, found '*i64'",
        ),
        (
            "*i64 result = 1 + pointer; return 42;",
            "operator '+' requires operands of the same integer type, "
            "found 'i64' and '*i64'",
        ),
        (
            "i64 index = 0; return pointer[index];",
            "pointer index must have type 'u64', found 'i64'",
        ),
        (
            "u64 address = to_address(42); return 42;",
            "to_address requires a pointer operand, found 'i64'",
        ),
        (
            "i64 address = 0; *i64 result = from_address<*i64>(address); return 42;",
            "from_address requires a 'u64' source and pointer target, "
            "found 'i64' and '*i64'",
        ),
        (
            "u64 address = 0; i64 result = from_address<i64>(address); return 42;",
            "from_address requires a 'u64' source and pointer target, "
            "found 'u64' and 'i64'",
        ),
        (
            "u64 address = 0; *i64 result = ptrcast<*i64>(address); return 42;",
            "ptrcast requires pointer source and target types, found 'u64' and '*i64'",
        ),
        (
            "i64 result = ptrcast<i64>(pointer); return result;",
            "ptrcast requires pointer source and target types, found '*i64' and 'i64'",
        ),
    ],
)
def test_rejects_invalid_pointer_address_operations(body: str, message: str) -> None:
    program = parse(
        tokenize(f"i64 main() {{ i64 value = 0; *i64 pointer = &value; {body} }}")
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert message in str(error.value)


def test_assignment_rejects_a_non_place_target() -> None:
    program = parse(
        tokenize(
            """i64 answer() {
    return 0;
}

i64 main() {
    answer() = 42;
    return 42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert str(error.value) == (
        "6:5: assignment target must be an assignable storage location"
    )


def test_analyzes_array_layout_initialization_and_index_places() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    [4]i64 values = [10, 20, 30, 40];
    u32 small_index = 2;
    u64 index = widen<u64>(small_index);
    values[index] = 42;
    return values[index];
}
"""
        )
    )

    analysis = analyze(program)
    array_type = ArrayType(length=4, element_type=I64)
    statements = program.functions[0].body.statements
    declaration = statements[0]
    index_declaration = statements[2]
    assignment = statements[3]
    return_statement = statements[4]

    assert analysis.resolve(declaration.type_syntax) == array_type
    assert analysis.size_of(array_type) == 32
    assert analysis.alignment_of(array_type) == 8
    assert analysis.type_of(declaration.initializer) == array_type
    assert analysis.type_of(index_declaration.initializer) == U64
    assert analysis.type_of(assignment.target) == I64
    assert analysis.type_of(return_statement.expression) == I64


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (
            "[2]i64 values = [1]; return 42;",
            "array type '[2]i64' requires 2 elements, found 1",
        ),
        (
            "[2]Missing values = []; return 42;",
            "unknown type 'Missing'",
        ),
        (
            "[2]i64 values = [1; 3]; return 42;",
            "array repetition count 3 does not match expected length 2",
        ),
        (
            "[2]i64 values = [1, true]; return 42;",
            "array element requires 'i64', found 'bool'",
        ),
        (
            "i64 value = 42; return value[0];",
            "indexing requires an array or pointer, found 'i64'",
        ),
        (
            "[2]i64 values = [1, 2]; i64 index = 0; return values[index];",
            "array index must have type 'u64', found 'i64'",
        ),
        (
            "[2]i64 values = [1, 2]; u32 index = 0; return values[index];",
            "array index must have type 'u64', found 'u32'",
        ),
        (
            "[2]i64 values = [1, 2]; usize index = 0; return values[index];",
            "unknown type 'usize'",
        ),
        (
            "[2]i64 values = [1, 2]; return values[2];",
            "array index 2 is outside array type '[2]i64'",
        ),
        (
            """[2]i64 left = [1, 2];
    [2]i64 right = [1, 2];
    bool equal = left == right;
    return 42;""",
            "operator '==' is not defined for array type '[2]i64'",
        ),
    ],
)
def test_rejects_invalid_array_operations(body: str, message: str) -> None:
    program = parse(tokenize(f"i64 main() {{ {body} }}"))

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert message in str(error.value)


def test_allows_zero_length_arrays() -> None:
    program = parse(
        tokenize(
            """struct Marker {
    [0]i64 empty;
    u8 value;
}

i64 main() {
    [0]i64 empty = [];
    Marker marker = Marker { empty: empty, value: 42 };
    return widen<i64>(marker.value);
}
"""
        )
    )

    analysis = analyze(program)
    empty_type = ArrayType(length=0, element_type=I64)
    marker_layout = analysis.layout_of(StructType("Marker"))

    assert analysis.size_of(empty_type) == 0
    assert analysis.alignment_of(empty_type) == 8
    assert marker_layout.size == 8
    assert marker_layout.alignment == 8


def test_layout_queries_resolve_every_current_type_and_return_u64() -> None:
    program = parse(
        tokenize(
            """struct Header {
    u8 tag;
    i64 payload;
}

i64 main() {
    u64 integer_size = sizeof<i32>();
    u64 boolean_alignment = alignof<bool>();
    u64 pointer_size = sizeof<*Header>();
    u64 array_size = sizeof<[3]u16>();
    u64 struct_alignment = alignof<Header>();
    u64 empty_size = sizeof<[0]i64>();
    u64 empty_alignment = alignof<[0]i64>();
    return 42;
}
"""
        )
    )

    analysis = analyze(program)
    declarations = program.functions[0].body.statements[:-1]

    assert all(
        analysis.type_of(declaration.initializer) == U64 for declaration in declarations
    )


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (
            "i64 main() { return bitcast<i64>(sizeof<Missing>()); }",
            "unknown type 'Missing'",
        ),
        (
            "i64 main() { i64 size = sizeof<i64>(); return size; }",
            "cannot initialize variable 'size' of type 'i64' with 'u64'",
        ),
        (
            "i64 main() { return bitcast<i64>(sizeof<[18446744073709551615]u64>()); }",
            "size of '[18446744073709551615]u64' exceeds maximum 'u64' value "
            "18446744073709551615",
        ),
    ],
)
def test_rejects_invalid_layout_queries(source: str, message: str) -> None:
    program = parse(tokenize(source))

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert message in str(error.value)


def test_volatile_accesses_accept_integer_and_pointer_values() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i8 value = -1;
    *i8 pointer = &value;
    i8 loaded = volatile_load(pointer);
    volatile_store(pointer, loaded);
    *i8 stored_pointer = pointer;
    **i8 pointer_pointer = &stored_pointer;
    *i8 loaded_pointer = volatile_load(pointer_pointer);
    volatile_store(pointer_pointer, pointer);
    volatile_load(pointer);
    return widen<i64>(loaded);
}
"""
        )
    )

    analysis = analyze(program)
    statements = program.functions[0].body.statements

    assert analysis.type_of(statements[2].initializer) == I8
    assert analysis.type_of(statements[6].initializer) == PointerType(I8)
    assert analysis.type_of(statements[8].expression) == I8


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (
            "i64 value = 0; return volatile_load(value);",
            "volatile_load requires a pointer, found 'i64'",
        ),
        (
            "bool value = false; *bool pointer = &value; "
            "volatile_load(pointer); return 42;",
            "volatile_load requires a pointer to an integer or pointer, found '*bool'",
        ),
        (
            "[1]i64 value = [0]; *[1]i64 pointer = &value; "
            "volatile_load(pointer); return 42;",
            "volatile_load requires a pointer to an integer or pointer, "
            "found '*[1]i64'",
        ),
        (
            "volatile_store(0, 1); return 42;",
            "volatile_store requires a pointer as its first argument, found 'i64'",
        ),
        (
            "u32 value = 0; *u32 pointer = &value; i32 other = 0; "
            "volatile_store(pointer, other); return 42;",
            "volatile_store value must have type 'u32', found 'i32'",
        ),
        (
            "bool value = false; *bool pointer = &value; "
            "volatile_store(pointer, true); return 42;",
            "volatile_store requires a pointer to an integer or pointer, found '*bool'",
        ),
    ],
)
def test_rejects_invalid_volatile_accesses(body: str, message: str) -> None:
    program = parse(tokenize(f"i64 main() {{ {body} }}"))

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert message in str(error.value)


def test_rejects_volatile_aggregate_store() -> None:
    program = parse(
        tokenize(
            """struct Pair { i64 value; }
i64 main() {
    Pair value = Pair { value: 0 };
    *Pair pointer = &value;
    volatile_store(pointer, value);
    return 42;
}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert (
        "volatile_store requires a pointer to an integer or pointer, found '*Pair'"
        in str(error.value)
    )


def test_atomic_operations_accept_integer_and_pointer_values() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    u64 value = 0;
    *u64 pointer = &value;
    u64 loaded = atomic_load(pointer, acquire);
    atomic_store(pointer, 1, release);
    u64 exchanged = atomic_exchange(pointer, 2, acq_rel);
    u64 compared = atomic_compare_exchange(pointer, 2, 3, seq_cst, acquire);
    u64 added = atomic_fetch_add(pointer, 4, relaxed);
    u64 subtracted = atomic_fetch_sub(pointer, 1, release);
    u64 masked = atomic_fetch_and(pointer, 255, acquire);
    atomic_fetch_or(pointer, 1, acq_rel);
    atomic_fetch_xor(pointer, 1, seq_cst);
    *u64 stored_pointer = pointer;
    **u64 pointer_slot = &stored_pointer;
    *u64 old_pointer = atomic_exchange(pointer_slot, pointer, seq_cst);
    *u64 observed_pointer = atomic_compare_exchange(
        pointer_slot, pointer, old_pointer, acquire, acquire
    );
    compiler_fence(acquire);
    thread_fence(seq_cst);
    return 42;
}
"""
        )
    )

    analysis = analyze(program)
    statements = program.functions[0].body.statements

    assert analysis.type_of(statements[2].initializer) == U64
    assert analysis.type_of(statements[4].initializer) == U64
    assert analysis.type_of(statements[5].initializer) == U64
    assert analysis.type_of(statements[6].initializer) == U64
    assert analysis.type_of(statements[10].expression) == U64
    assert analysis.type_of(statements[13].initializer) == PointerType(U64)
    assert analysis.type_of(statements[14].initializer) == PointerType(U64)


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (
            "u64 value = 0; return atomic_load(value, relaxed);",
            "atomic_load requires a pointer as its first argument, found 'u64'",
        ),
        (
            "bool value = false; *bool pointer = &value; "
            "atomic_load(pointer, relaxed); return 42;",
            "atomic_load requires a pointer to an integer or pointer, found '*bool'",
        ),
        (
            "u64 value = 0; *u64 pointer = &value; "
            "atomic_store(pointer, true, relaxed); return 42;",
            "atomic_store value must have type 'u64', found 'bool'",
        ),
        (
            "u64 value = 0; *u64 pointer = &value; "
            "return bitcast<i64>(atomic_load(pointer, release));",
            "atomic_load does not support memory order 'release'",
        ),
        (
            "u64 value = 0; *u64 pointer = &value; "
            "atomic_store(pointer, 1, acquire); return 42;",
            "atomic_store does not support memory order 'acquire'",
        ),
        (
            "u64 value = 0; *u64 pointer = &value; "
            "return bitcast<i64>(atomic_compare_exchange("
            "pointer, 0, 1, release, acquire));",
            "failure memory order 'acquire' is not valid with success memory order "
            "'release'",
        ),
        (
            "u64 value = 0; *u64 pointer = &value; *u64 stored = pointer; "
            "**u64 pointer_slot = &stored; "
            "atomic_fetch_add(pointer_slot, 1, relaxed); return 42;",
            "atomic_fetch_add requires a pointer to an integer, found '**u64'",
        ),
        (
            "compiler_fence(relaxed); return 42;",
            "fences do not support memory order 'relaxed'",
        ),
    ],
)
def test_rejects_invalid_atomic_types_and_orders(body: str, message: str) -> None:
    program = parse(tokenize(f"i64 main() {{ {body} }}"))

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert message in str(error.value)


def test_scalar_globals_are_visible_regardless_of_source_order_and_can_be_shadowed() -> (
    None
):
    program = parse(
        tokenize(
            """i64 read_global() { return value; }
i64 value = 42;
i64 main() {
    i64 value = 7;
    value = value + 1;
    return read_global();
}
"""
        )
    )

    analysis = analyze(program)
    global_read = program.functions[0].body.statements[0].expression
    local_assignment = program.functions[1].body.statements[1]

    assert analysis.type_of(global_read) == I64
    assert analysis.is_global_reference(global_read)
    assert not analysis.is_global_reference(local_assignment.target)
    assert not analysis.is_global_reference(local_assignment.expression.left)
    assert analysis.global_value("value") == 42


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (
            "u64 value = 0; u64 value = 1; i64 main() { return 42; }",
            "duplicate global variable 'value'",
        ),
        (
            "u64 value = 0; i64 value() { return 1; } i64 main() { return 42; }",
            "top-level name 'value' is already used by a global variable",
        ),
        (
            "*u64 pointer = 0; i64 main() { return 42; }",
            "scalar globals currently require an integer or 'bool' type",
        ),
        (
            "[1]u64 values = [0]; i64 main() { return 42; }",
            "scalar globals currently require an integer or 'bool' type",
        ),
        (
            "u64 value = 20 + 22; i64 main() { return 42; }",
            "global initializer must currently be an integer or Boolean literal",
        ),
        (
            "bool enabled = 1; i64 main() { return 42; }",
            "cannot initialize global 'enabled' of type 'bool' with 'i64'",
        ),
    ],
)
def test_rejects_invalid_scalar_globals(source: str, message: str) -> None:
    with pytest.raises(SemanticError) as error:
        analyze(parse(tokenize(source)))

    assert message in str(error.value)
