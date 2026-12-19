"""Checked slice access, descriptor snapshots, bounds and optimized IR effects."""

from pathlib import Path
import subprocess

import pytest

from compiler.codegen import generate
from compiler.driver import build, check_units
from compiler.ir import emit_ir
from compiler.lexer import tokenize
from compiler.parser import parse
from compiler.semantic import analyze


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "slices.my"
ILLEGAL_INSTRUCTION = 0xC000001D

ORDER = """
i64 trace = 0;
[3]i64 values = [20, 22, 100];

slice<i64> source() { trace = trace * 10 + 1; return view(values); }
u64 start() { trace = trace * 10 + 2; return 0; }
u64 count() { trace = trace * 10 + 3; return 2; }
u64 index() { trace = trace * 10 + 4; return 1; }

u64 replace(*slice<i64> descriptor) {
    *descriptor = view(values, 2, 1);
    return 0;
}
i64 first(slice<i64> items, u64 unused) { return items[0]; }

i64 main() {
    i64 right = view(source(), start(), count())[index()];
    if (trace != 1234) { return 1; }
    u64 ignored = len(source());
    if (trace != 12341) { return 2; }
    slice<i64> a = view(values);
    i64 left = a[replace(&a)];
    if (left != 20 || a[0] != 100) { return 3; }
    a = view(values);
    slice<i64> b = view(a, replace(&a), 1);
    if (b[0] != 20 || a[0] != 100) { return 4; }
    a = view(values);
    if (first(a, replace(&a)) != 20 || a[0] != 100) { return 5; }
    view(values)[0] = 19;
    const slice<i64> current = view(values);
    current[0] = current[0] + 1;
    return values[0] + right;
}
"""

INVALID = {
    "empty-index": "i64 ignored = view(items, 2, 0)[0];",
    "past-end-write": "items[2] = 10;",
    "past-end-read": "i64 ignored = items[2];",
    "huge-index": "i64 ignored = items[18446744073709551615];",
    "start-overflow": "u64 ignored = len(view(items, 18446744073709551615, 2));",
    "count-overflow": "u64 ignored = len(view(items, 1, 18446744073709551615));",
    "dynamic-array": "u64 start = 2; u64 ignored = len(view(data, start, 1));",
}


def invalid_source(case):
    return (
        """
        i64 main() {
            [2]i64 data = [1, 2];
            slice<i64> items = view(data);
    """
        + INVALID[case]
        + " return 0; }"
    )


def run_native(tmp_path, text, level):
    source = tmp_path / "slices.my"
    source.write_text(text, encoding="utf-8")
    output = tmp_path / "slices.exe"
    build(check_units([source], library=False), output, [], [], optimize=level)
    return subprocess.run([output], timeout=10).returncode & 0xFFFFFFFF


@pytest.mark.parametrize("level", [0, 1])
def test_native_example(tmp_path, level):
    assert run_native(tmp_path, EXAMPLE.read_text(encoding="utf-8"), level) == 42


@pytest.mark.parametrize("level", [0, 1])
def test_native_order(tmp_path, level):
    assert run_native(tmp_path, ORDER, level) == 42


@pytest.mark.parametrize("level", [0, 1])
@pytest.mark.parametrize("case", INVALID)
def test_native_checked_trap(tmp_path, level, case):
    assert run_native(tmp_path, invalid_source(case), level) == ILLEGAL_INSTRUCTION


@pytest.mark.parametrize("level", [0, 1])
def test_runtime_length_and_evaluation_order(level):
    p = parse(tokenize(ORDER))
    analysis = analyze(p)
    ir = emit_ir(p, analysis, optimize=level)
    assert "slice.len(call @source()" in ir
    assert "slice.index(slice.view(" in ir
    assembly = generate(p, analysis, optimize=level).split("\nmain:\n")[1]
    calls = [
        line.strip()
        for line in assembly.splitlines()
        if line.strip().startswith("call ")
    ]
    assert calls[:5] == [
        "call source",
        "call start",
        "call count",
        "call index",
        "call source",
    ]
    assert calls.count("call replace") == 3
    assert calls.count("call source") == 2


@pytest.mark.parametrize("level", [0, 1])
@pytest.mark.parametrize("case", INVALID)
def test_dynamic_checks_survive_unused_results(case, level):
    p = parse(tokenize(invalid_source(case)))
    asm = generate(p, optimize=level)
    assert "ud2" in asm
    if "len(" in INVALID[case]:
        assert "cmp rcx, rdx" in asm
        assert "sub rdx, rcx" in asm
        assert "cmp rax, rdx" in asm
        assert asm.count("ja .Lview_trap") == 2
    else:
        assert "jae .Lslice_trap" in asm
    assert "mul rcx" in asm
    assert "jc .L" in asm


AGGREGATES = """
struct Pair { i64 first; i64 second; }

i64 change_pair(*Pair p) { (*p).first = 100; return 0; }
i64 change_array(*[2]i64 a) { (*a)[0] = 100; return 0; }
i64 first_pair(Pair p, i64 other) { return p.first; }
i64 first_array([2]i64 a, i64 other) { return a[0]; }

i64 main() {
    Pair p = Pair { first: 20, second: 0 };
    [2]i64 a = [22, 0];
    i64 left = first_pair(p, change_pair(&p));
    i64 right = first_array(a, change_array(&a));
    if (p.first != 100 || a[0] != 100) { return 1; }
    return left + right;
}
"""


@pytest.mark.parametrize("level", [0, 1])
def test_native_aggregate_argument_snapshot(tmp_path, level):
    assert run_native(tmp_path, AGGREGATES, level) == 42


@pytest.mark.parametrize("level", [0, 1])
def test_snapshot_order(level):
    assembly = generate(parse(tokenize(AGGREGATES)), optimize=level).split("\nmain:\n")[
        1
    ]
    # The first argument is copied to a fresh stack slot ahead of the mutation.
    for name in ("pair", "array"):
        before, assembly = assembly.split(f"call change_{name}", maxsplit=1)
        assert "mov qword ptr [rcx + 8], r10" in before
        assert f"call first_{name}" in assembly
