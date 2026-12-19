# Building MyLang 1.0 programs on Windows x64

The compiler emits x86-64 assembly. The build driver asks Clang to assemble each unit, then runs LLD to link a console executable with `main` as its entry point. The generated program needs no Python interpreter or C runtime. External libraries can introduce their own dependencies.

## First run

Open PowerShell at the repository root with Python 3.12 or newer. Install LLVM for Windows x64 and put its `bin` directory on PATH. The compiler has no Python runtime dependencies. Source checks, IR dumps and text assembly emission work without LLVM. Use the repository root as the working directory for all commands in this guide.

```powershell
python --version
Get-Command clang, lld-link
python -m compiler check examples/return_42.my
python -m compiler build examples/return_42.my -o build/answer.exe
if ($LASTEXITCODE -eq 0) {
    .\build\answer.exe
    $LASTEXITCODE
}
```

The program exits with **42**. It has no console output of its own. The compiler returns 0 on success, 1 for compilation or tool errors, and 2 for invalid command syntax.

To install the `mylangc` command, run `python -m pip install .` in a virtual environment. Replace `python -m compiler` with `mylangc` in any example below.

## Inspect control flow before linking

Use the single-source command to emit text. The default `-O0` keeps a
reference implementation. `-O1` enables conditional constant propagation,
folding, unreachable-path simplification and removal of dead scalar writes
when their evaluation can safely disappear. Both modes perform semantic
checks. See the [IR walkthrough](optimization.md) for a side-by-side example.

```powershell
python -m compiler benchmarks/diamond.my --emit-ir -O0 -o build/before.ir
python -m compiler benchmarks/diamond.my --emit-ir -O1 -o build/after.ir
python -m compiler benchmarks/diamond.my -O1 -o build/diamond.s
python -m compiler build -O1 examples/separate_main.my examples/separate_library.my -o build/optimized.exe
```

`--emit-ir` applies only to single-source text output. The optimization
level applies to every MyLang unit in a build. Additional objects and
assembly sources supplied via `--link` retain their existing code.

## Check and build multiple files

```powershell
python -m compiler check --library examples/separate_library.my
python -m compiler check examples/separate_main.my examples/separate_library.my
python -m compiler build examples/separate_main.my examples/separate_library.my -o build/separate.exe
```

Pass the source files explicitly, in either order. The [main unit](../examples/separate_main.my) and [library](../examples/separate_library.my) exchange a structure and share a global. Their private variables can use the same name. The executable exits with 42.

- `check` parses and type-checks each unit without writing files or invoking LLVM. Use `--library` to allow a missing entry point. A complete program needs exactly one `i64 main()` definition.
- When given multiple MyLang sources together, the driver checks for duplicate public definitions and conflicting declarations. Public declarations must agree on symbol kind, calling convention, types and reachable structure layouts, including field names and order.
- A declaration may refer to a separately supplied object. The linker resolves referenced external symbols during `build`. The driver cannot verify the types inside foreign assembly, object files or DLLs. Follow the [ABI](calling-convention.md) when writing those interfaces.

## Combine the 1.0 features

The [reduction example](../examples/reduce/main.my) borrows four values
from the middle of an array. A switch chooses one of two typed callbacks.
The [library unit](../examples/reduce/fold.my) accepts the bounded slice and
callback. The expected exit value is 42, from a sum of 28 and a maximum
of 14.

```powershell
python -m compiler check examples/reduce/main.my examples/reduce/fold.my
python -m compiler build -O1 examples/reduce/main.my examples/reduce/fold.my -o build/reduce.exe
```

Include each [standard library](../stdlib/README.md) unit explicitly. The
[measurement report](../examples/stdlib/README.md) demonstrates the full
command and uses a fresh directory because the program refuses to overwrite
an existing report. Library and example sources come from this repository.
Installing the compiler wheel alone provides the compiler command.

## Inspect assembly and link an object

```powershell
python -m compiler examples/separate_library.my --library -o build/lib.s
python -m compiler examples/separate_main.my -o build/main.s
Get-Content build/main.s
clang -c build/lib.s -o build/lib.obj
python -m compiler build examples/separate_main.my --link build/lib.obj -o build/from-object.exe
python -m compiler build examples/external_win64.my --link examples/external_win64.s -o build/win64.exe
```

Repeat `--link` to add individual `.s`, `.obj`, `.o` or `.lib` files. The driver uses Clang for assembly and passes binary inputs directly to LLD.

## Import functions from Windows

```powershell
Get-Command llvm-dlltool
python -m compiler build examples/julia/julia.my --def examples/julia/kernel32.def -o build/julia.exe
```

Each `--def` uses LLVM’s `llvm-dlltool` to generate a temporary import library from a DLL definition file. The Julia program emits raw binary pixel data. Use the [Julia rendering instructions](../examples/julia/README.md) to create a viewable image.

## Output handling and diagnostics

Use a distinct output path. The driver creates parent directories and stages intermediate files beside the destination in a temporary directory. A successful build replaces an existing output. A failed build leaves the previous file in place, so check the compiler exit code before running it. Stop any running copy before rebuilding on Windows.

The first line gives the file and, where available, a one-based line and column. The check and build commands also print an excerpt and caret. The legacy single-source command keeps its compact output. For an unresolved external symbol, supply its defining source, object or import library. If a tool is missing, verify its location with `Get-Command` in the same shell.

## Verify the CLI

With Python, pytest, Clang, LLD and llvm-dlltool available, run the focused integration tests from the repository root.

```powershell
python -m pytest tests/test_cli.py tests/test_driver.py
```

For the full release process, see [verification](verification.md).
See the [changelog](../CHANGELOG.md) for version changes and the
[calling convention](calling-convention.md) for ABI boundaries.
