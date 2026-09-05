import pytest

from compiler import ast
from compiler.ast import (
    AssignmentStatement,
    BinaryExpression,
    BinaryOperator,
    Block,
    BlockStatement,
    BooleanLiteral,
    BreakStatement,
    CallExpression,
    ContinueStatement,
    ConversionExpression,
    ConversionOperator,
    ExpressionStatement,
    ExternalFunctionDeclaration,
    FieldAccessExpression,
    FieldInitializer,
    Function,
    IfStatement,
    IntegerLiteral,
    NameExpression,
    NamedTypeSyntax,
    Parameter,
    PointerTypeSyntax,
    Program,
    ReturnStatement,
    SourceLocation,
    StructDefinition,
    StructFieldDeclaration,
    StructLiteralExpression,
    UnaryExpression,
    UnaryOperator,
    VariableDeclaration,
    WhileStatement,
)
from compiler.lexer import tokenize
from compiler.parser import ParserError, parse


def _type_syntax(spelling: str) -> NamedTypeSyntax | PointerTypeSyntax:
    result: NamedTypeSyntax | PointerTypeSyntax = NamedTypeSyntax(
        name=spelling.lstrip("*")
    )
    for _ in range(len(spelling) - len(spelling.lstrip("*"))):
        result = PointerTypeSyntax(pointee=result)
    return result


def test_parses_struct_definition_literal_and_field_access() -> None:
    program = parse(
        tokenize(
            """struct Pair {
    i64 left;
    i64 right;
}

i64 main() {
    Pair pair = Pair { left: 20, right: 22 };
    return pair.left + pair.right;
}
"""
        )
    )

    assert program.structs == (
        StructDefinition(
            name="Pair",
            fields=(
                StructFieldDeclaration(
                    name="left",
                    type_syntax=_type_syntax("i64"),
                    location=SourceLocation(line=2, column=9),
                ),
                StructFieldDeclaration(
                    name="right",
                    type_syntax=_type_syntax("i64"),
                    location=SourceLocation(line=3, column=9),
                ),
            ),
            location=SourceLocation(line=1, column=8),
        ),
    )
    declaration = program.functions[0].body.statements[0]
    assert isinstance(declaration, VariableDeclaration)
    assert declaration.initializer == StructLiteralExpression(
        type_syntax=NamedTypeSyntax(name="Pair"),
        fields=(
            FieldInitializer(
                name="left",
                expression=IntegerLiteral(value=20),
                location=SourceLocation(line=7, column=24),
            ),
            FieldInitializer(
                name="right",
                expression=IntegerLiteral(value=22),
                location=SourceLocation(line=7, column=34),
            ),
        ),
    )
    return_statement = program.functions[0].body.statements[1]
    assert isinstance(return_statement, ReturnStatement)
    assert return_statement.expression == BinaryExpression(
        left=FieldAccessExpression(
            base=NameExpression(
                name="pair", location=SourceLocation(line=8, column=12)
            ),
            field="left",
            location=SourceLocation(line=8, column=17),
        ),
        operator=BinaryOperator.ADD,
        right=FieldAccessExpression(
            base=NameExpression(
                name="pair", location=SourceLocation(line=8, column=24)
            ),
            field="right",
            location=SourceLocation(line=8, column=29),
        ),
    )


def test_parses_complete_program() -> None:
    source = "i64 main() { return 6 * 7; }"

    assert parse(tokenize(source)) == Program(
        functions=(
            Function(
                name="main",
                return_type_syntax=_type_syntax("i64"),
                parameters=(),
                body=Block(
                    statements=(
                        ReturnStatement(
                            expression=BinaryExpression(
                                left=IntegerLiteral(value=6),
                                operator=BinaryOperator.MULTIPLY,
                                right=IntegerLiteral(value=7),
                            ),
                            location=SourceLocation(line=1, column=14),
                        ),
                    )
                ),
                location=SourceLocation(line=1, column=5),
            ),
        )
    )


def test_parses_external_mylang_function_declaration() -> None:
    program = parse(
        tokenize(
            """extern "mylang" i64 external_add(i64 left, i64 right);

i64 main() {
    return external_add(20, 22);
}
"""
        )
    )

    declaration = program.functions[0]
    assert declaration == ExternalFunctionDeclaration(
        abi="mylang",
        name="external_add",
        return_type_syntax=_type_syntax("i64"),
        parameters=(
            Parameter(
                name="left",
                type_syntax=_type_syntax("i64"),
                location=SourceLocation(line=1, column=38),
            ),
            Parameter(
                name="right",
                type_syntax=_type_syntax("i64"),
                location=SourceLocation(line=1, column=48),
            ),
        ),
        location=SourceLocation(line=1, column=21),
    )


def test_parses_exported_mylang_function_definition() -> None:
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

    function = program.functions[0]
    assert isinstance(function, Function)
    assert function.name == "exported_add"
    assert function.export_abi == "mylang"
    assert function.return_type_syntax == _type_syntax("i64")
    assert function.parameters == (
        Parameter(
            name="left",
            type_syntax=_type_syntax("i64"),
            location=SourceLocation(line=1, column=38),
        ),
        Parameter(
            name="right",
            type_syntax=_type_syntax("i64"),
            location=SourceLocation(line=1, column=48),
        ),
    )
    assert function.location == SourceLocation(line=1, column=21)


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("export", "expected string, found end of file"),
        (
            'export "mylang"',
            "expected type, found end of file",
        ),
        (
            'export "mylang" i64 answer()',
            "expected '{', found end of file",
        ),
        (
            'export "mylang" i64 answer();',
            "expected '{', found ';'",
        ),
    ],
)
def test_reports_malformed_exported_function_definitions(
    source: str, message: str
) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert message in str(error.value)


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("extern", "expected string, found end of file"),
        (
            'extern "mylang" i64 answer(',
            "expected type, found end of file",
        ),
        (
            'extern "mylang" i64 answer()',
            "expected ';', found end of file",
        ),
        (
            'extern "mylang" i64 answer() {}',
            "expected ';', found '{'",
        ),
    ],
)
def test_reports_malformed_external_declarations(source: str, message: str) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert message in str(error.value)


def test_parses_a_variable_declaration_and_name_use() -> None:
    source = """i64 main() {
    i64 x = 20;
    return x + 22;
}
"""

    assert parse(tokenize(source)) == Program(
        functions=(
            Function(
                name="main",
                return_type_syntax=_type_syntax("i64"),
                parameters=(),
                body=Block(
                    statements=(
                        VariableDeclaration(
                            name="x",
                            type_syntax=_type_syntax("i64"),
                            initializer=IntegerLiteral(value=20),
                            location=SourceLocation(line=2, column=9),
                        ),
                        ReturnStatement(
                            expression=BinaryExpression(
                                left=NameExpression(
                                    name="x",
                                    location=SourceLocation(line=3, column=12),
                                ),
                                operator=BinaryOperator.ADD,
                                right=IntegerLiteral(value=22),
                            ),
                            location=SourceLocation(line=3, column=5),
                        ),
                    )
                ),
                location=SourceLocation(line=1, column=5),
            ),
        )
    )


def test_parses_boolean_type_and_literals() -> None:
    source = """i64 main() {
    bool enabled = true;
    bool disabled = false;
    return 0;
}
"""

    statements = parse(tokenize(source)).functions[0].body.statements

    assert statements[:2] == (
        VariableDeclaration(
            name="enabled",
            type_syntax=_type_syntax("bool"),
            initializer=BooleanLiteral(value=True),
            location=SourceLocation(line=2, column=10),
        ),
        VariableDeclaration(
            name="disabled",
            type_syntax=_type_syntax("bool"),
            initializer=BooleanLiteral(value=False),
            location=SourceLocation(line=3, column=10),
        ),
    )


def test_parses_sixteen_and_thirty_two_bit_integer_types() -> None:
    source = """i16 identity(i16 value) {
    u16 a = 1;
    i32 b = 2;
    u32 c = 3;
    return value;
}

i64 main() {
    return 42;
}
"""

    function = parse(tokenize(source)).functions[0]

    assert function.return_type_syntax == _type_syntax("i16")
    assert function.parameters[0].type_syntax == _type_syntax("i16")
    declarations = function.body.statements[:3]
    assert all(isinstance(statement, VariableDeclaration) for statement in declarations)
    assert [statement.type_syntax for statement in declarations] == [
        _type_syntax("u16"),
        _type_syntax("i32"),
        _type_syntax("u32"),
    ]


def test_parses_eight_bit_function_parameter_and_variable_types() -> None:
    source = """u8 identity(u8 value) {
    i8 signed = 42;
    u8 copy = value;
    return copy;
}

i64 main() {
    return 42;
}
"""

    function = parse(tokenize(source)).functions[0]

    assert function.return_type_syntax == _type_syntax("u8")
    assert function.parameters[0].type_syntax == _type_syntax("u8")
    first_declaration = function.body.statements[0]
    second_declaration = function.body.statements[1]
    assert isinstance(first_declaration, VariableDeclaration)
    assert isinstance(second_declaration, VariableDeclaration)
    assert first_declaration.type_syntax == _type_syntax("i8")
    assert second_declaration.type_syntax == _type_syntax("u8")


def test_parses_u64_function_parameter_and_variable_types() -> None:
    source = """u64 identity(u64 value) {
    u64 copy = value;
    return copy;
}

i64 main() {
    return 42;
}
"""

    program = parse(tokenize(source))

    assert program.functions[0].return_type_syntax == _type_syntax("u64")
    assert program.functions[0].parameters[0].type_syntax == _type_syntax("u64")
    declaration = program.functions[0].body.statements[0]
    assert isinstance(declaration, VariableDeclaration)
    assert declaration.type_syntax == _type_syntax("u64")


def test_comparisons_have_lower_precedence_than_arithmetic() -> None:
    source = """i64 main() {
    bool answer = 1 + 2 < 4 == true;
    return 0;
}
"""

    declaration = parse(tokenize(source)).functions[0].body.statements[0]
    assert isinstance(declaration, VariableDeclaration)

    assert declaration.initializer == BinaryExpression(
        left=BinaryExpression(
            left=BinaryExpression(
                left=IntegerLiteral(value=1),
                operator=BinaryOperator.ADD,
                right=IntegerLiteral(value=2),
            ),
            operator=BinaryOperator.LESS,
            right=IntegerLiteral(value=4),
        ),
        operator=BinaryOperator.EQUAL,
        right=BooleanLiteral(value=True),
    )


def test_parses_complete_relational_operator_family() -> None:
    source = """i64 main() {
    bool greater = 1 > 2;
    bool less_equal = 1 <= 2;
    bool greater_equal = 1 >= 2;
    return 0;
}
"""

    statements = parse(tokenize(source)).functions[0].body.statements

    assert [statement.initializer.operator for statement in statements[:3]] == [
        BinaryOperator.GREATER,
        BinaryOperator.LESS_EQUAL,
        BinaryOperator.GREATER_EQUAL,
    ]


def test_parses_logical_operators_with_short_circuit_precedence() -> None:
    source = """i64 main() {
    bool answer = !false || 1 < 2 && 3 < 4;
    return 0;
}
"""

    declaration = parse(tokenize(source)).functions[0].body.statements[0]
    assert isinstance(declaration, VariableDeclaration)

    assert declaration.initializer == BinaryExpression(
        left=UnaryExpression(
            operator=UnaryOperator.LOGICAL_NOT,
            operand=BooleanLiteral(value=False),
        ),
        operator=BinaryOperator.LOGICAL_OR,
        right=BinaryExpression(
            left=BinaryExpression(
                left=IntegerLiteral(value=1),
                operator=BinaryOperator.LESS,
                right=IntegerLiteral(value=2),
            ),
            operator=BinaryOperator.LOGICAL_AND,
            right=BinaryExpression(
                left=IntegerLiteral(value=3),
                operator=BinaryOperator.LESS,
                right=IntegerLiteral(value=4),
            ),
        ),
    )


def test_parses_not_equal_comparison() -> None:
    source = """i64 main() {
    bool answer = true != false;
    return 0;
}
"""

    declaration = parse(tokenize(source)).functions[0].body.statements[0]
    assert isinstance(declaration, VariableDeclaration)

    assert declaration.initializer == BinaryExpression(
        left=BooleanLiteral(value=True),
        operator=BinaryOperator.NOT_EQUAL,
        right=BooleanLiteral(value=False),
    )


def test_parses_assignment_as_a_statement() -> None:
    source = """i64 main() {
    i64 x = 20;
    x = x + 22;
    return x;
}
"""

    assignment = parse(tokenize(source)).functions[0].body.statements[1]

    assert assignment == AssignmentStatement(
        target=NameExpression(
            name="x",
            location=SourceLocation(line=3, column=5),
        ),
        expression=BinaryExpression(
            left=NameExpression(
                name="x",
                location=SourceLocation(line=3, column=9),
            ),
            operator=BinaryOperator.ADD,
            right=IntegerLiteral(value=22),
        ),
        location=SourceLocation(line=3, column=5),
    )


def test_parses_if_else_with_assignment_branches() -> None:
    source = """i64 main() {
    i64 result = 0;
    if (20 < 22) {
        result = 42;
    } else {
        result = 1;
    }
    return result;
}
"""

    statement = parse(tokenize(source)).functions[0].body.statements[1]

    assert statement == IfStatement(
        condition=BinaryExpression(
            left=IntegerLiteral(value=20),
            operator=BinaryOperator.LESS,
            right=IntegerLiteral(value=22),
        ),
        then_body=Block(
            statements=(
                AssignmentStatement(
                    target=NameExpression(
                        name="result",
                        location=SourceLocation(line=4, column=9),
                    ),
                    expression=IntegerLiteral(value=42),
                    location=SourceLocation(line=4, column=9),
                ),
            )
        ),
        else_body=Block(
            statements=(
                AssignmentStatement(
                    target=NameExpression(
                        name="result",
                        location=SourceLocation(line=6, column=9),
                    ),
                    expression=IntegerLiteral(value=1),
                    location=SourceLocation(line=6, column=9),
                ),
            )
        ),
        location=SourceLocation(line=3, column=5),
    )


def test_parses_if_without_else() -> None:
    source = """i64 main() {
    i64 result = 0;
    if (true) {
        result = 42;
    }
    return result;
}
"""

    statement = parse(tokenize(source)).functions[0].body.statements[1]

    assert isinstance(statement, IfStatement)
    assert statement.else_body is None


def test_parses_while_with_assignment_body() -> None:
    source = """i64 main() {
    i64 result = 0;
    while (result < 42) {
        result = result + 1;
    }
    return result;
}
"""

    statement = parse(tokenize(source)).functions[0].body.statements[1]

    assert statement == WhileStatement(
        condition=BinaryExpression(
            left=NameExpression(
                name="result",
                location=SourceLocation(line=3, column=12),
            ),
            operator=BinaryOperator.LESS,
            right=IntegerLiteral(value=42),
        ),
        body=Block(
            statements=(
                AssignmentStatement(
                    target=NameExpression(
                        name="result",
                        location=SourceLocation(line=4, column=9),
                    ),
                    expression=BinaryExpression(
                        left=NameExpression(
                            name="result",
                            location=SourceLocation(line=4, column=18),
                        ),
                        operator=BinaryOperator.ADD,
                        right=IntegerLiteral(value=1),
                    ),
                    location=SourceLocation(line=4, column=9),
                ),
            )
        ),
        location=SourceLocation(line=3, column=5),
    )


def test_parses_nested_control_flow() -> None:
    source = """i64 main() {
    i64 result = 0;
    while (result < 42) {
        if (result == 20) {
            result = result + 2;
        }
        result = result + 1;
    }
    return result;
}
"""

    outer_statement = parse(tokenize(source)).functions[0].body.statements[1]

    assert isinstance(outer_statement, WhileStatement)
    assert isinstance(outer_statement.body.statements[0], IfStatement)
    assert isinstance(outer_statement.body.statements[1], AssignmentStatement)


def test_multiplication_has_higher_precedence_than_addition() -> None:
    source = "i64 main() { return 1 + 2 * 3; }"

    return_statement = parse(tokenize(source)).functions[0].body.statements[-1]
    assert isinstance(return_statement, ReturnStatement)
    expression = return_statement.expression

    assert expression == BinaryExpression(
        left=IntegerLiteral(value=1),
        operator=BinaryOperator.ADD,
        right=BinaryExpression(
            left=IntegerLiteral(value=2),
            operator=BinaryOperator.MULTIPLY,
            right=IntegerLiteral(value=3),
        ),
    )


def test_parses_bitwise_precedence_and_complement() -> None:
    source = "i64 main() { return 1 | 2 ^ 3 & 4 == ~5 * 6; }"

    return_statement = parse(tokenize(source)).functions[0].body.statements[-1]
    assert isinstance(return_statement, ReturnStatement)

    assert return_statement.expression == BinaryExpression(
        left=IntegerLiteral(value=1),
        operator=BinaryOperator.BITWISE_OR,
        right=BinaryExpression(
            left=IntegerLiteral(value=2),
            operator=BinaryOperator.BITWISE_XOR,
            right=BinaryExpression(
                left=IntegerLiteral(value=3),
                operator=BinaryOperator.BITWISE_AND,
                right=BinaryExpression(
                    left=IntegerLiteral(value=4),
                    operator=BinaryOperator.EQUAL,
                    right=BinaryExpression(
                        left=UnaryExpression(
                            operator=UnaryOperator.BITWISE_NOT,
                            operand=IntegerLiteral(value=5),
                        ),
                        operator=BinaryOperator.MULTIPLY,
                        right=IntegerLiteral(value=6),
                    ),
                ),
            ),
        ),
    )


def test_parses_shift_precedence_and_left_associativity() -> None:
    source = "i64 main() { return 1 < 16 >> 1 << 2 + 3; }"

    return_statement = parse(tokenize(source)).functions[0].body.statements[-1]
    assert isinstance(return_statement, ReturnStatement)

    assert return_statement.expression == BinaryExpression(
        left=IntegerLiteral(value=1),
        operator=BinaryOperator.LESS,
        right=BinaryExpression(
            left=BinaryExpression(
                left=IntegerLiteral(value=16),
                operator=BinaryOperator.SHIFT_RIGHT,
                right=IntegerLiteral(value=1),
            ),
            operator=BinaryOperator.SHIFT_LEFT,
            right=BinaryExpression(
                left=IntegerLiteral(value=2),
                operator=BinaryOperator.ADD,
                right=IntegerLiteral(value=3),
            ),
        ),
    )


def test_parses_bitcast_with_an_explicit_target_type() -> None:
    source = """u64 as_unsigned(i64 value) {
    return bitcast<u64>(value);
}

i64 main() {
    return 42;
}
"""

    return_statement = parse(tokenize(source)).functions[0].body.statements[-1]
    assert isinstance(return_statement, ReturnStatement)

    assert return_statement.expression == ConversionExpression(
        operator=ConversionOperator.BITCAST,
        target_type_syntax=_type_syntax("u64"),
        operand=NameExpression(
            name="value",
            location=SourceLocation(line=2, column=25),
        ),
    )


def test_parses_named_width_conversion_operations() -> None:
    source = """u64 make_wide(u8 value) {
    return widen<u64>(value);
}

u8 take_low(u64 value) {
    return truncate<u8>(value);
}

i64 main() {
    return 42;
}
"""

    program = parse(tokenize(source))
    widen_return = program.functions[0].body.statements[-1]
    truncate_return = program.functions[1].body.statements[-1]
    assert isinstance(widen_return, ReturnStatement)
    assert isinstance(truncate_return, ReturnStatement)

    assert widen_return.expression == ConversionExpression(
        operator=ConversionOperator.WIDEN,
        target_type_syntax=_type_syntax("u64"),
        operand=NameExpression(
            name="value",
            location=SourceLocation(line=2, column=23),
        ),
    )
    assert truncate_return.expression == ConversionExpression(
        operator=ConversionOperator.TRUNCATE,
        target_type_syntax=_type_syntax("u8"),
        operand=NameExpression(
            name="value",
            location=SourceLocation(line=6, column=25),
        ),
    )


def test_parses_division_and_remainder_with_multiplicative_precedence() -> None:
    source = """i64 main() {
    return 24 / 3 * 2 % 5;
}
"""

    return_statement = parse(tokenize(source)).functions[0].body.statements[0]
    assert isinstance(return_statement, ReturnStatement)

    assert return_statement.expression == BinaryExpression(
        left=BinaryExpression(
            left=BinaryExpression(
                left=IntegerLiteral(value=24),
                operator=BinaryOperator.DIVIDE,
                right=IntegerLiteral(value=3),
            ),
            operator=BinaryOperator.MULTIPLY,
            right=IntegerLiteral(value=2),
        ),
        operator=BinaryOperator.REMAINDER,
        right=IntegerLiteral(value=5),
    )


def test_parses_unary_negation_with_unary_and_multiplicative_precedence() -> None:
    source = """i64 negate(i64 value) {
    return -~value * -2;
}

i64 main() {
    return 42;
}
"""

    return_statement = parse(tokenize(source)).functions[0].body.statements[0]
    assert isinstance(return_statement, ReturnStatement)

    assert return_statement.expression == BinaryExpression(
        left=UnaryExpression(
            operator=UnaryOperator.NEGATE,
            operand=UnaryExpression(
                operator=UnaryOperator.BITWISE_NOT,
                operand=NameExpression(
                    name="value",
                    location=SourceLocation(line=2, column=14),
                ),
            ),
        ),
        operator=BinaryOperator.MULTIPLY,
        right=UnaryExpression(
            operator=UnaryOperator.NEGATE,
            operand=IntegerLiteral(value=2),
        ),
    )


def test_parentheses_override_operator_precedence() -> None:
    source = "i64 main() { return (1 + 2) * 3; }"

    return_statement = parse(tokenize(source)).functions[0].body.statements[-1]
    assert isinstance(return_statement, ReturnStatement)
    expression = return_statement.expression

    assert expression == BinaryExpression(
        left=BinaryExpression(
            left=IntegerLiteral(value=1),
            operator=BinaryOperator.ADD,
            right=IntegerLiteral(value=2),
        ),
        operator=BinaryOperator.MULTIPLY,
        right=IntegerLiteral(value=3),
    )


def test_subtraction_is_left_associative() -> None:
    source = "i64 main() { return 10 - 3 - 2; }"

    return_statement = parse(tokenize(source)).functions[0].body.statements[-1]
    assert isinstance(return_statement, ReturnStatement)
    expression = return_statement.expression

    assert expression == BinaryExpression(
        left=BinaryExpression(
            left=IntegerLiteral(value=10),
            operator=BinaryOperator.SUBTRACT,
            right=IntegerLiteral(value=3),
        ),
        operator=BinaryOperator.SUBTRACT,
        right=IntegerLiteral(value=2),
    )


def test_reports_the_location_of_a_missing_semicolon() -> None:
    source = """i64 main() {
    return 42
}
"""

    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert str(error.value) == "3:1: expected ';', found '}'"


def test_requires_a_variable_initializer() -> None:
    source = """i64 main() {
    i64 x;
    return x;
}
"""

    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert str(error.value) == "2:10: expected '=', found ';'"


def test_rejects_tokens_after_the_function() -> None:
    source = """i64 main() { return 42; }
trailing"""

    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert str(error.value) == "2:1: expected end of file, found 'trailing'"


def test_parses_multiple_named_functions_and_a_call() -> None:
    source = """i64 answer() {
    return 42;
}

i64 main() {
    return answer();
}
"""

    program = parse(tokenize(source))

    assert tuple(function.name for function in program.functions) == (
        "answer",
        "main",
    )
    return_statement = program.functions[1].body.statements[-1]
    assert isinstance(return_statement, ReturnStatement)
    assert return_statement.expression == CallExpression(
        name="answer",
        arguments=(),
        location=SourceLocation(line=6, column=12),
    )


def test_parses_parameters_and_call_arguments() -> None:
    source = """i64 add(i64 left, i64 right) {
    return left + right;
}

i64 main() {
    return add(20, 22);
}
"""

    program = parse(tokenize(source))

    assert program.functions[0].parameters == (
        Parameter(
            name="left",
            type_syntax=_type_syntax("i64"),
            location=SourceLocation(line=1, column=13),
        ),
        Parameter(
            name="right",
            type_syntax=_type_syntax("i64"),
            location=SourceLocation(line=1, column=23),
        ),
    )
    return_statement = program.functions[1].body.statements[-1]
    assert isinstance(return_statement, ReturnStatement)
    assert return_statement.expression == CallExpression(
        name="add",
        arguments=(IntegerLiteral(value=20), IntegerLiteral(value=22)),
        location=SourceLocation(line=6, column=12),
    )


def test_parses_declarations_inside_control_flow_blocks() -> None:
    source = """i64 main() {
    i64 result = 0;
    if (true) {
        i64 branch_value = 42;
        result = branch_value;
    }
    return result;
}
"""

    statement = parse(tokenize(source)).functions[0].body.statements[1]

    assert isinstance(statement, IfStatement)
    assert isinstance(statement.then_body.statements[0], VariableDeclaration)
    assert statement.then_body.statements[0].name == "branch_value"


def test_parses_return_inside_a_nested_block() -> None:
    source = """i64 choose(i64 value) {
    if (value == 0) {
        return 20;
    }
    return 22;
}

i64 main() {
    return choose(0);
}
"""

    statement = parse(tokenize(source)).functions[0].body.statements[0]

    assert isinstance(statement, IfStatement)
    assert isinstance(statement.then_body.statements[0], ReturnStatement)


def test_parses_a_function_call_as_a_statement() -> None:
    source = """i64 helper() {
    return 0;
}

i64 main() {
    helper();
    return 42;
}
"""

    statement = parse(tokenize(source)).functions[1].body.statements[0]

    assert statement == ExpressionStatement(
        expression=CallExpression(
            name="helper",
            arguments=(),
            location=SourceLocation(line=6, column=5),
        ),
        location=SourceLocation(line=6, column=5),
    )


def test_parses_direct_else_if() -> None:
    source = """i64 main() {
    i64 result = 0;
    if (false) {
        result = 1;
    } else if (true) {
        result = 42;
    } else {
        result = 2;
    }
    return result;
}
"""

    statement = parse(tokenize(source)).functions[0].body.statements[1]

    assert isinstance(statement, IfStatement)
    assert statement.else_body is not None
    assert isinstance(statement.else_body.statements[0], IfStatement)


def test_parses_break_and_continue_inside_a_loop() -> None:
    source = """i64 main() {
    while (true) {
        if (false) {
            continue;
        }
        break;
    }
    return 42;
}
"""

    loop = parse(tokenize(source)).functions[0].body.statements[0]

    assert isinstance(loop, WhileStatement)
    nested_if = loop.body.statements[0]
    assert isinstance(nested_if, IfStatement)
    assert isinstance(nested_if.then_body.statements[0], ContinueStatement)
    assert isinstance(loop.body.statements[1], BreakStatement)


def test_parses_bool_parameter_and_return_types() -> None:
    source = """bool identity(bool value) {
    return value;
}

i64 main() {
    if (identity(true)) {
        return 42;
    }
    return 0;
}
"""

    program = parse(tokenize(source))

    assert program.functions[0].return_type_syntax == _type_syntax("bool")
    assert program.functions[0].parameters[0].type_syntax == _type_syntax("bool")


def test_reports_a_missing_closing_brace_at_end_of_file() -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize("i64 main() { return 42;"))

    assert str(error.value) == "1:24: expected '}', found end of file"


def test_reports_a_truncated_call_argument_as_a_missing_expression() -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize("i64 main() { return helper(1,"))

    assert str(error.value) == "1:30: expected expression, found end of file"


def test_reports_a_truncated_parameter_list_as_a_missing_type() -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize("i64 helper(i64 value,"))

    assert str(error.value) == "1:22: expected type, found end of file"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            """i64 main() {
    i64 value =
}
""",
            "3:1: expected expression, found '}'",
        ),
        ("i64 main() { return", "1:20: expected expression, found end of file"),
        (
            "i64 main() { return 1 &",
            "1:24: expected expression, found end of file",
        ),
        (
            "i64 main() { return ~",
            "1:22: expected expression, found end of file",
        ),
        (
            "i64 main() { return 1 <<",
            "1:25: expected expression, found end of file",
        ),
        (
            "i64 main() { return 1 /",
            "1:24: expected expression, found end of file",
        ),
        (
            "i64 main() { return 1 <=",
            "1:25: expected expression, found end of file",
        ),
        (
            "i64 main() { return true &&",
            "1:28: expected expression, found end of file",
        ),
        (
            "i64 main() { return !",
            "1:22: expected expression, found end of file",
        ),
        (
            "i64 main() { return bitcast<u64>(",
            "1:34: expected expression, found end of file",
        ),
        (
            "i64 main() { return bitcast<u64(value)",
            "1:32: expected '>', found '('",
        ),
        (
            """i64 main() {
    return helper(1 2);
}
""",
            "2:21: expected ')', found '2'",
        ),
    ],
)
def test_reports_other_hostile_syntax_without_internal_errors(
    source: str,
    expected: str,
) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert str(error.value) == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("i64 main()", "1:11: expected '{', found end of file"),
        ("i64 main(i64 value", "1:19: expected ')', found end of file"),
        ("i64 () { return 0; }", "1:5: expected identifier, found '('"),
    ],
)
def test_uses_source_spellings_in_expected_token_errors(
    source: str,
    expected: str,
) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert str(error.value) == expected


def test_parses_a_standalone_block_statement() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 result = 0;
    {
        i64 temporary = 42;
        result = temporary;
    }
    return result;
}
"""
        )
    )

    statement = program.functions[0].body.statements[1]

    assert isinstance(statement, BlockStatement)
    assert statement.location == SourceLocation(line=3, column=5)
    assert len(statement.body.statements) == 2


def test_parses_pointer_types_and_address_of_expression() -> None:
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

    identity = program.functions[0]
    main = program.functions[1]
    pointer_declaration = main.body.statements[1]
    return_statement = main.body.statements[2]

    assert identity.return_type_syntax == _type_syntax("*i64")
    assert identity.parameters[0].type_syntax == _type_syntax("*i64")
    assert isinstance(pointer_declaration, VariableDeclaration)
    assert pointer_declaration.type_syntax == _type_syntax("*i64")
    assert pointer_declaration.initializer == UnaryExpression(
        operator=UnaryOperator.ADDRESS_OF,
        operand=NameExpression(
            name="value",
            location=SourceLocation(line=7, column=21),
        ),
    )
    assert isinstance(return_statement, ReturnStatement)
    assert return_statement.expression == UnaryExpression(
        operator=UnaryOperator.DEREFERENCE,
        operand=CallExpression(
            name="identity",
            arguments=(
                NameExpression(
                    name="pointer",
                    location=SourceLocation(line=8, column=22),
                ),
            ),
            location=SourceLocation(line=8, column=13),
        ),
    )


def test_parses_assignment_through_a_pointer_place() -> None:
    program = parse(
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

    assignment = program.functions[0].body.statements[2]

    assert assignment == AssignmentStatement(
        target=UnaryExpression(
            operator=UnaryOperator.DEREFERENCE,
            operand=NameExpression(
                name="pointer",
                location=SourceLocation(line=4, column=6),
            ),
        ),
        expression=IntegerLiteral(value=42),
        location=SourceLocation(line=4, column=5),
    )


def test_parses_pointer_arithmetic_indexing_and_address_conversions() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 value = 42;
    *i64 pointer = &value;
    u64 address = to_address(pointer);
    *i64 restored = from_address<*i64>(address);
    *u8 bytes = ptrcast<*u8>(restored);
    *i64 next = pointer + 1;
    return pointer[0];
}
"""
        )
    )

    statements = program.functions[0].body.statements
    to_address = statements[2].initializer
    from_address = statements[3].initializer
    ptrcast = statements[4].initializer
    pointer_addition = statements[5].initializer
    pointer_index = statements[6].expression

    assert isinstance(to_address, ConversionExpression)
    assert to_address.operator is ConversionOperator.TO_ADDRESS
    assert to_address.target_type_syntax is None
    assert isinstance(from_address, ConversionExpression)
    assert from_address.operator is ConversionOperator.FROM_ADDRESS
    assert from_address.target_type_syntax == _type_syntax("*i64")
    assert isinstance(ptrcast, ConversionExpression)
    assert ptrcast.operator is ConversionOperator.PTRCAST
    assert ptrcast.target_type_syntax == _type_syntax("*u8")
    assert isinstance(pointer_addition, BinaryExpression)
    assert pointer_addition.operator is BinaryOperator.ADD
    assert isinstance(pointer_index, ast.IndexExpression)


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (
            "i64 main() { return to_address(",
            "expected expression, found end of file",
        ),
        (
            "i64 main() { return from_address(",
            "expected '<', found '('",
        ),
        (
            "i64 main() { return ptrcast<*i64>(",
            "expected expression, found end of file",
        ),
    ],
)
def test_reports_truncated_address_conversion_syntax(source: str, message: str) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert message in str(error.value)


def test_parses_layout_queries_over_recursive_type_syntax() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    return bitcast<i64>(sizeof<*[4]i64>() + alignof<[0]i64>());
}
"""
        )
    )

    conversion = program.functions[0].body.statements[0].expression
    expression = conversion.operand

    assert isinstance(expression, BinaryExpression)
    assert isinstance(expression.left, ast.LayoutQueryExpression)
    assert expression.left.operator is ast.LayoutOperator.SIZEOF
    assert expression.left.type_syntax == ast.PointerTypeSyntax(
        pointee=ast.ArrayTypeSyntax(
            length=4,
            element_type=ast.NamedTypeSyntax(name="i64"),
        )
    )
    assert isinstance(expression.right, ast.LayoutQueryExpression)
    assert expression.right.operator is ast.LayoutOperator.ALIGNOF
    assert expression.right.type_syntax == ast.ArrayTypeSyntax(
        length=0,
        element_type=ast.NamedTypeSyntax(name="i64"),
    )


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("i64 main() { return sizeof", "expected '<', found end of file"),
        ("i64 main() { return sizeof<", "expected type, found end of file"),
        ("i64 main() { return alignof<i64", "expected '>', found end of file"),
        ("i64 main() { return sizeof<i64>", "expected '(', found end of file"),
        ("i64 main() { return alignof<i64>(", "expected ')', found end of file"),
    ],
)
def test_reports_truncated_layout_query_syntax(source: str, message: str) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert message in str(error.value)


def test_parses_volatile_load_expression_and_store_statement() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 value = 0;
    *i64 pointer = &value;
    i64 loaded = volatile_load(pointer);
    volatile_store(pointer, loaded);
    return value;
}
"""
        )
    )

    statements = program.functions[0].body.statements
    load = statements[2].initializer
    store = statements[3]

    assert load == ast.VolatileLoadExpression(
        pointer=NameExpression(
            name="pointer",
            location=SourceLocation(line=4, column=32),
        ),
        location=SourceLocation(line=4, column=18),
    )
    assert store == ast.VolatileStoreStatement(
        pointer=NameExpression(
            name="pointer",
            location=SourceLocation(line=5, column=20),
        ),
        value=NameExpression(
            name="loaded",
            location=SourceLocation(line=5, column=29),
        ),
        location=SourceLocation(line=5, column=5),
    )


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (
            "i64 main() { return volatile_load",
            "expected '(', found end of file",
        ),
        (
            "i64 main() { return volatile_load(",
            "expected expression, found end of file",
        ),
        (
            "i64 main() { volatile_store(pointer",
            "expected ',', found end of file",
        ),
        (
            "i64 main() { volatile_store(pointer,",
            "expected expression, found end of file",
        ),
        (
            "i64 main() { volatile_store(pointer, 1",
            "expected ')', found end of file",
        ),
        (
            "i64 main() { volatile_store(pointer, 1)",
            "expected ';', found end of file",
        ),
    ],
)
def test_reports_truncated_volatile_access_syntax(source: str, message: str) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert message in str(error.value)


def test_parses_atomic_operations_orders_and_fences() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    u64 value = 0;
    *u64 pointer = &value;
    u64 loaded = atomic_load(pointer, acquire);
    atomic_store(pointer, 1, release);
    u64 exchanged = atomic_exchange(pointer, 2, acq_rel);
    u64 compared = atomic_compare_exchange(pointer, 2, 3, acq_rel, acquire);
    u64 fetched = atomic_fetch_xor(pointer, 1, relaxed);
    compiler_fence(acquire);
    thread_fence(seq_cst);
    return 42;
}
"""
        )
    )

    statements = program.functions[0].body.statements
    assert isinstance(statements[2].initializer, ast.AtomicLoadExpression)
    assert statements[2].initializer.order is ast.MemoryOrder.ACQUIRE
    assert isinstance(statements[3], ast.AtomicStoreStatement)
    assert statements[3].order is ast.MemoryOrder.RELEASE
    assert isinstance(statements[4].initializer, ast.AtomicExchangeExpression)
    assert statements[4].initializer.order is ast.MemoryOrder.ACQ_REL
    compare_exchange = statements[5].initializer
    assert isinstance(compare_exchange, ast.AtomicCompareExchangeExpression)
    assert compare_exchange.success_order is ast.MemoryOrder.ACQ_REL
    assert compare_exchange.failure_order is ast.MemoryOrder.ACQUIRE
    fetch = statements[6].initializer
    assert isinstance(fetch, ast.AtomicFetchExpression)
    assert fetch.operator is ast.AtomicFetchOperator.BITWISE_XOR
    assert fetch.order is ast.MemoryOrder.RELAXED
    assert statements[7] == ast.FenceStatement(
        kind=ast.FenceKind.COMPILER,
        order=ast.MemoryOrder.ACQUIRE,
        location=SourceLocation(line=9, column=5),
    )
    assert statements[8] == ast.FenceStatement(
        kind=ast.FenceKind.THREAD,
        order=ast.MemoryOrder.SEQ_CST,
        location=SourceLocation(line=10, column=5),
    )


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (
            "i64 main() { return atomic_load(pointer,",
            "expected memory order, found end of file",
        ),
        (
            "i64 main() { atomic_store(pointer, 1, acquire",
            "expected ')', found end of file",
        ),
        (
            "i64 main() { return atomic_compare_exchange(pointer, 0, 1, acq_rel,",
            "expected memory order, found end of file",
        ),
        (
            "i64 main() { compiler_fence(",
            "expected memory order, found end of file",
        ),
    ],
)
def test_reports_truncated_atomic_syntax(source: str, message: str) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert message in str(error.value)


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("*", "1:2: expected type, found end of file"),
        (
            "i64 main() { *i64 pointer =",
            "1:28: expected expression, found end of file",
        ),
        (
            "i64 main() { return &",
            "1:22: expected expression, found end of file",
        ),
        (
            "i64 main() { *pointer =",
            "1:24: expected expression, found end of file",
        ),
    ],
)
def test_reports_truncated_pointer_syntax(source: str, message: str) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert str(error.value) == message


def test_parses_structured_nested_pointer_type_syntax() -> None:
    program = parse(
        tokenize(
            """**i64 identity(**i64 pointer) {
    **i64 copy = pointer;
    return copy;
}

i64 main() {
    return 42;
}
"""
        )
    )

    function = program.functions[0]
    expected_type = PointerTypeSyntax(
        pointee=PointerTypeSyntax(pointee=NamedTypeSyntax(name="i64"))
    )

    assert function.return_type_syntax == expected_type
    assert function.parameters[0].type_syntax == expected_type
    declaration = function.body.statements[0]
    assert isinstance(declaration, VariableDeclaration)
    assert declaration.type_syntax == expected_type


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("struct Pair {", "expected type, found end of file"),
        (
            "struct Pair { i64 value } i64 main() { return 42; }",
            "expected ';', found '}'",
        ),
        (
            """struct Pair { i64 value; }
i64 main() { Pair pair = Pair { value 42 }; return 42; }
""",
            "expected ':', found '42'",
        ),
        (
            """struct Pair { i64 value; }
i64 main() { Pair pair = Pair { value: 42; }
""",
            "expected '}', found ';'",
        ),
        (
            """struct Pair { i64 value; }
i64 main() { Pair pair = Pair { value: 42 }; return pair.; }
""",
            "expected identifier, found ';'",
        ),
    ],
)
def test_reports_malformed_struct_syntax(source: str, message: str) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert message in str(error.value)


def test_parses_array_types_literals_and_indexing() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    [4]i64 values = [10, 20, 30, 40];
    u64 index = 2;
    return values[index];
}
"""
        )
    )

    declaration = program.functions[0].body.statements[0]
    assert isinstance(declaration, VariableDeclaration)
    assert declaration.type_syntax == ast.ArrayTypeSyntax(
        length=4,
        element_type=NamedTypeSyntax(name="i64"),
    )
    assert declaration.initializer == ast.ArrayLiteralExpression(
        elements=(
            IntegerLiteral(value=10),
            IntegerLiteral(value=20),
            IntegerLiteral(value=30),
            IntegerLiteral(value=40),
        ),
        repeat_count=None,
    )
    return_statement = program.functions[0].body.statements[2]
    assert isinstance(return_statement, ReturnStatement)
    assert return_statement.expression == ast.IndexExpression(
        base=NameExpression(name="values", location=SourceLocation(4, 12)),
        index=NameExpression(name="index", location=SourceLocation(4, 19)),
        location=SourceLocation(4, 18),
    )


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("i64 main() { [", "expected expression, found end of file"),
        ("i64 main() { [4", "expected ']', found end of file"),
        ("i64 main() { [4]", "expected ';', found end of file"),
        (
            "i64 main() { [2]i64 values = [1; }",
            "expected expression, found '}'",
        ),
        (
            "i64 main() { [2]i64 values = [1; 2, 3]; return 42; }",
            "expected ']', found ','",
        ),
        (
            "i64 main() { [1]i64 values = [42]; return values[",
            "expected expression, found end of file",
        ),
        (
            "i64 main() { [1]i64 values = [42]; return values[0",
            "expected ']', found end of file",
        ),
    ],
)
def test_reports_malformed_array_syntax(source: str, message: str) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert message in str(error.value)


def test_parses_scalar_globals_between_function_definitions() -> None:
    program = parse(
        tokenize(
            """i64 helper() { return 0; }
u64 counter = 0;
bool enabled = true;
i64 main() { return 42; }
"""
        )
    )

    assert [function.name for function in program.functions] == ["helper", "main"]
    assert len(program.globals) == 2
    assert program.globals[0] == ast.GlobalVariableDeclaration(
        name="counter",
        type_syntax=NamedTypeSyntax(name="u64"),
        initializer=IntegerLiteral(value=0),
        location=SourceLocation(2, 5),
    )
    assert program.globals[1] == ast.GlobalVariableDeclaration(
        name="enabled",
        type_syntax=NamedTypeSyntax(name="bool"),
        initializer=BooleanLiteral(value=True),
        location=SourceLocation(3, 6),
    )


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("u64 counter", "expected '=', found end of file"),
        ("u64 counter =", "expected expression, found end of file"),
        ("u64 counter = 0", "expected ';', found end of file"),
    ],
)
def test_reports_truncated_global_declarations(source: str, message: str) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert message in str(error.value)
