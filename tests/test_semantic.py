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
