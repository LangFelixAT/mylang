"""Compare typed IR size and optional lowering latency without assembling or linking."""

import argparse
import json
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from compiler.ast import Function  # noqa: E402
from compiler.ir import lower  # noqa: E402
from compiler.lexer import tokenize  # noqa: E402
from compiler.parser import parse  # noqa: E402
from compiler.semantic import analyze  # noqa: E402


DEFAULTS = [
    "benchmarks/diamond.my",
    "examples/ordinary_control_flow.my",
    "examples/array_length.my",
    "examples/atomic_access.my",
    "examples/julia/julia.my",
    "tests/programs/for_foundation.my",
]


def value_count(value, folded):
    """Count an immediate as one value, ignoring the subtree it replaced."""
    if id(value.source) in folded:
        return 1
    return 1 + sum(value_count(child, folded) for child in value.operands)


def size(graphs):
    blocks = [b for g in graphs for b in g.blocks.values()]
    ops = [op for block in blocks for op in block.body]
    return {
        "blocks": len(blocks),
        "branches": sum(len(b.successors) == 2 for b in blocks),
        "operations": len(ops),
        "value_nodes": sum(value_count(v, op.folded) for op in ops for v in op.roots),
    }


def compare(source, repeats=0):
    program = parse(tokenize(source))
    analysis = analyze(program, require_main=False)
    functions = [f for f in program.functions if isinstance(f, Function)]

    def build(level):
        return [lower(f, analysis, optimize=level) for f in functions]

    # The first measurement also warms Python's imports and caches.
    report = {f"O{level}": size(build(level)) for level in (0, 1)}
    if repeats:
        timings = [[], []]
        for n in range(repeats):
            for level in (0, 1) if n % 2 == 0 else (1, 0):
                start = time.perf_counter_ns()
                graphs = build(level)
                elapsed = time.perf_counter_ns() - start
                if size(graphs) != report[f"O{level}"]:
                    raise RuntimeError("IR size changed between runs")
                timings[level].append(elapsed)
                del graphs
        for level in (0, 1):
            report[f"O{level}"]["median_lowering_us"] = (
                statistics.median(timings[level]) / 1000
            )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "sources", nargs="*", help="MyLang source paths relative to the repository root"
    )
    parser.add_argument(
        "--repeat", type=int, default=0, help="Timed IR lowering repetitions per level"
    )
    args = parser.parse_args()
    if args.repeat < 0:
        parser.error("--repeat must be nonnegative")
    results = {}
    for name in args.sources or DEFAULTS:
        results[name] = compare(
            (ROOT / name).read_text(encoding="utf-8-sig"), args.repeat
        )
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
