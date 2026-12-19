# Hosted compiler release notes

## 0.2.0

This release covers the hosted Windows x64 compiler. Install with Python 3.12 or newer using pip. The compiler emits readable assembly and links runtime-free Windows executables with LLVM.

### Changes

- Installable mylangc entry point with source checks, multi-unit builds, assembly emission and explicit DLL import definitions.
- Checks for conflicting public signatures, duplicate definitions and transitive layout mismatches in source units supplied together.
- Compile-time len(array) for fixed-size arrays. The type checker validates the expression without executing it. UTF-8 string lengths count encoded bytes.
- A two-unit native word counter and fixed-point Julia set renderer.

### Migration and boundaries

The new keyword len breaks source that used that spelling as a name. Rename those identifiers. The original source-to-assembly CLI and --library mode remain available.

The compiler trusts foreign object signatures, leaves raw pointer validity to the caller and targets Windows x64. No optimizer, general standard library, freestanding runtime, bootloader or kernel ships in this release. The language is still evolving. See [the roadmap](ROADMAP.md).

### Release checks

Build a wheel, install it in a fresh environment and run mylangc outside the source tree. Run the full suite on Windows with LLVM available. Verify the separately compiled counter, array-length program, and Julia executable using [BUILD.md](BUILD.md) and [the examples](examples/).

Tested with Python 3.12.10 and LLVM 22.1.8 on Windows x64.
