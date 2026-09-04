from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from compiler.ast import ExternalGlobalDeclaration, GlobalVariableDeclaration
from compiler.codegen import generate
from compiler.lexer import tokenize
from compiler.parser import ParserError, parse
from compiler.semantic import SemanticError, analyze
from compiler.types import U64


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_parses_imported_and_exported_global_declarations() -> None:
    program = parse(
        tokenize(
            """extern "mylang" u64 imported;
export "mylang" u64 exported = 42;
u64 private = 0;
i64 main() { return 42; }
"""
        )
    )

    imported, exported, private = program.globals

    assert isinstance(imported, ExternalGlobalDeclaration)
    assert imported.abi == "mylang"
    assert imported.name == "imported"
    assert imported.type_syntax.name == "u64"
    assert isinstance(exported, GlobalVariableDeclaration)
    assert exported.export_abi == "mylang"
    assert exported.name == "exported"
    assert isinstance(private, GlobalVariableDeclaration)
    assert private.export_abi is None


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (
            'extern "mylang" u64 imported = 0;',
            "expected ';', found '='",
        ),
        (
            'export "mylang" u64 exported;',
            "expected '=', found ';'",
        ),
        (
            'extern "mylang" u64',
            "expected identifier, found end of file",
        ),
        (
            'export "mylang" u64 exported =',
            "expected expression, found end of file",
        ),
    ],
)
def test_reports_malformed_global_linkage_declarations(
    source: str,
    message: str,
) -> None:
    with pytest.raises(ParserError) as error:
        parse(tokenize(source))

    assert message in str(error.value)


def test_imported_globals_are_typed_addressable_symbols() -> None:
    program = parse(
        tokenize(
            """extern "mylang" u64 imported;
*u64 imported_pointer = &imported;
i64 main() {
    imported = *imported_pointer + 1;
    return bitcast<i64>(imported);
}
"""
        )
    )

    analysis = analyze(program)
    pointer_initializer = program.globals[1].initializer
    return_expression = program.functions[0].body.statements[1].expression.operand

    assert analysis.type_of(pointer_initializer).pointee == U64
    assert analysis.type_of(return_expression) == U64
    assert analysis.is_global_reference(return_expression)


@pytest.mark.parametrize(
    ("declaration", "message"),
    [
        (
            'extern "win64" u64 value;',
            "unsupported external global ABI 'win64'; only 'mylang' is currently supported",
        ),
        (
            'export "win64" u64 value = 0;',
            "unsupported global export ABI 'win64'; only 'mylang' is currently supported",
        ),
        (
            'extern "unknown" u64 value;',
            "unsupported external global ABI 'unknown'; only 'mylang' is currently supported",
        ),
        (
            'extern "mylang" u64 value; u64 value = 0;',
            "duplicate global variable 'value'",
        ),
        (
            'extern "mylang" u64 value; i64 value() { return 0; }',
            "top-level name 'value' is already used by a global variable",
        ),
    ],
)
def test_rejects_invalid_global_linkage(
    declaration: str,
    message: str,
) -> None:
    program = parse(tokenize(f"{declaration}\ni64 main() {{ return 42; }}"))

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert message in str(error.value)


def test_emits_external_and_global_data_symbols() -> None:
    program = parse(
        tokenize(
            """struct Pair { u64 left; u64 right; }
extern "mylang" u64 imported;
extern "mylang" Pair imported_pair;
export "mylang" u64 exported = 42;
export "mylang" Pair exported_pair = Pair { left: 20, right: 22 };
u64 private = 1;
*u64 imported_pointer = &imported;
*u64 imported_right_pointer = &imported_pair.right;
i64 main() { return bitcast<i64>(*imported_pointer); }
"""
        )
    )

    assembly = generate(program)

    assert ".extern imported" in assembly
    assert ".extern imported_pair" in assembly
    assert ".globl exported" in assembly
    assert ".globl exported_pair" in assembly
    assert ".globl private" not in assembly
    assert "exported:\n.quad 42" in assembly
    assert (
        "exported_pair:\n.byte 20, 0, 0, 0, 0, 0, 0, 0, 22, 0, 0, 0, 0, 0, 0, 0"
    ) in assembly
    assert "private:\n.quad 1" in assembly
    assert "imported_pointer:\n.quad imported" in assembly
    assert "imported_right_pointer:\n.quad imported_pair + 8" in assembly
    assert "\nimported:" not in assembly
    assert "\nimported_pair:" not in assembly


def test_generated_global_linkage_program_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "global_linkage.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    generated_path = tmp_path / "global_linkage_program.s"
    executable_path = tmp_path / "global_linkage.exe"
    generated_path.write_text(generate(program, analysis), encoding="utf-8")

    build = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(generated_path),
            str(PROJECT_ROOT / "examples" / "global_linkage.s"),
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
