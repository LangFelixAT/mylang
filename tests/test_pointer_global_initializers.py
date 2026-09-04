from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from compiler.codegen import generate
from compiler.constants import (
    AddressConstant,
    ArrayConstant,
    StaticRelocation,
    StructConstant,
    constant_image,
)
from compiler.lexer import tokenize
from compiler.parser import parse
from compiler.semantic import SemanticError, analyze
from compiler.types import PointerType, U64


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_builds_symbolic_address_constants_and_nested_relocations() -> None:
    program = parse(
        tokenize(
            """struct Links {
    *u64 direct;
    [2]*u64 elements;
    u64 exposed_address;
}

u64 target = 42;
[3]u64 values = [10, 20, 30];
u64 absolute_number = to_address(from_address<*u64>(41)) + 1;
Links links = Links {
    direct: &target,
    elements: [&values[1], &values[2]],
    exposed_address: to_address(&values[0] + 2)
};
*u64 absolute_zero = from_address<*u64>(0);
i64 main() { return 42; }
"""
        )
    )

    analysis = analyze(program)
    links = analysis.global_constant("links")
    absolute_zero = analysis.global_constant("absolute_zero")
    absolute_number = analysis.global_constant("absolute_number")

    assert isinstance(links, StructConstant)
    assert isinstance(links.fields[0].value, AddressConstant)
    assert isinstance(links.fields[1].value, ArrayConstant)
    image = constant_image(links, analysis)
    assert image.data == bytes(32)
    assert image.relocations == (
        StaticRelocation(offset=0, symbol="target", addend=0),
        StaticRelocation(offset=8, symbol="values", addend=8),
        StaticRelocation(offset=16, symbol="values", addend=16),
        StaticRelocation(offset=24, symbol="values", addend=16),
    )
    assert absolute_zero == AddressConstant(PointerType(U64), None, 0)
    assert absolute_number.bits == 42
    assert constant_image(absolute_zero, analysis).relocations == ()


def test_emits_symbol_relocations_and_keeps_absolute_zero_in_bss() -> None:
    program = parse(
        tokenize(
            """struct Pair { u8 tag; *u64 pointer; }
u64 target = 0;
[2]u64 values = [0; 2];
*u64 direct = &target;
*u64 indexed = &values[1];
Pair pair = Pair { tag: 7, pointer: &values[0] };
*u64 zero = from_address<*u64>(0);
i64 main() { return 42; }
"""
        )
    )

    assembly = generate(program)

    assert "direct:\n.quad target" in assembly
    assert "indexed:\n.quad values + 8" in assembly
    assert "pair:\n.byte 7, 0, 0, 0, 0, 0, 0, 0\n.quad values" in assembly
    assert "zero:\n.zero 8" in assembly


@pytest.mark.parametrize(
    ("declaration", "message"),
    [
        (
            "*u64 first = &target; *u64 second = first;",
            "variable references are not allowed in a constant expression",
        ),
        (
            "*u64 invalid = &from_address<*u64>(0)[0];",
            "static address must be rooted in a global array or struct",
        ),
        (
            "*u64 invalid = &values[runtime_index()];",
            "function calls are not allowed in a constant expression",
        ),
        (
            "*u64 invalid = &values[1 + 1];",
            "array index 2 is outside the static array",
        ),
        (
            "bool invalid = &target == &target;",
            "pointer equality is not allowed in a constant expression",
        ),
        (
            "u64 invalid = to_address(&target) + 1;",
            "a symbolic address cannot be used by this scalar constant operation",
        ),
    ],
)
def test_rejects_runtime_dependent_pointer_initializers(
    declaration: str,
    message: str,
) -> None:
    program = parse(
        tokenize(
            f"""u64 target = 42;
[2]u64 values = [0; 2];
u64 runtime_index() {{ return 0; }}
{declaration}
i64 main() {{ return 42; }}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert message in str(error.value)


def test_generated_pointer_global_initializer_program_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "pointer_global_initializers.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "pointer_global_initializers.s"
    executable_path = tmp_path / "pointer_global_initializers.exe"
    assembly_path.write_text(generate(program, analysis), encoding="utf-8")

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


def test_formats_negative_symbol_addends() -> None:
    program = parse(
        tokenize(
            """[2]u64 values = [0; 2];
*u64 before_values = &values[0] - 1;
i64 main() { return 42; }
"""
        )
    )

    assert "before_values:\n.quad values - 8" in generate(program)
