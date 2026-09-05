"""Compile-time names, constant-sized types, scope, and native execution."""

from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from compiler.ast import ConstantDeclaration, NameExpression, Program
from compiler.codegen import generate
from compiler.lexer import tokenize
from compiler.parser import ParserError, parse
from compiler.semantic import Analysis, SemanticError, analyze
from compiler.tokens import TokenKind
from compiler.types import ArrayType, ConstType, U8

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def checked(source: str, *, require_main: bool = True) -> tuple[Program, Analysis]:
    program = parse(tokenize(source))
    return program, analyze(program, require_main=require_main)


def test_parses_compile_time_declarations_and_expression_counts() -> None:
    program = parse(tokenize("""
        constexpr u64 SIZE = 2 + 2;
        i64 main() {
            constexpr u64 COUNT = SIZE;
            [COUNT]u8 bytes = [0; COUNT];
            return 42;
        }
    """))
    assert tokenize("constexpr constexpr_value")[0].kind is TokenKind.CONSTEXPR
    assert tokenize("constexpr constexpr_value")[1].kind is TokenKind.IDENTIFIER
    assert isinstance(program.constants[0], ConstantDeclaration)
    constant, array, _ = program.functions[0].body.statements
    assert isinstance(constant, ConstantDeclaration)
    assert isinstance(array.type_syntax.length, NameExpression)
    assert isinstance(array.initializer.repeat_count, NameExpression)


@pytest.mark.parametrize(("type_name", "expression", "expected"), [
    ("i8", "127 + 1", -128),
    ("u8", "255 + 1", 0),
    ("i16", "-32768", -32768),
    ("u16", "65535", 65535),
    ("i32", "2147483647 + 1", -2147483648),
    ("u32", "4294967295 + 1", 0),
    ("i64", "-9223372036854775808", -9223372036854775808),
    ("u64", "18446744073709551615", 18446744073709551615),
    ("bool", "true && !false", True),
    ("bool", "false && (1 / 0 == 0)", False),
    ("bool", "true || (1 / 0 == 0)", True),
])
def test_constant_values_use_existing_scalar_semantics(
    type_name: str, expression: str, expected: int | bool,
) -> None:
    program, analysis = checked(
        f"constexpr {type_name} VALUE = {expression}; "
        f"{type_name} read() {{ return VALUE; }} i64 main() {{ return 42; }}"
    )
    assert analysis.named_constant("VALUE").value == expected
    assembly = generate(program, analysis)
    assert f"mov rax, {int(expected)}" in assembly
    assert "VALUE:" not in assembly
    assert ".data" not in assembly and ".rdata" not in assembly


def test_forward_dependencies_and_static_initializers() -> None:
    program, analysis = checked("""
        constexpr u64 SIZE = BASE * 2;
        const [SIZE]u8 bytes = [42; SIZE];
        constexpr u64 BASE = 2;
        constexpr bool YES = SIZE == 4;
        i64 main() { if (YES) { return widen<i64>(bytes[0]); } }
    """)
    assert analysis.resolve(program.globals[0].type_syntax) == ConstType(ArrayType(4, U8))
    assembly = generate(program, analysis)
    assert ".byte 42, 42, 42, 42" in assembly
    assert "SIZE:" not in assembly


@pytest.mark.parametrize("source", [
    "constexpr i64 X = 42; i64 main() { constexpr i64 X = X; return X; }",
    "constexpr u64 N = 2; i64 main() { constexpr u64 M = N + 1; [M]u8 a = [0; M]; return 42; }",
    "i64 main() { constexpr u64 N = sizeof<i64>(); constexpr u64 M = sizeof<[N]u8>(); [M]u8 a = [0; M]; return 42; }",
    "struct S { [N]u8 data; } constexpr u64 N = 2; i64 main() { return 42; }",
    "constexpr u64 SIZE = sizeof<S>(); struct S { [N]u8 a; } constexpr u64 N = 4; i64 main() { return 42; }",
    "constexpr u64 SIZE = sizeof<*Node>(); struct Node { *Node next; [SIZE]u8 a; } i64 main() { return 42; }",
    "constexpr u64 N = 2; [N]i64 f([N]i64 x) { return x; } i64 main() { [N]i64 a = f([20, 22]); return a[0] + a[1]; }",
    "i64 main() { [1 + 1]i64 a = [21; 1 + 1]; return a[0] + a[1]; }",
    "i64 main() { constexpr u64 N = 0; [N]u8 a = [0; N]; return 42; }",
    "i64 main() { constexpr bool FOREVER = true; while (FOREVER) { return 42; } }",
    "i64 main() { constexpr bool NO = false; if (NO) { return 0; } else { return 42; } }",
    "i64 main() { constexpr i64 X = 42; while (false) { constexpr i64 Y = X; } return X; }",
    "constexpr u64 ADDRESS = to_address(from_address<*u8>(42)); i64 main() { return bitcast<i64>(ADDRESS); }",
])
def test_constant_types_scopes_layouts_and_control_flow_compile(source: str) -> None:
    program, analysis = checked(source)
    generate(program, analysis)


def test_shadowing_caches_types_at_each_lexical_occurrence() -> None:
    program, analysis = checked("""
        constexpr u64 N = 2;
        i64 main() {
            [N]u8 a = [0; N];
            {
                constexpr u64 N = 3;
                [N]u8 b = [0; N];
            }
            [N]u8 c = [0; N];
            return 42;
        }
    """)
    a, block, c, _ = program.functions[0].body.statements
    _, b = block.body.statements
    assert analysis.resolve(a.type_syntax) == ArrayType(2, U8)
    assert analysis.resolve(b.type_syntax) == ArrayType(3, U8)
    assert analysis.resolve(c.type_syntax) == ArrayType(2, U8)
    generate(program, analysis)


def test_local_constant_allocates_no_stack_slot_or_runtime_initializer() -> None:
    program, analysis = checked(
        "i64 main() { constexpr i64 VALUE = 6 * 7; return VALUE; }"
    )
    plain, plain_analysis = checked("i64 main() { return 42; }")
    assert generate(program, analysis) == generate(plain, plain_analysis)


@pytest.mark.parametrize("source", [
    "constexpr i64 X = 1; constexpr i64 X = 2;",
    "constexpr i64 X = 1; i64 X = 2;",
    "constexpr i64 X = 1; i64 X() { return 2; }",
    'constexpr i64 X = 1; extern "mylang" i64 X;',
    "constexpr i64 X = X;",
    "constexpr i64 X = Y; constexpr i64 Y = X;",
    "constexpr u64 N = sizeof<S>(); struct S { [N]u8 a; }",
    "constexpr u64 N = sizeof<[N]u8>();",
    "struct S { [sizeof<S>()]u8 a; }",
    "constexpr i64 X = 1 / 0;",
    "constexpr i64 X = 1 % 0;",
    "constexpr u8 X = 256;",
    "constexpr bool X = 42;",
    "constexpr const i64 X = 42;",
    "constexpr *i64 X = from_address<*i64>(0);",
    "constexpr [1]i64 X = [42];",
    "struct S { i64 x; } constexpr S X = S { x: 42 };",
    "constexpr u64 N = MISSING;",
    "constexpr i64 N = 2; [N]u8 bytes = [0; 2];",
    "constexpr bool N = true; [N]u8 bytes = [0; 1];",
    "[1 / 0]u8 bytes = [0; 0];",
])
def test_invalid_top_level_constants_and_layouts_are_rejected(source: str) -> None:
    with pytest.raises(SemanticError):
        checked(source, require_main=False)


@pytest.mark.parametrize("body", [
    "constexpr i64 X = 42; X = 1;",
    "constexpr i64 X = 42; *i64 p = &X;",
    "constexpr i64 X = 42; *const i64 p = &X;",
    "constexpr i64 X = 1; constexpr i64 X = 2;",
    "i64 X = 1; constexpr i64 X = 2;",
    "constexpr i64 X = 1; i64 X = 2;",
    "constexpr i64 X = later; constexpr i64 later = 42;",
    "i64 x = 42; constexpr i64 X = x;",
    "const i64 x = 42; constexpr i64 X = x;",
    "u64 n = 2; [n]u8 bytes = [0; 2];",
    "const u64 n = 2; [n]u8 bytes = [0; 2];",
    "u64 n = 2; [2]u8 bytes = [0; n];",
    "constexpr i64 N = 2; [2]u8 bytes = [0; N];",
    "constexpr u64 N = 3; [2]u8 bytes = [0; N];",
    "constexpr u64 N = 2; [N]u8 bytes = [0; N]; u8 x = bytes[N];",
    "{ constexpr i64 X = 42; } i64 y = X;",
    "constexpr i64 X = 42; constexpr i64 Y = volatile_load(&X);",
    "constexpr i64 X = 42; constexpr i64 Y = atomic_load(&X, relaxed);",
    "constexpr u64 N = 2; { u64 N = 2; [N]u8 bytes = [0; 2]; }",
])
def test_invalid_local_constant_uses_are_rejected(body: str) -> None:
    with pytest.raises(SemanticError):
        checked(f"i64 main() {{ {body} return 42; }}")


@pytest.mark.parametrize("source", [
    "i64 f() { return 42; } i64 main() { constexpr i64 X = f(); return X; }",
    "i64 f() { return 42; } i64 main() { constexpr bool X = true || (f() == 42); return 42; }",
    "i64 f(i64 x) { constexpr i64 X = x; return X; } i64 main() { return f(42); }",
    "i64 x = 42; i64 main() { constexpr u64 X = to_address(&x); return 42; }",
    "constexpr bool NO = false; i64 f() { while (NO) { return 42; } } i64 main() { return 42; }",
])
def test_runtime_dependencies_and_missing_returns_are_rejected(source: str) -> None:
    with pytest.raises(SemanticError):
        checked(source)


@pytest.mark.parametrize("source", [
    "constexpr", "constexpr u64", "constexpr u64 N =", "constexpr u64 N = 1 +",
    "i64 main() { constexpr", "i64 main() { [N +",
    "i64 main() { [sizeof<[N",
    "i64 main() { [N]u8 a = [0; N +",
    'extern "mylang" constexpr u64 N;',
    'export "mylang" constexpr u64 N = 42;',
    "constexpr i64 f() { return 42; }",
])
def test_malformed_or_unsupported_constexpr_syntax_is_a_parser_error(source: str) -> None:
    with pytest.raises(ParserError):
        parse(tokenize(source))


def test_constexpr_only_library_has_no_symbols() -> None:
    program, analysis = checked("constexpr u64 VALUE = 42;", require_main=False)
    assembly = generate(program, analysis)
    assert "VALUE" not in assembly
    assert ".globl" not in assembly
    assert ".data" not in assembly and ".rdata" not in assembly


def test_constexpr_foundation_compiles_and_runs_as_native_code(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"
    source = PROJECT_ROOT / "tests" / "programs" / "constexpr_foundation.my"
    assembly = tmp_path / "constexpr_foundation.s"
    executable = tmp_path / "constexpr_foundation.exe"
    commands = [
        [sys.executable, "-m", "compiler", str(source), "-o", str(assembly)],
        [clang, "-fuse-ld=lld", "-nostdlib", "-Wl,/entry:main",
         "-Wl,/subsystem:console", str(assembly), "-o", str(executable)],
    ]
    for command in commands:
        result = subprocess.run(
            command, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=60,
        )
        assert result.returncode == 0, result.stderr
    text = assembly.read_text(encoding="utf-8")
    assert "SIZE:" not in text and "ANSWER:" not in text
    assert "initial:" in text and "pointer:" in text
    result = subprocess.run([str(executable)], capture_output=True, timeout=10)
    assert result.returncode == 42, result.stderr
