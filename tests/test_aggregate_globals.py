from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from compiler.codegen import generate
from compiler.constants import ArrayConstant, StructConstant, constant_bytes
from compiler.lexer import tokenize
from compiler.parser import parse
from compiler.semantic import SemanticError, analyze


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_builds_recursive_aggregate_constants_in_layout_order() -> None:
    program = parse(
        tokenize(
            """struct Inner {
    u8 tag;
    i16 value;
}

struct Outer {
    u8 kind;
    [2]Inner items;
    bool ready;
}

Outer state = Outer {
    ready: true,
    items: [
        Inner { value: 0x1234, tag: 1 },
        Inner { tag: 2, value: 0 }
    ],
    kind: 0xaa
};

[3]u16 repeated = [20 + 22; 3];
i64 main() { return 42; }
"""
        )
    )

    analysis = analyze(program)
    state = analysis.global_constant("state")
    repeated = analysis.global_constant("repeated")

    assert isinstance(state, StructConstant)
    assert [field.name for field in state.fields] == ["kind", "items", "ready"]
    assert isinstance(state.fields[1].value, ArrayConstant)
    assert constant_bytes(state, analysis) == bytes(
        [0xAA, 0, 1, 0, 0x34, 0x12, 2, 0, 0, 0, 1, 0]
    )
    assert isinstance(repeated, ArrayConstant)
    assert constant_bytes(repeated, analysis) == bytes([42, 0, 42, 0, 42, 0])


def test_aggregate_constant_bytes_drive_data_and_bss_emission() -> None:
    program = parse(
        tokenize(
            """struct Padded {
    u8 tag;
    i64 value;
    bool ready;
}

Padded initialized = Padded { tag: 1, value: 42, ready: true };
[4]u16 zeroes = [0; 4];
[0]u64 empty = [];
i64 main() { return 42; }
"""
        )
    )

    assembly = generate(program)

    assert (
        """.data
.p2align 3
initialized:
.byte 1, 0, 0, 0, 0, 0, 0, 0, 42, 0, 0, 0, 0, 0, 0, 0
.byte 1, 0, 0, 0, 0, 0, 0, 0
.bss
.p2align 1
zeroes:
.zero 8
.p2align 3
empty:
.zero 0
"""
        in assembly
    )


@pytest.mark.parametrize(
    ("declaration", "message"),
    [
        (
            "[2]u64 values = [1, runtime_value()];",
            "function calls are not allowed in a constant expression",
        ),
        (
            """struct Holder { *u64 pointer; }
*u64 source = from_address<*u64>(0);
Holder holder = Holder { pointer: source };""",
            "variable references are not allowed in a constant expression",
        ),
        (
            "[0]i64 values = [1 / 0; 0];",
            "division by zero would trap during constant evaluation",
        ),
    ],
)
def test_rejects_runtime_or_trapping_aggregate_initializers(
    declaration: str,
    message: str,
) -> None:
    program = parse(
        tokenize(
            f"""u64 runtime_value() {{ return 42; }}
{declaration}
i64 main() {{ return 42; }}
"""
        )
    )

    with pytest.raises(SemanticError) as error:
        analyze(program)

    assert message in str(error.value)


def test_generated_aggregate_globals_program_returns_expected_result(
    tmp_path: Path,
) -> None:
    clang = shutil.which("clang")
    assert clang is not None, "Clang must be installed to run this integration test"

    source = (PROJECT_ROOT / "examples" / "aggregate_globals.my").read_text(
        encoding="utf-8"
    )
    program = parse(tokenize(source))
    analysis = analyze(program)
    assembly_path = tmp_path / "aggregate_globals.s"
    executable_path = tmp_path / "aggregate_globals.exe"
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
