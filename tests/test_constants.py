from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from compiler.codegen import generate
from compiler.constants import ScalarConstant
from compiler.lexer import tokenize
from compiler.parser import parse
from compiler.semantic import SemanticError, analyze
from compiler.types import BOOL, I8, I16, I64, U8, U64


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_evaluates_every_scalar_constant_expression_family() -> None:
    program = parse(
        tokenize(
            """struct Header {
    u8 tag;
    i64 payload;
}

u8 wrapped = 255 + 1;
i8 negated = ~1;
u64 mask = (1 << 8) - 1;
i16 multiplied = -7 * 6;
u8 bitwise = (0b1100 & 0b1010) | (0b0101 ^ 0b0011);
u8 logical_right = 128 >> 7;
u8 unsigned_quotient = truncate<u8>(255) / truncate<u8>(2);
i64 quotient = -7 / 3;
i64 remainder = -7 % 3;
i64 overflow_quotient = -9223372036854775808 / -1;
u64 oversized_left = 1 << 64;
i8 oversized_right = -2 >> 64;
bool compared = 20 + 22 == 42;
bool ordered = 1 < 2 && 2 <= 2 && 3 > 2 && 3 >= 3;
bool signed_order = truncate<i8>(255) < truncate<i8>(1);
bool unsigned_order = truncate<u8>(255) > truncate<u8>(1);
bool unequal = 1 != 2;
bool logical = !false && (true || false);
u64 header_size = sizeof<Header>();
u64 header_alignment = alignof<Header>();
u8 low_bits = truncate<u8>(bitcast<u64>(-1));
i64 widened = widen<i64>(truncate<i8>(42));

i64 main() { return 42; }
"""
        )
    )

    analysis = analyze(program)
    expected = {
        "wrapped": ScalarConstant(U8, 0),
        "negated": ScalarConstant(I8, 0xFE),
        "mask": ScalarConstant(U64, 255),
        "multiplied": ScalarConstant(I16, (1 << 16) - 42),
        "bitwise": ScalarConstant(U8, 14),
        "logical_right": ScalarConstant(U8, 1),
        "unsigned_quotient": ScalarConstant(U8, 127),
        "quotient": ScalarConstant(I64, (1 << 64) - 2),
        "remainder": ScalarConstant(I64, (1 << 64) - 1),
        "overflow_quotient": ScalarConstant(I64, 1 << 63),
        "oversized_left": ScalarConstant(U64, 0),
        "oversized_right": ScalarConstant(I8, 0xFF),
        "compared": ScalarConstant(BOOL, 1),
        "ordered": ScalarConstant(BOOL, 1),
        "signed_order": ScalarConstant(BOOL, 1),
        "unsigned_order": ScalarConstant(BOOL, 1),
        "unequal": ScalarConstant(BOOL, 1),
        "logical": ScalarConstant(BOOL, 1),
        "header_size": ScalarConstant(U64, 16),
        "header_alignment": ScalarConstant(U64, 8),
        "low_bits": ScalarConstant(U8, 255),
        "widened": ScalarConstant(I64, 42),
    }

    assert {
        declaration.name: analysis.global_constant(declaration.name)
        for declaration in program.globals
    } == expected


def test_constant_boolean_operators_short_circuit_trapping_arithmetic() -> None:
    program = parse(
        tokenize(
            """bool false_result = false && (1 / 0 == 0);
bool true_result = true || (1 % 0 == 0);
i64 main() { return 42; }
"""
        )
    )

    analysis = analyze(program)

    assert analysis.global_constant("false_result") == ScalarConstant(BOOL, 0)
    assert analysis.global_constant("true_result") == ScalarConstant(BOOL, 1)


@pytest.mark.parametrize("operator", ["/", "%"])
def test_rejects_a_constant_operation_that_would_trap(operator: str) -> None:
    program = parse(
        tokenize(f"i64 invalid = 1 {operator} 0; i64 main() {{ return 42; }}")
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert (
        "global initializer is not a constant expression: "
        "division by zero would trap during constant evaluation"
    ) in str(error.value)


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (
            "u64 source = 1; u64 invalid = source + 1;",
            "variable references are not allowed in a constant expression",
        ),
        (
            "u64 compute() { return 1; } u64 invalid = compute();",
            "function calls are not allowed in a constant expression",
        ),
        (
            "*u64 source = from_address<*u64>(0); u64 invalid = to_address(source);",
            "variable references are not allowed in a constant expression",
        ),
        (
            "bool source = true; bool invalid = true || source;",
            "variable references are not allowed in a constant expression",
        ),
    ],
)
def test_rejects_runtime_dependencies_even_when_short_circuited(
    source: str,
    message: str,
) -> None:
    program = parse(tokenize(f"{source} i64 main() {{ return 42; }}"))

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert message in str(error.value)


def test_generated_constant_expression_program_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "constant_expressions.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "constant_expressions.s"
    executable_path = tmp_path / "constant_expressions.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(assembly_path),
            "-o",
            str(executable_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr

    result = subprocess.run([executable_path], check=False)

    assert result.returncode == 42
