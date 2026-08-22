from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_module_entry_point_displays_help() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "compiler", "--help"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert "Compile MyLang source code." in result.stdout


def test_module_entry_point_displays_version() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "compiler", "--version"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert result.stdout.strip() == "mylangc 0.1.0"


def test_compiles_source_file_to_assembly(tmp_path: Path) -> None:
    source_path = tmp_path / "answer.my"
    output_path = tmp_path / "answer.s"
    source_path.write_text(
        "i64 main() { return 20 + 22; }",
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "compiler",
            str(source_path),
            "-o",
            str(output_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert (
        output_path.read_text(encoding="utf-8")
        == """.intel_syntax noprefix
.text
.globl main
main:
    mov rax, 20
    push rax
    mov rax, 22
    pop rcx
    add rax, rcx
    ret
"""
    )


def test_reports_source_errors_without_a_traceback(tmp_path: Path) -> None:
    source_path = tmp_path / "broken.my"
    output_path = tmp_path / "broken.s"
    source_path.write_text(
        """i64 main() {
    return 42
}
""",
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "compiler",
            str(source_path),
            "-o",
            str(output_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert result.stderr == f"{source_path}:3:1: expected ';', found '}}'\n"
    assert not output_path.exists()


def test_reports_semantic_errors_without_a_traceback(tmp_path: Path) -> None:
    source_path = tmp_path / "unknown.my"
    output_path = tmp_path / "unknown.s"
    source_path.write_text(
        """i64 main() {
    return missing;
}
""",
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "compiler",
            str(source_path),
            "-o",
            str(output_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert result.stderr == f"{source_path}:2:12: unknown variable 'missing'\n"
    assert not output_path.exists()


def test_reports_a_missing_source_file_without_a_traceback(tmp_path: Path) -> None:
    source_path = tmp_path / "missing.my"
    output_path = tmp_path / "missing.s"

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "compiler",
            str(source_path),
            "-o",
            str(output_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert result.stderr == f"{source_path}: file not found\n"
    assert not output_path.exists()
