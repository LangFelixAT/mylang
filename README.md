# MyLang

MyLang is a learning project: a small compiled systems language targeting
x86-64, with the long-term goal of using it to build a hobby operating system.

The project intentionally starts in hosted mode. Early MyLang programs will run
as normal Windows executables, giving the compiler a fast development and test
cycle. A freestanding target, custom bootloader, and kernel will come later.

## Current status

The compiler supports initialized and mutable `i64` and `bool` local
variables, strict type checking, comparisons, and `if`/`else` control flow.
It also supports `while` loops, nested control flow, and translation into
textual x86-64 assembly:

```text
i64 main() {
    i64 counter = 0;
    i64 result = 0;
    while (counter < 2) {
        if (counter == 1) {
            result = 42;
        }
        counter = counter + 1;
    }
    return result;
}
```

The implemented pipeline is:

```text
MyLang source -> MyLang compiler -> x86-64 assembly -> assembler/linker -> executable
```

Compile the example to assembly with:

```powershell
python -m compiler examples/nested_control_flow.my -o nested_control_flow.s
```

Then use Clang and LLD to create and run a freestanding Windows executable:

```powershell
clang -fuse-ld=lld -nostdlib "-Wl,/entry:main" "-Wl,/subsystem:console" nested_control_flow.s -o nested_control_flow.exe
.\nested_control_flow.exe
$LASTEXITCODE
```

The final command prints `42`.

## Development

The bootstrap compiler is a Python 3.12 package in `compiler/`. Run its command
line interface with:

```powershell
python -m compiler --help
```

Run the test suite with:

```powershell
python -m pytest
```

## Project principles

- Learn each layer instead of hiding it behind a large compiler framework.
- Keep generated assembly readable and unoptimized at first.
- Give low-level behavior precise, predictable semantics.
- Require no garbage collector, hidden allocation, or mandatory runtime.
- Add language features only when a concrete program needs them.

## Repository layout

```text
compiler/   Compiler implementation
examples/   MyLang example programs
tests/      Compiler and language tests
```

See [LANGUAGE.md](LANGUAGE.md) for the version-zero language and
[ROADMAP.md](ROADMAP.md) for the planned milestones.
