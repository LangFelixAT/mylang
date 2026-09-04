from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from compiler.codegen import generate
from compiler.lexer import tokenize
from compiler.parser import parse
from compiler.semantic import SemanticError, analyze


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_library_analysis_allows_a_source_unit_without_main() -> None:
    program = parse(
        tokenize(
            """export "mylang" u64 answer = 42;
export "mylang" u64 get_answer() { return answer; }
"""
        )
    )

    with pytest.raises(SemanticError, match="program must define a 'main' function"):
        analyze(program)

    analysis = analyze(program, require_main=False)
    assembly = generate(program, analysis)

    assert ".globl answer" in assembly
    assert ".globl get_answer" in assembly
    assert ".globl main" not in assembly


@pytest.mark.parametrize(
    "source",
    [
        "i64 main(i64 value) { return value; }",
        "u64 main() { return 42; }",
    ],
)
def test_library_analysis_still_validates_a_present_main(source: str) -> None:
    with pytest.raises(SemanticError):
        analyze(parse(tokenize(source)), require_main=False)


def test_cli_library_mode_compiles_without_main(tmp_path: Path) -> None:
    source_path = tmp_path / "library.my"
    output_path = tmp_path / "library.s"
    source_path.write_text(
        'export "mylang" u64 answer = 42;',
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "compiler",
            str(source_path),
            "--library",
            "-o",
            str(output_path),
        ],
        cwd=PROJECT_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assembly = output_path.read_text(encoding="utf-8")
    assert ".globl answer" in assembly
    assert ".globl main" not in assembly


def test_cli_program_mode_continues_to_require_main(tmp_path: Path) -> None:
    source_path = tmp_path / "library.my"
    output_path = tmp_path / "library.s"
    source_path.write_text("u64 answer = 42;", encoding="utf-8")

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "compiler",
            str(source_path),
            "-o",
            str(output_path),
        ],
        cwd=PROJECT_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "program must define a 'main' function" in result.stderr
    assert not output_path.exists()


def test_independently_compiled_mylang_units_link_and_return_42(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    library_source = PROJECT_ROOT / "examples" / "separate_library.my"
    main_source = PROJECT_ROOT / "examples" / "separate_main.my"
    library_assembly = tmp_path / "separate_library.s"
    main_assembly = tmp_path / "separate_main.s"
    library_object = tmp_path / "separate_library.obj"
    main_object = tmp_path / "separate_main.obj"
    executable = tmp_path / "separate.exe"

    for source, output, extra_arguments in (
        (library_source, library_assembly, ["--library"]),
        (main_source, main_assembly, []),
    ):
        compile_result = subprocess.run(
            [
                sys.executable,
                "-m",
                "compiler",
                str(source),
                *extra_arguments,
                "-o",
                str(output),
            ],
            cwd=PROJECT_ROOT,
            check=False,
            capture_output=True,
            text=True,
        )
        assert compile_result.returncode == 0, compile_result.stderr

    library_text = library_assembly.read_text(encoding="utf-8")
    main_text = main_assembly.read_text(encoding="utf-8")
    assert "private_value:" in library_text
    assert "private_value:" in main_text
    assert ".globl private_value" not in library_text
    assert ".globl private_value" not in main_text
    assert "shared_value_pointer:\n.quad shared_value" in main_text

    for assembly, object_path in (
        (library_assembly, library_object),
        (main_assembly, main_object),
    ):
        assemble_result = subprocess.run(
            [clang, "-c", str(assembly), "-o", str(object_path)],
            check=False,
            capture_output=True,
            text=True,
        )
        assert assemble_result.returncode == 0, assemble_result.stderr

    link_result = subprocess.run(
        [
            clang,
            "-fuse-ld=lld",
            "-nostdlib",
            "-Wl,/entry:main",
            "-Wl,/subsystem:console",
            str(library_object),
            str(main_object),
            "-o",
            str(executable),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert link_result.returncode == 0, link_result.stderr

    result = subprocess.run([executable], check=False)

    assert result.returncode == 42
