"""Compile-time fixed-size array queries, including native acceptance."""

from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from compiler.ast import LengthExpression
from compiler.codegen import generate
from compiler.lexer import tokenize
from compiler.parser import ParserError, parse
from compiler.semantic import SemanticError, analyze
from compiler.tokens import TokenKind
from compiler.types import U64

ROOT = Path(__file__).resolve().parents[1]


def compile_unit(source: str) -> str:
    program = parse(tokenize(source))
    return generate(program, analyze(program, require_main=False))


def test_length_keyword_and_unevaluated_literal() -> None:
    assert tokenize("len")[0].kind is TokenKind.LEN
    assert tokenize("length")[0].kind is TokenKind.IDENTIFIER
    program = parse(tokenize('constexpr u64 N = len("é");'))
    analysis = analyze(program, require_main=False)
    query = program.constants[0].initializer
    assert isinstance(query, LengthExpression)
    assert analysis.type_of(query) == U64
    assert analysis.named_constant("N").value == 2
    assert ".rdata" not in generate(program, analysis)


@pytest.mark.parametrize(("operand", "count"), [
    ('""', 0), ('c""', 1), ('"é!"', 3), ('b"abc"', 3),
    ('c"é"', 3), ('b"\\x00z"', 2), ('"a\\0b"', 3),
])
def test_literal_byte_counts(operand: str, count: int) -> None:
    asm = compile_unit(f"u64 read() {{ return len({operand}); }}")
    assert f"mov rax, {count}" in asm


@pytest.mark.parametrize(("source", "expected"), [
    ("constexpr u64 N = len(data); [_]i64 data = [1,2,3];", 3),
    ("constexpr u64 N = len(data); const [_]u8 data = [1; 0];", 0),
    ('constexpr u64 N = len(data); extern "mylang" [5]i64 data;', 5),
    ("constexpr u64 N = len(f(1)); [6]u8 f(i64 x) { return [1; 6]; }", 6),
    ("constexpr u64 N = len(m[1]); [2][4]u8 m = [[0;4];2];", 4),
    ("struct S { [3]i64 data; } S s = S { data: [0;3] }; "
     "constexpr u64 N = len(s.data);", 3),
    ("constexpr u64 N = len(a); [len(b)]u8 a = [0;4]; [_]u8 b = [0;4];", 4),
])
def test_forward_type_queries(source: str, expected: int) -> None:
    program = parse(tokenize(source))
    analysis = analyze(program, require_main=False)
    assert analysis.named_constant("N").value == expected
    generate(program, analysis)


def test_no_runtime_access_or_call() -> None:
    asm = compile_unit("""
        extern "mylang" [3]i64 compute(u64 index);
        u64 read(*[4]u8 ptr) {
            constexpr u64 N = len(compute(1 / 0));
            return len(*ptr) + len(compute(volatile_load(&N_value))) + N;
        }
        u64 N_value = 5;
    """)
    assert "call " not in asm
    assert "idiv" not in asm
    assert "rip +" not in asm
    assert "mov rax, 4" in asm
    assert "mov rax, 3" in asm


def test_constant_initialization_shadowing_and_repetitions() -> None:
    asm = compile_unit("""
        [_]u8 bytes = [0; 7];
        u64 size = len(bytes);
        struct S { [len(bytes)]u8 items; }
        u64 test() {
            [_]u8 bytes = [0; 3];
            [len(bytes)]u8 other = [1; len(bytes)];
            return len(other);
        }
    """)
    assert ".quad 7" in asm
    assert "mov rax, 3" in asm


@pytest.mark.parametrize(("source", "message"), [
    ("u64 f() { return len(1); }", "fixed-size array"),
    ("u64 f(*u8 p) { return len(p); }", "fixed-size array"),
    ("u64 f(*[3]u8 p) { return len(p); }", "fixed-size array"),
    ("u64 f() { return len(missing); }", "unknown variable"),
    ("u64 f() { return len([1, 2]); }", "expected array type"),
    ("u64 f() { return len(missing()); }", "unknown function"),
    ("[1]u8 f(u8 x) { return [x]; } u64 g() { return len(f()); }", "expects"),
    ("[len(a)]u8 a = [];", "cyclic global"),
    ("[len(b)]u8 a = []; [len(a)]u8 b = [];", "cyclic global"),
    ("[len(f())]u8 f() { return []; }", "cyclic function"),
    ("constexpr u64 N = len(a); [N]u8 a = [];", "cyclic constexpr"),
    ("u8 f([2]u8 a) { return a[len(a)]; }", "outside"),
    ("u64 f([2][3]u8 a) { return len(a[2]); }", "outside"),
    ("u64 f([2][3]u8 a) { return len(a[false]); }", "index must have type"),
])
def test_rejected_operands_and_cycles(source: str, message: str) -> None:
    with pytest.raises(SemanticError, match=rf"\d+:\d+: .*{message}"):
        compile_unit(source)


@pytest.mark.parametrize("query", ["len", "len(", "len()", "len(a", "len(a,b)", "len<u8>()"])
def test_query_parser_errors(query: str) -> None:
    with pytest.raises(ParserError):
        parse(tokenize(f"u64 f() {{ return {query}; }}"))


def test_native_array_length(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None
    source = ROOT / "examples" / "array_length.my"
    assembly = tmp_path / "length.s"
    executable = tmp_path / "length.exe"
    subprocess.run(
        [sys.executable, "-m", "compiler", source, "-o", assembly],
        cwd=ROOT, check=True, timeout=60,
    )
    subprocess.run(
        [clang, "-fuse-ld=lld", "-nostdlib", "-Wl,/entry:main",
         "-Wl,/subsystem:console", assembly, "-o", executable],
        check=True, timeout=60,
    )
    assert subprocess.run([executable], timeout=10).returncode == 42
