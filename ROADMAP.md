# Roadmap

Each milestone should end with an executable example and automated tests.

## 0. Return 42 (complete)

- Tokenize the version-zero language.
- Parse it into an abstract syntax tree.
- Validate the required `main` function and `i64` return type.
- Generate readable x86-64 assembly.
- Assemble and link a native Windows executable.
- Verify that the process exits with code 42.

## 1. Small programs (complete)

- Local variables. (complete)
- Assignment. (complete)
- Comparisons and `bool`. (complete)
- `if`/`else`. (complete)
- `while`. (complete)
- Nested control flow. (complete)
- Multiple functions and zero-argument calls. (complete)
- Function parameters and argument passing. (complete)
- Uniform lexical blocks and ordinary control flow. (complete)
- Boolean function parameters and return values. (complete)
- Hardened source diagnostics and bounded integer literals. (complete)
- Control-flow completion analysis and non-returning functions. (complete)
- Standalone lexical blocks. (complete)
- Stack-passed function arguments. (complete)
- Consistent diagnostics and operator source locations. (complete)
- Consolidated language, ABI, and design documentation. (complete)
- Permanent hostile-input regression coverage. (complete)
- File-backed native scalar acceptance program. (complete)
- Scalar feature-to-test acceptance checklist. (complete)

## 2. Systems-language core

- Fixed-width signed and unsigned integer types.
- Bitwise operations.
- Arrays and structs.
- Pointers and explicit loads and stores.
- Volatile memory operations.
- External functions and assembly interoperability.

## 3. Freestanding target

- Generate code without an operating-system runtime.
- Define the freestanding entry-point contract.
- Build a small standard library that is optional rather than language-mandated.
- Run compiler-generated code in an emulator.

## 4. Bare metal

- Write a bootloader.
- Load and enter a MyLang kernel.
- Add serial output, interrupts, and memory management incrementally.
