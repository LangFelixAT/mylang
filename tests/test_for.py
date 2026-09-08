"""For-loop syntax, scope, control flow, header traversal, and native execution."""

from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from compiler.ast import (
    AssignmentStatement, ConstantDeclaration, ForStatement, VariableDeclaration,
)
from compiler.codegen import generate
from compiler.lexer import tokenize
from compiler.parser import ParserError, parse
from compiler.semantic import SemanticError, analyze
from compiler.tokens import TokenKind

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def checked(source: str):
    program = parse(tokenize(source))
    return program, analyze(program)


def test_for_keyword_does_not_consume_identifier_prefixes() -> None:
    tokens = tokenize("for format for_loop")
    assert [token.kind for token in tokens[:-1]] == [
        TokenKind.FOR, TokenKind.IDENTIFIER, TokenKind.IDENTIFIER,
    ]


def test_for_ast_preserves_header_clauses_and_location() -> None:
    program, _ = checked("""
        i64 main() {
            for (u64 i = 0; i < 10; i = i + 1) { continue; }
            return 42;
        }
    """)
    loop = program.functions[0].body.statements[0]
    assert isinstance(loop, ForStatement)
    assert isinstance(loop.initializer, VariableDeclaration)
    assert isinstance(loop.update, AssignmentStatement)
    assert loop.condition is not None
    assert (loop.location.line, loop.location.column) == (3, 13)


@pytest.mark.parametrize("initializer", ["", "i = 0"])
@pytest.mark.parametrize("condition", ["", "i < 2"])
@pytest.mark.parametrize("update", ["", "i = i + 1"])
def test_each_header_clause_can_be_omitted(initializer, condition, update) -> None:
    program, analysis = checked(
        f"i64 main() {{ i64 i = 0; for ({initializer}; {condition}; {update}) "
        "{ break; } return 42; }"
    )
    loop = program.functions[0].body.statements[1]
    assert (loop.initializer is None) == (initializer == "")
    assert (loop.condition is None) == (condition == "")
    assert (loop.update is None) == (update == "")
    generate(program, analysis)


@pytest.mark.parametrize("source", [
    "i64 main() { for (;;) { return 42; } }",
    "i64 main() { for (;;) {} }",
    "i64 main() { for (; true;) { continue; } }",
    "i64 main() { constexpr bool YES = true; for (; YES;) {} }",
    "i64 main() { for (constexpr bool YES = true; YES;) { return 42; } }",
    "i64 main() { for (;;) { if (false) { break; } } }",
    "i64 main() { for (;;) { for (;;) { break; } } }",
    "i64 main() { for (;;) { while (true) { break; } return 42; } }",
    "i64 main() { while (true) { for (;;) { break; } return 42; } }",
    "i64 main() { if (true) { for (;;) { return 42; } } else { return 0; } }",
    "i64 main() { for (; false;) {} return 42; }",
])
def test_return_and_infinite_loop_outcomes(source: str) -> None:
    program, analysis = checked(source)
    generate(program, analysis)


@pytest.mark.parametrize("source", [
    "i64 main() { for (;;) { break; } }",
    "i64 main() { for (; false;) { return 42; } }",
    "i64 main() { for (i64 i = 0; i < 1; i = i + 1) { return 42; } }",
    "i64 main() { bool yes = true; for (; yes;) {} }",
    "i64 main() { constexpr bool NO = false; for (; NO;) {} }",
    "i64 main() { for (;;) { bool stop = true; if (stop) { break; } } }",
])
def test_loops_with_a_fallthrough_path_require_a_return(source: str) -> None:
    with pytest.raises(SemanticError, match="may exit without returning"):
        checked(source)


@pytest.mark.parametrize("body", [
    "i64 i = 7; for (i64 i = i; i < 8; i = i + 1) { i64 i = 99; }",
    "for (i64 i = 0; i < 1; i = i + 1) {} i64 i = 42;",
    "for (i64 i = 0; i < 1; i = i + 1) {} for (i64 i = 0; i < 1; i = i + 1) {}",
    "for (const i64 i = 0; i == 0;) { break; }",
    "for (constexpr u64 N = 2; false;) { [N]u8 a = [0; N]; }",
    'for ([_]u8 a = "ab"; a[0] == b\'a\'; a = "cd") {}',
    "i64 x = 0; for (*i64 p = &x; *p < 2; *p = *p + 1) {}",
    "i64 x = 0; for (volatile_store(&x, 0); x < 2; volatile_store(&x, x + 1)) {}",
    "i64 x = 0; for (atomic_store(&x, 0, relaxed); x < 2; atomic_fetch_add(&x, 1, relaxed)) {}",
    "i64 x = 0; for (atomic_load(&x, relaxed); false; atomic_store(&x, 1, release)) {}",
    "i64 x = 0; for (volatile_load(&x); false; volatile_load(&x)) {}",
    "for (compiler_fence(seq_cst); false; thread_fence(seq_cst)) {}",
    "for (thread_fence(acquire); false; compiler_fence(release)) {}",
])
def test_headers_reuse_existing_types_scopes_and_effectful_statements(body: str) -> None:
    program, analysis = checked(f"i64 main() {{ {body} return 42; }}")
    generate(program, analysis)


def test_initializer_constexpr_is_kept_as_a_declaration() -> None:
    program, analysis = checked(
        "i64 main() { for (constexpr bool YES = true; YES;) { return 42; } }"
    )
    loop = program.functions[0].body.statements[0]
    assert isinstance(loop.initializer, ConstantDeclaration)
    assert "YES:" not in generate(program, analysis)


@pytest.mark.parametrize("body", [
    "for (i64 i = 0; i < 2; i = i + 1) {} i64 x = i;",
    "for (i64 i = i; false;) {}",
    "for (; true; x = 1) { i64 x = 0; break; }",
    "for (; x == 0;) { i64 x = 0; break; }",
    "for (const i64 i = 0; true; i = i + 1) { break; }",
    "for (constexpr i64 N = 0; true; N = 1) { break; }",
    "for (i64 i = 0; i;) {}",
    "for (; 1;) {}",
    "for (; false; missing()) {}",
    "for (; false;) { i64 x = missing; }",
    "for (;;) { return 42; } i64 x = missing;",
    "for (;;) { break; } continue;",
    "for (;;) { break; } break;",
    "for (1 + 2; false;) {}",
    "for (; false; 1 + 2) {}",
    "for (i64 i = 0; false; i) {}",
    "for (constexpr u64 N = 2; false;) {} [N]u8 a = [0; 2];",
    "for (compiler_fence(relaxed); false;) {}",
    "for (; false; thread_fence(relaxed)) {}",
])
def test_invalid_header_and_scope_uses_are_diagnosed(body: str) -> None:
    with pytest.raises(SemanticError):
        checked(f"i64 main() {{ {body} return 42; }}")


@pytest.mark.parametrize("tail", [
    "for", "for (", "for (;", "for (;;", "for (;;)", "for (;;) {",
    "for (i64", "for (i64 i", "for (i64 i =", "for (i64 i = 0",
    "for (i64 i = 0;", "for (i64 i = 0; i <", "for (i64 i = 0; i < 2",
    "for (i64 i = 0; i < 2;", "for (i64 i = 0; i < 2; i =",
    "for (i64 i = 0; i < 2; i = i +", "for (i64 i = 0; i < 2; i = i + 1",
    "for (i64 i = 0; i < 2; i = i + 1) {",
    "for (volatile_store(", "for (;; atomic_store(",
])
def test_truncated_for_headers_and_bodies_raise_parser_errors(tail: str) -> None:
    with pytest.raises(ParserError):
        parse(tokenize("i64 main() { " + tail))


@pytest.mark.parametrize("loop", [
    "for () {}", "for (true) {}", "for (; true) {}", "for (;;;) {}",
    "for (i64 i = 0, j = 0; true;) {}",
    "for (;; i64 j = 0) {}", "for (;; constexpr i64 N = 0) {}",
    "for (break; true;) {}", "for (;; continue) {}", "for (;; return 42) {}",
    "for ({}; true;) {}", "for (;; if (true) {}) {}",
    "for (i64 i = 0; i = 1; i = i + 1) {}",
    "for (i64 i = 0; i < 2; i++) {}",
    "for (;;) break;", "for (;;);", "for (;;) {} else {}",
    "for (i64 i = 0; true; i = 1, i = 2) {}",
])
def test_unsupported_for_syntax_is_a_parser_error(loop: str) -> None:
    with pytest.raises(ParserError):
        parse(tokenize(f"i64 main() {{ {loop} return 42; }}"))


@pytest.mark.parametrize("loop", [
    "for (call(); false;) {}",
    "for (; call() == 0;) { break; }",
    "for (; false; call()) {}",
    "for (; false;) { call(); }",
])
def test_calls_in_every_loop_component_request_a_stack_frame(loop: str) -> None:
    program, analysis = checked(
        f"i64 call() {{ return 42; }} i64 main() {{ {loop} return 42; }}"
    )
    body = generate(program, analysis).split("main:\n")[1]
    assert "push rbp" in body
    assert "call call" in body


def test_continue_targets_update_and_break_targets_exit() -> None:
    program, analysis = checked("""
        i64 main() {
            for (i64 i = 0; i < 5; i = i + 1) {
                if (i == 2) { continue; }
                break;
            }
            return 42;
        }
    """)
    assembly = generate(program, analysis)
    update_label = next(line for line in assembly.splitlines() if line.startswith(".Lfor_update"))
    end_label = next(line for line in assembly.splitlines() if line.startswith(".Lfor_end"))
    assert f"jmp {update_label[:-1]}" in assembly
    assert f"jmp {end_label[:-1]}" in assembly


def test_for_foundation_compiles_links_and_runs(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"
    source = PROJECT_ROOT / "tests" / "programs" / "for_foundation.my"
    assembly = tmp_path / "for_foundation.s"
    executable = tmp_path / "for_foundation.exe"
    for command in (
        [sys.executable, "-m", "compiler", str(source), "-o", str(assembly)],
        [clang, "-fuse-ld=lld", "-nostdlib", "-Wl,/entry:main",
         "-Wl,/subsystem:console", str(assembly), "-o", str(executable)],
    ):
        result = subprocess.run(
            command, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=60,
        )
        assert result.returncode == 0, result.stderr
    result = subprocess.run([str(executable)], capture_output=True, timeout=10)
    assert result.returncode == 42, result.stderr
