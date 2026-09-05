"""Storage qualification, permission boundaries, and hosted read-only data."""

from pathlib import Path
import shutil
import struct
import subprocess
import sys

import pytest

from compiler.ast import ConstTypeSyntax, PointerTypeSyntax, Program
from compiler.codegen import generate
from compiler.lexer import tokenize
from compiler.parser import ParserError, parse
from compiler.semantic import Analysis, SemanticError, analyze
from compiler.tokens import TokenKind
from compiler.types import I64, ConstType, PointerType, format_type

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def checked(source: str) -> tuple[Program, Analysis]:
    program = parse(tokenize(source))
    return program, analyze(program)


def test_const_syntax_and_place_value_distinction() -> None:
    program, analysis = checked(
        "i64 main() { const i64 x = 42; *const i64 p = &x; return *p; }"
    )
    declaration, pointer, returned = program.functions[0].body.statements
    assert tokenize("const constant")[0].kind is TokenKind.CONST
    assert tokenize("const constant")[1].kind is TokenKind.IDENTIFIER
    assert isinstance(declaration.type_syntax, ConstTypeSyntax)
    assert isinstance(pointer.type_syntax, PointerTypeSyntax)
    assert analysis.type_of(pointer.initializer) == PointerType(ConstType(I64))
    assert analysis.place_type(returned.expression) == ConstType(I64)
    assert analysis.type_of(returned.expression) == I64


@pytest.mark.parametrize(("spelling", "canonical"), [
    ("const const i64", "const i64"),
    ("[2]const i64", "const [2]i64"),
    ("[2][3]const i64", "const [2][3]i64"),
    ("*[2]const i64", "*const [2]i64"),
    ("const *i64", "const *i64"),
    ("[2]*const i64", "[2]*const i64"),
])
def test_const_type_normalization(spelling: str, canonical: str) -> None:
    program, analysis = checked(
        f'extern "mylang" {spelling} data; i64 main() {{ return 42; }}'
    )
    type_ = analysis.resolve(program.globals[0].type_syntax)
    assert format_type(type_) == canonical
    assert analysis.size_of(type_) >= 8


@pytest.mark.parametrize("body", [
    "const i8 x = -1; i8 y = x; y = 42; return widen<i64>(y);",
    "const bool b = true; if (b) { return 42; } return 0;",
    "i64 x = 0; const *i64 p = &x; *p = 42; return x;",
    "i64 x = 42; *const i64 p = &x; p = &x; return *p;",
    "i64 x = 42; *i64 p = &x; *const *i64 q = &p; **q = 42; return x;",
    "i64 x = 42; *const i64 p = &x; if (p == &x && &x == p) { return *p; } return 0;",
    "const [2]i64 a = [20, 22]; [2]i64 b = a; b[0] = 42; return b[0];",
    "const [2][2]i64 a = [[1, 2], [42, 4]]; *const i64 p = &a[1][0]; return *p;",
    "const i64 x = 42; *const u8 bytes = ptrcast<*const u8>(&x); return widen<i64>(*bytes);",
    "i64 x = 42; *const u8 bytes = ptrcast<*const u8>(&x); return widen<i64>(*bytes);",
    "i64 x = 42; *const i64 view = &x; *i64 raw = from_address<*i64>(to_address(view)); return *raw;",
    "const i64 x = 42; return volatile_load(&x);",
    "const i64 x = 42; return atomic_load(&x, acquire);",
    "const [0]u8 a = [0; 0]; return bitcast<i64>(sizeof<const [0]u8>()) + 42;",
])
def test_const_values_compile(body: str) -> None:
    program, analysis = checked(f"i64 main() {{ {body} }}")
    assert "main:" in generate(program, analysis)


@pytest.mark.parametrize("source", [
    "i64 f(const i64 x) { return x; } i64 main() { return f(42); }",
    "*const i64 f(*i64 p) { return p; } i64 main() { i64 x = 42; return *f(&x); }",
    "struct S { const i64 x; i64 y; } i64 main() { S s = S { x: 42, y: 0 }; S t = s; t.y = 1; return t.x; }",
    "struct S { i64 x; } S f(const S s) { return s; } i64 main() { const S s = S { x: 42 }; S t = f(s); t.x = 42; return t.x; }",
    "struct S { *i64 p; } i64 main() { i64 x = 0; const S s = S { p: &x }; *s.p = 42; return x; }",
    "struct S { *const i64 p; } i64 main() { i64 x = 42; S s = S { p: &x }; return *s.p; }",
    'extern "win64" i64 f(const i64 x, *const i64 p); i64 main() { const i64 x = 42; return f(x, &x); }',
    'extern "mylang" const i64 x; const *const i64 p = &x; i64 main() { return *p; }',
    "struct S { const i64 x; } const S s = S { x: 42 }; i64 main() { return s.x; }",
])
def test_const_parameters_fields_and_linkage_compile(source: str) -> None:
    program, analysis = checked(source)
    generate(program, analysis)


@pytest.mark.parametrize("body", [
    "const i64 x = 0; x = 42;",
    "const i64 x = 0; *(&x) = 42;",
    "const i64 x = 0; *const i64 p = &x; p[0] = 42;",
    "const [2]i64 a = [0; 2]; a[1] = 42;",
    "[2]const i64 a = [0; 2]; a = [42; 2];",
    "const [2][2]i64 a = [[0; 2]; 2]; a[0][1] = 42;",
    "i64 x = 0; const *i64 p = &x; p = &x;",
    "const i64 x = 0; volatile_store(&x, 42);",
    "const i64 x = 0; atomic_store(&x, 42, release);",
    "const i64 x = 0; atomic_exchange(&x, 42, seq_cst);",
    "const i64 x = 0; atomic_compare_exchange(&x, 0, 42, seq_cst, acquire);",
    *[f"const i64 x = 0; atomic_fetch_{op}(&x, 42, relaxed);" for op in ("add", "sub", "and", "or", "xor")],
])
def test_every_write_route_rejects_const(body: str) -> None:
    with pytest.raises(SemanticError, match="cannot modify const storage"):
        checked(f"i64 main() {{ {body} return 42; }}")


@pytest.mark.parametrize("source", [
    "i64 f(const i64 x) { x = 42; return x; } i64 main() { return f(0); }",
    "struct S { i64 x; } i64 main() { const S s = S { x: 0 }; s.x = 42; return 42; }",
    "struct S { const i64 x; } i64 main() { S s = S { x: 0 }; s.x = 42; return 42; }",
    "struct S { const i64 x; } i64 main() { S s = S { x: 0 }; s = S { x: 42 }; return 42; }",
    "struct S { const i64 x; } i64 main() { [1]S a = [S { x: 0 }]; a = [S { x: 42 }]; return 42; }",
    "struct S { [2]i64 a; } i64 main() { const S s = S { a: [0; 2] }; s.a[0] = 42; return 42; }",
    "struct S { i64 x; } i64 main() { const [1]S a = [S { x: 0 }]; a[0].x = 42; return 42; }",
    'extern "mylang" const i64 x; i64 main() { x = 42; return 42; }',
])
def test_const_subobjects_and_parameters_reject_writes(source: str) -> None:
    with pytest.raises(SemanticError, match="cannot modify const storage"):
        checked(source)


@pytest.mark.parametrize("body", [
    "const i64 x = 42; *i64 p = &x;",
    "const [2]i64 a = [0; 2]; *i64 p = &a[0];",
    "i64 x = 42; *i64 p = &x; **const i64 q = &p;",
    "i64 x = 42; *i64 p = &x; *const *const i64 q = &p;",
    "const i64 x = 42; *i64 p = ptrcast<*i64>(&x);",
    "i64 x = 42; *i64 p = &x; **const i64 q = ptrcast<**const i64>(&p);",
    "const i64 x = 42; [1]*i64 a = [&x];",
    "const i64 x = 42; i64 y = 0; *i64 p = &y; p = &x;",
    "const i64 x = 42; i64 y = 0; *i64 p = &y; volatile_store(&p, &x);",
    "const i64 x = 42; i64 y = 0; *i64 p = &y; atomic_store(&p, &x, relaxed);",
])
def test_permission_increases_are_rejected(body: str) -> None:
    with pytest.raises(SemanticError):
        checked(f"i64 main() {{ {body} return 42; }}")


@pytest.mark.parametrize("source", [
    "i64 f(*i64 p) { return *p; } i64 main() { const i64 x = 42; return f(&x); }",
    "*i64 f(*const i64 p) { return p; } i64 main() { return 42; }",
    "struct S { const i64 x; } i64 main() { S s = S { x: 42 }; *u8 p = ptrcast<*u8>(&s); return 42; }",
    "struct S { *const i64 p; } i64 main() { const i64 x = 42; S s = S { p: &x }; *u8 p = ptrcast<*u8>(&s); return 42; }",
    "const i64 f() { return 42; } i64 main() { return 42; }",
    'struct S { i64 x; } extern "win64" i64 f(const S s); i64 main() { return 42; }',
    "const i64 x = 42; const i64 y = x; i64 main() { return y; }",
    "const Missing x = 42; i64 main() { return 42; }",
])
def test_invalid_const_boundaries_report_semantic_errors(source: str) -> None:
    with pytest.raises(SemanticError):
        checked(source)


@pytest.mark.parametrize("source", [
    "const", "i64 main() { const", "i64 main() { *const",
    "i64 f(const", "struct S { const", 'extern "mylang" const',
    "i64 main() { const i64 x =",
])
def test_truncated_const_declarations_report_parser_errors(source: str) -> None:
    with pytest.raises(ParserError):
        parse(tokenize(source))


def test_const_globals_use_readonly_section_even_with_zeros_and_relocations() -> None:
    program, analysis = checked("""
        const i64 answer = 42;
        const [2]u8 zeros = [0; 2];
        const *const i64 pointer = &answer;
        *const i64 view = &answer;
        i64 empty = 0;
        i64 main() { return *pointer; }
    """)
    assembly = generate(program, analysis)
    readonly, writable = assembly.split(".data\n")
    assert '.section .rdata,"dr"' in readonly
    assert "answer:\n.quad 42" in readonly
    assert "zeros:\n.zero 2" in readonly
    assert "pointer:\n.quad answer" in readonly
    assert "view:\n.quad answer" in writable
    assert ".bss\n.p2align 3\nempty:\n.zero 8" in writable


def section_headers(data: bytes, coff_offset: int = 0) -> dict[bytes, tuple]:
    count = struct.unpack_from("<H", data, coff_offset + 2)[0]
    optional_size = struct.unpack_from("<H", data, coff_offset + 16)[0]
    start = coff_offset + 20 + optional_size
    headers = [
        struct.unpack_from("<8sIIIIIIHHI", data, start + index * 40)
        for index in range(count)
    ]
    return {header[0].rstrip(b"\0"): header for header in headers}


def test_const_native_program_links_readonly_data_and_returns_42(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"
    objects = []
    for stem, options in (("const_library", ["--library"]), ("const_foundation", [])):
        assembly = tmp_path / f"{stem}.s"
        object_path = tmp_path / f"{stem}.obj"
        source = PROJECT_ROOT / "tests" / "programs" / f"{stem}.my"
        for command in (
            [sys.executable, "-m", "compiler", str(source), *options, "-o", str(assembly)],
            [clang, "-c", str(assembly), "-o", str(object_path)],
        ):
            result = subprocess.run(
                command, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=60
            )
            assert result.returncode == 0, result.stderr
        objects.append(object_path)
    readonly = section_headers(objects[0].read_bytes())[b".rdata"]
    assert readonly[-1] & 0x40000000  # IMAGE_SCN_MEM_READ
    assert not readonly[-1] & 0x80000000  # IMAGE_SCN_MEM_WRITE
    assert readonly[7] > 0  # Symbolic addresses still carry relocations.
    executable = tmp_path / "const_foundation.exe"
    result = subprocess.run(
        [clang, "-fuse-ld=lld", "-nostdlib", "-Wl,/entry:main",
         "-Wl,/subsystem:console", *map(str, objects), "-o", str(executable)],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    image = executable.read_bytes()
    pe_offset = struct.unpack_from("<I", image, 0x3C)[0]
    readonly = section_headers(image, pe_offset + 4)[b".rdata"]
    assert readonly[-1] & 0x40000000
    assert not readonly[-1] & 0x80000000
    result = subprocess.run([str(executable)], capture_output=True, timeout=10)
    assert result.returncode == 42, result.stderr
