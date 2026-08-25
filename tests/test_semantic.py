import pytest

from compiler.lexer import tokenize
from compiler.parser import parse
from compiler.semantic import SemanticError, analyze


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
        "2:9: operator '+' requires 'i64' operands, found 'bool' and 'i64'"
    )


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
        "2:10: operator '<' requires 'i64' operands, found 'bool' and 'bool'"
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
        "2:10: operator '==' requires operands of the same type, found 'i64' and 'bool'"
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
        "2:10: operator '!=' requires operands of the same type, found 'bool' and 'i64'"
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
