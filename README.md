# MyLang

MyLang is a learning project: a small compiled systems language targeting
x86-64, with the long-term goal of using it to build a hobby operating system.

The project intentionally starts in hosted mode. Early MyLang programs will run
as normal Windows executables, giving the compiler a fast development and test
cycle. A freestanding target, custom bootloader, and kernel will come later.

## Current milestone

Compile this program into textual x86-64 assembly and then into a native
executable whose exit code is `42`:

```text
fn main() -> i64 {
    return 6 * 7;
}
```

The initial pipeline will be:

```text
MyLang source -> MyLang compiler -> x86-64 assembly -> assembler/linker -> executable
```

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
