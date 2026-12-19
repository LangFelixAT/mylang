# MyLang 1.0

MyLang is a small systems language with a Python compiler targeting Windows
x64. Follow a program from source through typed control flow to readable
assembly, or use LLVM to build a standalone console executable.

**Version 1.0.0** · The [acceptance ledger](V1.md) records the verified
Windows build and test results. The scope is hosted Windows
development. A freestanding target and a hobby operating system remain
long-term goals.

[Language reference](SPEC.md) · [Calling convention](ABI.md) ·
[Build guide](BUILD.md) · [Migration and compatibility](CHANGELOG.md)

## Afterglow

[Trace a ray through five mirrored spheres](examples/raytracer/README.md)
and follow one lighting function from source to x86-64 assembly.
The native program computes every pixel with fixed-point arithmetic.

[![Afterglow, rendered by MyLang](examples/raytracer/preview.png)](examples/raytracer/README.md)

## Read the compiler's output

Python 3.12 or later is enough to check source and inspect the generated
text. From the repository root, try the [diamond example](benchmarks/diamond.my).

```powershell
python -m compiler check benchmarks/diamond.my
python -m compiler benchmarks/diamond.my --emit-ir -O0 -o build/before.ir
python -m compiler benchmarks/diamond.my --emit-ir -O1 -o build/after.ir
python -m compiler benchmarks/diamond.my -O1 -o build/diamond.s
```

Both branches compute 42. The conditional call changes a global. Which
instructions can disappear while preserving that effect? The
[optimizer walkthrough](docs/IR.md) follows the values through the join.

## A dispatch table in MyLang

```text
alias Binary = fnptr(i64, i64):i64;
const [2]Binary operations = [fnref(add), fnref(multiply)];

i64 add(i64 a, i64 b) { return a + b; }
i64 multiply(i64 a, i64 b) { return a * b; }

i64 main() {
    return invoke(operations[1], invoke(operations[0], 2, 4), 7);
}
```

The program computes (2 + 4) × 7. The compiler checks the signature of
each function reference and each indirect call. The [full example](examples/callbacks.my)
also passes the selected operation to another function.

Explore [transparent aliases](examples/aliases.my), [enum dispatch](examples/states.my)
and [checked borrowed slices](examples/slices.my). Fixed-width integers,
explicit conversions, arrays, structs, raw pointers and typed atomic operations
provide the lower-level building blocks.

## Programs you can inspect

| Program | What it exercises |
| --- | --- |
| [Sum and maximum](examples/reduce/main.my) | Choose a callback with a switch, then [fold a borrowed slice](examples/reduce/fold.my) across a source-unit boundary. |
| [Streaming word counter](examples/wc/README.md) | Two source units share state across 4 KiB input chunks. |
| [Measurement report](examples/stdlib/README.md) | Parse signed integers from a file and write the same CSV to a file and the console. |
| [Julia set renderer](examples/julia/README.md) | Compute 180 frames with fixed-point arithmetic and stream the bytes through Windows APIs. |

![Native Julia set sweep with a palette applied in Python](examples/julia/preview.gif)

## Build a native filter

Use Windows x64 with clang, lld-link and llvm-dlltool on PATH.

```powershell
python -m compiler build examples/wc/main.my examples/wc/core.my --def examples/wc/kernel32.def -O1 -o build/wc.exe
if ($LASTEXITCODE -ne 0) { throw "Compilation failed" }
python -c "import subprocess; subprocess.run(['build/wc.exe'], input=b'hello world\nagain', check=True)"
```

Expected output is `1 3 17` for one newline, three words and seventeen bytes.
The generated program uses no Python or C runtime. Library sources and
Windows imports are linked explicitly.

## Scope and development

The hosted standard library covers [memory, bytes and integers](stdlib/core/)
and [Windows I/O](stdlib/windows/). Programs manage storage and borrowed
lifetimes themselves. The compiler cannot validate arbitrary raw addresses
or prove that an external object matches its declaration.

Start with the [design decisions](DESIGN.md) and [implementation history](LANGUAGE.md).
The [tests](tests/) include feature checklists and native acceptance programs.
Use [release verification](docs/VERIFICATION.md) for a clean wheel and
native acceptance pass. See the [roadmap](ROADMAP.md) for future work.
