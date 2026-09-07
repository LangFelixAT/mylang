"""Literal decoding, fixed types, inferred arrays, and native static storage."""

from pathlib import Path
import shutil
import struct
import subprocess
import sys

import pytest

from compiler.ast import CharacterLiteral, StringLiteral
from compiler.codegen import generate
from compiler.constants import constant_bytes
from compiler.lexer import LexerError, tokenize
from compiler.parser import ParserError, parse
from compiler.semantic import SemanticError, analyze
from compiler.tokens import TokenKind
from compiler.types import ArrayType, ConstType, U8, U32

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def checked(source: str, *, require_main: bool = True):
    program = parse(tokenize(source))
    return program, analyze(program, require_main=require_main)


@pytest.mark.parametrize(("source", "kind", "value"), [
    ('"Hello"', TokenKind.STRING, b"Hello"),
    ('"Hällo"', TokenKind.STRING, "Hällo".encode("utf-8")),
    ('"😀"', TokenKind.STRING, b"\xf0\x9f\x98\x80"),
    ('""', TokenKind.STRING, b""),
    ('b""', TokenKind.BYTE_STRING, b""),
    ('c""', TokenKind.C_STRING, b"\0"),
    ('c"ä"', TokenKind.C_STRING, b"\xc3\xa4\0"),
    (r'b"\xFF\x00A"', TokenKind.BYTE_STRING, b"\xff\0A"),
    (r'"\x41B"', TokenKind.STRING, b"AB"),
    (r'b"\xABC"', TokenKind.BYTE_STRING, b"\xabC"),
    (r'"\u{E4}\u{1F600}"', TokenKind.STRING, "ä😀".encode("utf-8")),
    (r'"\u{10FFFF}"', TokenKind.STRING, b"\xf4\x8f\xbf\xbf"),
    (r'"\0\n\r\t\\\"\'"', TokenKind.STRING, b"\0\n\r\t\\\"'"),
    ("'A'", TokenKind.CHARACTER, 65),
    ("'ä'", TokenKind.CHARACTER, 228),
    ("'😀'", TokenKind.CHARACTER, 0x1F600),
    (r"'\u{0}'", TokenKind.CHARACTER, 0),
    ("b'A'", TokenKind.BYTE_CHARACTER, 65),
    (r"b'\xFF'", TokenKind.BYTE_CHARACTER, 255),
    (r"b'\n'", TokenKind.BYTE_CHARACTER, 10),
    ('"// not a comment"', TokenKind.STRING, b"// not a comment"),
])
def test_decoded_tokens(source: str, kind: TokenKind, value: bytes | int) -> None:
    literal, eof = tokenize(source)
    assert (literal.kind, literal.lexeme, literal.value) == (kind, source, value)
    assert (literal.line, literal.column) == (1, 1)
    assert eof.kind is TokenKind.EOF
    assert eof.column == len(source) + 1


def test_prefixes_are_contextual_and_locations_follow_source_not_encoded_bytes() -> None:
    tokens = tokenize('b c bytes character cstr\n  "ä\\n" b\'A\'')
    assert all(token.kind is TokenKind.IDENTIFIER for token in tokens[:5])
    assert (tokens[5].line, tokens[5].column) == (2, 3)
    assert (tokens[6].line, tokens[6].column) == (2, 9)
    assert tokenize('"é"')[0].value != tokenize('"e\u0301"')[0].value


@pytest.mark.parametrize(("source", "message"), [
    ('"', "unterminated string"),
    ('b"', "unterminated string"),
    ('c"', "unterminated string"),
    ("'", "unterminated character"),
    ("b'", "unterminated character"),
    ('"abc\\', "unterminated string"),
    ('"abc\n"', "unterminated string"),
    ('"abc\r"', "unterminated string"),
    ("'\n'", "unterminated character"),
    (r'"\q"', "unknown escape"),
    (r'"\x"', "exactly two"),
    (r'"\xA"', "exactly two"),
    (r'"\xG1"', "exactly two"),
    (r'"\x80"', "must be ASCII"),
    (r"'\xFF'", "must be ASCII"),
    (r'"\u1234"', "requires"),
    (r'"\u{}"', "requires"),
    (r'"\u{G}"', "requires"),
    (r'"\u{123"', "requires"),
    (r'"\u{0000041}"', "one to six"),
    (r'"\u{110000}"', "invalid Unicode scalar"),
    (r'"\u{D800}"', "invalid Unicode scalar"),
    ("'\udfff'", "invalid Unicode scalar"),
    ('"\ud800"', "invalid Unicode scalar"),
    ('b"ä"', "ASCII"),
    ("b'ä'", "ASCII"),
    (r'b"\u{41}"', "Unicode escapes"),
    ("''", "exactly one"),
    ("'AB'", "exactly one"),
    ("'e\u0301'", "exactly one"),
    ("b''", "exactly one"),
    ("b'AB'", "exactly one"),
    (r"b'\xABC'", "exactly one"),
    (r'c"\0"', "embedded zero"),
    (r'c"\x00"', "embedded zero"),
    (r'c"\u{0}"', "embedded zero"),
    ('c"\x00"', "embedded zero"),
])
def test_invalid_literal_diagnostics(source: str, message: str) -> None:
    with pytest.raises(LexerError, match=message) as error:
        tokenize(source)
    assert str(error.value).startswith("1:1:")


@pytest.mark.parametrize("source", ['"unfinished', "'unfinished", 'b"unfinished', "b'unfinished", 'c"unfinished'])
def test_every_unterminated_prefix_is_rejected(source: str) -> None:
    for end in range(1 if source[0] in "\"'" else 2, len(source) + 1):
        with pytest.raises(LexerError):
            tokenize(source[:end])


@pytest.mark.parametrize(("literal", "length"), [
    ('"Hello"', 5), ('"Hällo"', 6), ('"😀"', 4),
    ('b"Hello"', 5), ('c"Hello"', 6), ('""', 0), ('c""', 1),
])
@pytest.mark.parametrize("qualification", ["", "const "])
def test_global_literal_values_and_inferred_lengths(
    literal: str, length: int, qualification: str,
) -> None:
    program, analysis = checked(
        f"{qualification}[_]u8 text = {literal};", require_main=False,
    )
    declaration = program.globals[0]
    expected = ArrayType(length, U8)
    assert analysis.resolve(declaration.type_syntax) == (
        ConstType(expected) if qualification else expected
    )
    assert isinstance(declaration.initializer, StringLiteral)
    assert analysis.place_type(declaration.initializer) == ConstType(expected)
    assert constant_bytes(analysis.global_constant("text"), analysis) == tokenize(literal)[0].value
    generate(program, analysis)


@pytest.mark.parametrize(("literal", "type_", "type_name", "value"), [
    ("'A'", U32, "u32", 65), ("'😀'", U32, "u32", 0x1F600),
    ("b'A'", U8, "u8", 65), (r"b'\xFF'", U8, "u8", 255),
])
def test_characters_are_fixed_type_constants(literal, type_, type_name, value) -> None:
    program, analysis = checked(
        f"constexpr {type_name} LETTER = {literal}; "
        f"{type_name} read() {{ return {literal}; }} i64 main() {{ return 42; }}"
    )
    expression = program.functions[0].body.statements[0].expression
    assert isinstance(expression, CharacterLiteral)
    assert analysis.type_of(expression) == type_
    assert analysis.named_constant("LETTER").value == value
    assert f"mov rax, {value}" in generate(program, analysis)


@pytest.mark.parametrize("body", [
    '[_]i64 a = [20, 22];',
    '[_]bool a = [true, false];',
    '[_]i64 a = [];',
    'constexpr u64 N = 3; [_]i64 a = [42; N + 1];',
    '[_][2]u8 a = ["ab", b"cd"];',
    '[_]const u8 a = "ab";',
    '[_]u8 a = ("ab"); a[0] = b\'c\';',
    '[_]u8 a = "";',
    '[_]u8 a = "ab"; { [_]u8 a = "c"; }',
    '*const u8 p = &"abc"[0];',
    '*const [3]u8 p = &"abc";',
    '*const [0]u8 p = &"";',
    'const [3]u8 a = "abc"; [3]u8 b = a;',
    'u8 x = "abc"[1];',
    "u32 x = 'A' + 1; u8 y = b'A' + 1;",
    "u32 x = -'A'; u8 y = ~b'A';",
    'constexpr bool YES = true || ("x"[1 + 1] == 0);',
    'constexpr u8 X = "abc"[1 + 1];',
    'constexpr u64 _ = 2; [_ + 0]u8 a = [0; _];',
])
def test_valid_literal_and_inference_uses_compile(body: str) -> None:
    program, analysis = checked(f"i64 main() {{ {body} return 42; }}")
    generate(program, analysis)


@pytest.mark.parametrize("body", [
    'i64 x = \'A\';', "u32 x = b'A';", "u8 x = 'A';",
    "u32 x = 'A' + b'A';",
    '[4]u8 a = "Hello";', '[6]u8 a = "Hello";',
    '[5]u8 a = c"Hello";', '[5]i8 a = "Hello";',
    '*const u8 p = "abc";', '*u8 p = &"abc"[0];',
    '*[3]u8 p = &"abc";',
    '"abc"[0] = b\'x\';', '"abc" = "def";',
    'volatile_store(&"abc"[0], b\'x\');',
    'atomic_store(&"abc"[0], b\'x\', relaxed);',
    '*const u8 p = &""[0];',
    'u8 x = "abc"[3];',
    'constexpr u8 X = "abc"[2 + 2];',
    '[_]u8 a = 42;',
    '[2]u8 a = "ab"; [_]u8 b = a;',
    '[_][_]u8 a = ["ab"];',
    '*[_]u8 p = from_address<*[2]u8>(0);',
    'u64 n = 2; [_]u8 a = [0; n];',
    '[_]u8 a = [a[0]];',
    '[_]u8 a = "ab"; [_]u8 a = "cd";',
    'constexpr [_]u8 a = "abc";',
    'u64 size = sizeof<[_]u8>();',
])
def test_invalid_literal_and_inference_uses_are_diagnosed(body: str) -> None:
    with pytest.raises(SemanticError):
        checked(f"i64 main() {{ {body} return 42; }}")


@pytest.mark.parametrize("source", [
    'struct S { [_]u8 a; }',
    'extern "mylang" [_]u8 a;',
    'extern "mylang" i64 f([_]u8 a);',
    '[_]u8 f() { return "ab"; }',
    'struct S { *[_]u8 a; }',
    'constexpr u64 N = sizeof<[_]u8>();',
])
def test_inference_is_not_allowed_in_type_contracts(source: str) -> None:
    with pytest.raises(SemanticError):
        checked(source, require_main=False)


@pytest.mark.parametrize("source", [
    'i64 main() { [_', 'i64 main() { [_]', 'i64 main() { [_]u8 a =',
    'i64 main() { [_]u8 a = "ab"', 'i64 main() { [2]u8 a = "a" "b"; }',
    'extern b"mylang" i64 f();', 'export c"mylang" i64 x = 0;',
    r'extern "my\x6cang" i64 f();',
])
def test_malformed_or_unsupported_literal_syntax(source: str) -> None:
    with pytest.raises(ParserError):
        parse(tokenize(source))


def test_literals_relocate_to_readonly_pooled_storage() -> None:
    program, analysis = checked("""
        *const u8 first = &"abc"[0];
        const *const u8 second = &b"abc"[1];
        u64 raw = to_address(&"abc"[2]);
        i64 main() { return widen<i64>(*first); }
    """)
    assembly = generate(program, analysis)
    assert len(analysis.literal_storage()) == 1
    symbol, data = analysis.literal_storage()[0]
    assert data == b"abc"
    assert assembly.count(f"{symbol}:") == 1
    assert f".quad {symbol} + 1" in assembly
    assert f".quad {symbol} + 2" in assembly
    readonly = assembly.split(".data\n")[0]
    assert '.section .rdata,"dr"' in readonly
    assert f"{symbol}:\n.byte 97, 98, 99" in readonly


def test_literal_length_error_reports_both_encoded_sizes() -> None:
    with pytest.raises(SemanticError) as error:
        checked('i64 main() { [5]u8 text = "Hällo"; return 42; }')
    assert "'[5]u8'" in str(error.value)
    assert "'[6]u8'" in str(error.value)


def test_literal_runtime_index_keeps_the_array_bounds_guard() -> None:
    program, analysis = checked(
        'u8 read(u64 index) { return "abc"[index]; } '
        'i64 main() { return widen<i64>(read(0)); }'
    )
    assembly = generate(program, analysis)
    assert "ud2" in assembly


def test_empty_literal_without_other_readonly_data_links_and_runs(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"
    program, analysis = checked(
        '*const [0]u8 empty() { return &""; } '
        'i64 main() { [0]u8 a = *empty(); return 42; }'
    )
    assembly = tmp_path / "empty_literal.s"
    assembly.write_text(generate(program, analysis), encoding="utf-8")
    executable = tmp_path / "empty_literal.exe"
    build = subprocess.run(
        [clang, "-fuse-ld=lld", "-nostdlib", "-Wl,/entry:main",
         "-Wl,/subsystem:console", str(assembly), "-o", str(executable)],
        capture_output=True, text=True, timeout=60,
    )
    assert build.returncode == 0, build.stderr
    result = subprocess.run([str(executable)], capture_output=True, timeout=10)
    assert result.returncode == 42, result.stderr


def section_header(data: bytes, name: bytes, coff_offset: int = 0) -> tuple:
    count = struct.unpack_from("<H", data, coff_offset + 2)[0]
    optional_size = struct.unpack_from("<H", data, coff_offset + 16)[0]
    start = coff_offset + 20 + optional_size
    for index in range(count):
        header = struct.unpack_from("<8sIIIIIIHHI", data, start + index * 40)
        if header[0].rstrip(b"\0") == name:
            return header
    raise AssertionError(f"missing section {name!r}")


def test_literal_foundation_links_readonly_storage_and_runs(tmp_path: Path) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"
    objects = []
    for stem, options in (("literal_library", ["--library"]), ("literal_foundation", [])):
        source = PROJECT_ROOT / "tests" / "programs" / f"{stem}.my"
        assembly = tmp_path / f"{stem}.s"
        obj = tmp_path / f"{stem}.obj"
        for command in (
            [sys.executable, "-m", "compiler", str(source), *options, "-o", str(assembly)],
            [clang, "-c", str(assembly), "-o", str(obj)],
        ):
            result = subprocess.run(
                command, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=60,
            )
            assert result.returncode == 0, result.stderr
        readonly = section_header(obj.read_bytes(), b".rdata")
        assert readonly[-1] & 0x40000000
        assert not readonly[-1] & 0x80000000
        objects.append(obj)
    # The exported const pointer is a relocation into its unit's literal storage.
    assert section_header(objects[0].read_bytes(), b".rdata")[7] > 0
    executable = tmp_path / "literal_foundation.exe"
    result = subprocess.run(
        [clang, "-fuse-ld=lld", "-nostdlib", "-Wl,/entry:main",
         "-Wl,/subsystem:console", *map(str, objects), "-o", str(executable)],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    image = executable.read_bytes()
    pe_offset = struct.unpack_from("<I", image, 0x3C)[0]
    readonly = section_header(image, b".rdata", pe_offset + 4)
    assert readonly[-1] & 0x40000000
    assert not readonly[-1] & 0x80000000
    result = subprocess.run([str(executable)], capture_output=True, timeout=10)
    assert result.returncode == 42, result.stderr
