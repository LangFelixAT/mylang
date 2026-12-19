"""Transparent type aliases have declaration-site scope and canonical ABI types."""

from pathlib import Path
import subprocess

import pytest

from compiler.driver import build, check_units
from compiler.lexer import tokenize
from compiler.parser import parse, ParserError
from compiler.semantic import analyze, SemanticError
from compiler.codegen import generate


def compile_unit(source):
    program = parse(tokenize(source))
    return generate(program, analyze(program, require_main=False))


@pytest.mark.parametrize(
    "source, message",
    [
        ("alias A = B; alias B = *A;", "cyclic alias"),
        ("alias A = [2]A;", "cyclic alias"),
        ("alias A = Unknown;", "Unknown"),
        ("alias A = [_]i8;", "inferred array length"),
        ("alias A = i8; alias A = u8;", "duplicate type"),
        ("alias A = i8; struct A { u8 b; }", "duplicate type"),
        ("alias A = [sizeof<A>()]i8;", "cyclic alias"),
        ("alias P = *const u8; i64 f(P p) { *p = 1; return 0; }", "const"),
    ],
)
def test_bad_alias(source, message):
    with pytest.raises(SemanticError, match=message):
        compile_unit(source)


def test_bad_syntax():
    with pytest.raises(ParserError):
        compile_unit("alias Name i64;")


def test_no_abi_or_instruction_changes():
    direct = "struct S { i64 a; } i64 f(S s) { return s.a; }"
    aliased = (
        "alias Box = S; alias V = i64; struct S { V a; } V f(Box s) { return s.a; }"
    )
    assert compile_unit(direct) == compile_unit(aliased)


def test_native_aliases(tmp_path):
    exe = tmp_path / "answer.exe"
    src = Path(__file__).parents[1] / "examples" / "aliases.my"
    build(check_units([src], library=False), exe, [], [])
    assert subprocess.run([exe], timeout=10).returncode == 42


def test_cross_unit_alias(tmp_path):
    a, b = tmp_path / "a.my", tmp_path / "b.my"
    a.write_text('alias V = i64; extern "mylang" V f(V x); V main(){ return f(42); }')
    b.write_text('export "mylang" i64 f(i64 x){ return x; }')
    exe = tmp_path / "pair.exe"
    build(check_units([a, b], library=False), exe, [], [])
    assert subprocess.run([exe], timeout=10).returncode == 42
