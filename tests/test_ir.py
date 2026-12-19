"""IR legality, data flow, trap retention, and differential Win64 tests."""

from pathlib import Path
import subprocess

import pytest

from compiler.codegen import generate
from compiler.ir import emit_ir, lower
from compiler.lexer import tokenize
from compiler.parser import parse
from compiler.semantic import analyze


ROOT = Path(__file__).resolve().parents[1]


def program(source):
    return parse(tokenize(source))


def test_typed_graph_and_reference_stability():
    p = program("""
        i64 main() {
            i64 x = 20;
            i64 discard = x * 2;
            if (x + 1 == 21) { return x + 22; }
            return 0;
        }
    """)
    analysis = analyze(p)
    reference = generate(p, analysis)
    raw = emit_ir(p, analysis)
    assert "branch equal(add(%x.0:i64, 1:i64):i64, 21:i64):bool -> bb1, bb2" in raw
    assert "init %discard.1:i64" in raw
    assert emit_ir(p, analysis, optimize=1).splitlines()[2:] == [
        "bb0:",
        "  return 42:i64",
        "}",
    ]
    native = generate(p, analysis, optimize=1)
    assert "mov rax, 42" in native
    assert "rbp" not in native and "imul" not in native
    assert generate(p, analysis, optimize=0) == reference
    assert emit_ir(p, analysis) == raw
    with pytest.raises(ValueError):
        generate(p, analysis, optimize=2)


def test_diamond_and_loop_fixed_point():
    p = program("""
        i64 choose(bool flag) {
            i64 same = 4;
            i64 selected = 0;
            if (flag) { same = 20; selected = 1; }
            else { same = 20; selected = 2; }
            return selected + same;
        }
        i64 main() {
            i64 i = 0;
            while (i < 2) { i = i + 1; }
            return i + choose(false);
        }
    """)
    ir = emit_ir(p, optimize=1)
    assert "%same" not in ir
    assert "return add(%selected.2:i64, 20:i64):i64" in ir
    assert "branch less(%i.0:i64, 2:i64)" in ir
    analysis = analyze(p)
    for fn in p.functions:
        graph = lower(fn, analysis, optimize=1)
        for block in graph.blocks.values():
            assert all(i in graph.blocks for i in block.successors)
            if len(block.successors) == 2:
                assert block.body[-1].opcode == "branch"


def test_short_circuit_and_traps():
    p = program("""
        bool effect() {return true;}
        i64 main() {
            bool unused = false && effect();
            i64 trap = 1 / 0;
            [1]i64 a = [42];
            u64 i = 1;
            i64 checked = a[i];
            return 42;
        }
    """)
    native = generate(p, optimize=1)
    assert "call effect" not in native
    assert "idiv rcx" in native and "ud2" in native
    assert "divide(" in emit_ir(p, optimize=1)


def test_aliasing_and_effects_stay_observable():
    p = program("""
        i64 change(*i64 p) { *p = 40; return 0; }
        i64 main() {
            i64 v = 2;
            i64 ignore = change(&v);
            i64 read = volatile_load(&v);
            i64 old = atomic_fetch_add(&v, 2, relaxed);
            thread_fence(seq_cst);
            return v;
        }
    """)
    ir = emit_ir(p, optimize=1)
    assert "call @change" in ir and "volatileload" in ir
    assert "atomic.fetch.add.relaxed" in ir and "fence.thread.seq_cst" in ir
    assert "return %v.0:i64" in ir


def test_scalar_semantics_and_lexical_slots():
    p = program("""
        i64 main() {
            i8 narrow = 127;
            narrow = narrow + 1;
            i64 x = 42;
            { i64 x = x + 1; if (x != 43) {return 1;} }
            if (narrow != -128 || (-7 % 3) != -1) { return 2; }
            return x;
        }
    """)
    assert "return 42:i64" in emit_ir(p, optimize=1)
    assert "branch" not in emit_ir(p, optimize=1)


def test_dead_slots_do_not_remove_aggregate_call_temporaries():
    p = program("""
        [2]i64 make() { return [1,42]; }
        i64 main() { i64 ignore = make()[1]; return 42; }
    """)
    assert "call make" in generate(p, optimize=1)


@pytest.mark.parametrize(
    "filename",
    [
        "tests/programs/for_foundation.my",
        "examples/address_operations.my",
        "examples/aggregate_globals.my",
        "examples/aliases.my",
        "examples/array_length.my",
        "examples/arrays.my",
        "examples/assignment.my",
        "examples/atomic_access.my",
        "examples/bitcasts.my",
        "examples/bitwise_operations.my",
        "examples/callbacks.my",
        "examples/comparisons.my",
        "examples/complete_operators.my",
        "examples/constant_expressions.my",
        "examples/control_flow.my",
        "examples/eight_bit_integers.my",
        "examples/fixed_width_integers.my",
        "examples/foundations.my",
        "examples/functions.my",
        "examples/layout_queries.my",
        "examples/loop.my",
        "examples/nested_control_flow.my",
        "examples/ordinary_control_flow.my",
        "examples/parameters.my",
        "examples/pointer_global_initializers.my",
        "examples/pointers.my",
        "examples/return_42.my",
        "examples/scalar_globals.my",
        "examples/shift_operations.my",
        "examples/slices.my",
        "examples/states.my",
        "examples/structs.my",
        "examples/unsigned_integers.my",
        "examples/variables.my",
        "examples/volatile_access.my",
    ],
)
def test_native_equivalence(tmp_path, filename):
    p = program((ROOT / filename).read_text(encoding="utf-8"))
    results = []
    for level in (0, 1):
        source = tmp_path / f"program{level}.s"
        exe = source.with_suffix(".exe")
        source.write_text(generate(p, optimize=level), encoding="utf-8")
        subprocess.run(
            [
                "clang",
                "-fuse-ld=lld",
                "-nostdlib",
                "-Wl,/entry:main",
                "-Wl,/subsystem:console",
                source,
                "-o",
                exe,
            ],
            check=True,
        )
        results.append(subprocess.run([exe], timeout=10).returncode)
    assert results == [42, 42]
