# Typed control flow and optimization

The [diamond example](../benchmarks/diamond.my) asks a small question. If a call
has a side effect but both branches produce the same number, which work can
the optimizer remove?

Run these commands from the repository root. They write text and require
only Python 3.12 or later.

```powershell
python -m compiler benchmarks/diamond.my --emit-ir -O0 -o build/before.ir
python -m compiler benchmarks/diamond.my --emit-ir -O1 -o build/after.ir
```

In `scaled`, one arm sets `scale` to `6 * 7` and the other to `21 + 21`.
Both resolve to 42. The conditional call to `observe` increments a global
and must execute once. Here is the optimized function.

```text
fn @scaled(%value.0:i64) -> i64 {
bb0:
  branch call @observe(%value.0:i64):bool -> bb1, bb2
bb1:
  jump bb3
bb2:
  jump bb3
bb3:
  return multiply(%value.0:i64, 42:i64):i64
}
```

The two local writes, the unused multiplication and the second conditional
have disappeared. The first conditional still routes through two empty arms.
The current passes stop short of replacing an effectful branch with an
unconditional evaluation.

## Reading the graph

[Lowering](../compiler/ir.py) builds one control-flow graph per function
definition. Each graph starts at `bb0`. A branch lists the true successor
first, then the false one. A jump has one successor. A return has none.
After a return, break or continue, lowering starts a fresh block so lexical
fallthrough cannot add an edge to the closed block. Structurally unreachable
blocks are removed at either level. Block IDs can have gaps.

- A local slot such as `%value.0:i64` has a lexical identity and a resolved
  type. Shadowing creates a new slot. Assignment can redefine a slot, so
  this representation does not require SSA or phi instructions.
- `init` and `set` define slots. `store` writes to a place such as a global,
  field or indexed element. Atomic and volatile stores, fences and evaluated
  expressions stay ordered within a block.
- Operands are typed expression trees. Evaluation order, including short
  circuit behavior, remains part of each operation. Nested calls and memory
  accesses therefore matter even if a statement's result is unused.
  The type-only operand of `len(array)` is absent from the runtime tree.
  `slice.len` evaluates its descriptor at runtime. Checked `slice.view` and
  `slice.index` retain their source, bounds and potential traps.
- A `for` loop with an update sends `continue` to that update before the
  condition. A `while` loop sends it directly to the condition. A `break`
  edge exits the innermost loop.
- The printed graph is for inspection. It omits static data images, source
  locations and parts of the original syntax. It cannot be reassembled.

## Optimization boundary

By default, `-O0` keeps the reference syntax-tree backend. Its IR dump
shows the corresponding unoptimized control flow. At `-O1`, both the
dump and [x86-64 backend](../compiler/codegen.py) use the optimized graph.
The backend translates graph edges to branches and reuses the established
expression, calling convention and memory selectors.

The [optimizer](../compiler/ir_opt.py) applies four transformations.

1. Propagate known values through reachable edges. A merge keeps a value
   only if incoming paths agree. Loop back edges can invalidate early facts.
   Branches are removed only after the worklist converges.
2. Fold scalar expressions using the same fixed-width rules as compile-time
   constants. A known short-circuit result can skip its right operand.
   Failed constant evaluation leaves the runtime expression intact.
3. Compute backward liveness and remove unused direct scalar definitions
   only when their expressions are safe to discard. Calls, pointer loads,
   array indexing, volatile and atomic operations, and potentially trapping
   division or remainder are retained. The analysis excludes globals,
   aggregates, pointers and address-taken locals from scalar promotion.
4. Merge straight-line chains where the successor has a single incoming edge.

The optimizer works within one function. It does not inline calls, infer
purity of callees or perform interprocedural alias analysis.

## Reproduce the static benchmark

```powershell
python benchmarks/ir_counts.py
python benchmarks/ir_counts.py --repeat 25 benchmarks/diamond.my examples/julia/julia.my
```

The [runner](../benchmarks/ir_counts.py) parses and checks each source once.
It lowers each function at both levels and prints JSON. It never invokes an
assembler or linker and never runs a MyLang program. Optional repetitions
alternate level order after warmup and report median Python lowering time
in microseconds, excluding parsing, type checking and counting.

The table reports static counts for the default inputs, from `-O0` to `-O1`.
Operations include branches and returns. Unconditional jumps are represented
by graph edges alone. Value nodes include leaves and nested operands, with
each folded subtree counted as one immediate.

| Source | Blocks | Branches | Operations | Value nodes |
| --- | ---: | ---: | ---: | ---: |
| Diamond | 12 → 8 | 3 → 2 | 14 → 8 | 33 → 19 |
| Ordinary control flow | 14 → 13 | 4 → 4 | 15 → 15 | 26 → 26 |
| Array length | 20 → 11 | 5 → 3 | 22 → 18 | 67 → 45 |
| Atomic access | 5 → 4 | 1 → 1 | 28 → 28 | 103 → 103 |
| Julia | 25 → 19 | 6 → 6 | 29 → 29 | 117 → 111 |
| For-loop foundation | 182 → 114 | 49 → 42 | 147 → 130 | 368 → 344 |

These counts describe compiler structure. They do not measure machine code
size, dynamic instruction counts or runtime speed. The atomic example keeps
all 28 operations. The diamond fixture deliberately favors propagation.
The [IR tests](../tests/test_ir.py) cover graph structure, width and scope,
retained effects, traps and separate native differential cases.
