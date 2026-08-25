from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from compiler.codegen import generate
from compiler.lexer import tokenize
from compiler.parser import parse
from compiler.semantic import analyze


def test_generates_a_function_that_returns_an_integer() -> None:
    program = parse(tokenize("i64 main() { return 42; }"))

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    mov rax, 42
    ret
"""
    )


def test_generates_addition() -> None:
    program = parse(tokenize("i64 main() { return 20 + 22; }"))

    assert (
        generate(program)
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


def test_generates_subtraction_in_left_to_right_order() -> None:
    program = parse(tokenize("i64 main() { return 50 - 8; }"))

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    mov rax, 50
    push rax
    mov rax, 8
    pop rcx
    sub rcx, rax
    mov rax, rcx
    ret
"""
    )


def test_generates_nested_multiplication() -> None:
    program = parse(tokenize("i64 main() { return (2 + 3) * 4; }"))

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    mov rax, 2
    push rax
    mov rax, 3
    pop rcx
    add rax, rcx
    push rax
    mov rax, 4
    pop rcx
    imul rax, rcx
    ret
"""
    )


def test_generates_stack_storage_for_local_variables() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 x = 20;
    i64 y = x + 22;
    return y;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 20
    mov qword ptr [rbp - 8], rax
    mov rax, qword ptr [rbp - 8]
    push rax
    mov rax, 22
    pop rcx
    add rax, rcx
    mov qword ptr [rbp - 16], rax
    mov rax, qword ptr [rbp - 16]
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_code_that_updates_a_local_variable() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    i64 x = 20;
    x = x + 22;
    return x;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 20
    mov qword ptr [rbp - 8], rax
    mov rax, qword ptr [rbp - 8]
    push rax
    mov rax, 22
    pop rcx
    add rax, rcx
    mov qword ptr [rbp - 8], rax
    mov rax, qword ptr [rbp - 8]
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_normalized_boolean_literals() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool enabled = true;
    bool disabled = false;
    return 42;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 1
    mov qword ptr [rbp - 8], rax
    mov rax, 0
    mov qword ptr [rbp - 16], rax
    mov rax, 42
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_signed_less_than_comparison() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool answer = 20 < 22;
    return 42;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 20
    push rax
    mov rax, 22
    pop rcx
    cmp rcx, rax
    setl al
    movzx rax, al
    mov qword ptr [rbp - 8], rax
    mov rax, 42
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_equality_comparison() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool answer = true == false;
    return 42;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 1
    push rax
    mov rax, 0
    pop rcx
    cmp rcx, rax
    sete al
    movzx rax, al
    mov qword ptr [rbp - 8], rax
    mov rax, 42
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generates_inequality_comparison() -> None:
    program = parse(
        tokenize(
            """i64 main() {
    bool answer = true != false;
    return 42;
}
"""
        )
    )

    assert (
        generate(program)
        == """.intel_syntax noprefix
.text
.globl main
main:
    push rbp
    mov rbp, rsp
    sub rsp, 16
    mov rax, 1
    push rax
    mov rax, 0
    pop rcx
    cmp rcx, rax
    setne al
    movzx rax, al
    mov qword ptr [rbp - 8], rax
    mov rax, 42
    mov rsp, rbp
    pop rbp
    ret
"""
    )


def test_generated_assembly_returns_the_expression_result(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    program = parse(
        tokenize(
            """i64 main() {
    i64 x = 20;
    bool less = x < 22;
    bool equal = less == true;
    bool different = equal != false;
    return x + 22;
}
"""
        )
    )
    analyze(program)
    assembly_path = tmp_path / "program.s"
    executable_path = tmp_path / "program.exe"
    assembly_path.write_text(generate(program), encoding="utf-8")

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
