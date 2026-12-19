from pathlib import Path

import pytest

from compiler.diagnostics import format_diagnostic
from compiler.driver import DriverError, check_units


@pytest.mark.parametrize(
    ("text", "header", "excerpt"),
    [
        (
            "i64 main() {\n\treturn @;\n}",
            "2:9: unexpected character",
            "2 |     return @;\n  |            ^",
        ),
        ("i64 main() {\n    return 42\n}", "3:1: expected ';'", "3 | }\n  | ^"),
        (
            "i64 main() {\n    return missing;\n}",
            "2:12: unknown variable",
            "2 |     return missing;\n  |            ^",
        ),
        ("i64 main() {\n", "2:1:", "2 | \n  | ^"),
    ],
)
def test_source_context(tmp_path, text, header, excerpt):
    source = tmp_path / "with spaces.my"
    source.write_text(text, encoding="utf-8-sig", newline="\r\n")
    with pytest.raises(DriverError) as error:
        check_units([source], library=False)
    assert str(error.value).startswith(f"{source}:{header}")
    assert str(error.value).endswith(excerpt)


def test_control_and_wide_characters():
    message = format_diagnostic(Path("x"), "\n" * 9 + "字e\u0301\x1b!", "10:5: error")
    assert message == "x:10:5: error\n10 | 字e\u0301\\x1b!\n   |        ^"


@pytest.mark.parametrize(
    "reason", ["missing main", "0:1: invalid", "1:5: far", "2:1: far"]
)
def test_unlocated_errors_keep_header(reason):
    assert format_diagnostic(Path("x"), "a", reason) == f"x:{reason}"
