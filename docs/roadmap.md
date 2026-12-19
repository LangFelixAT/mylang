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

The [design notes](design.md) explain the language rules and open questions.

- Machine integers: fixed-width signed and unsigned 8-, 16-, 32-, and 64-bit
  types, contextual literals, same-width bitcasts, lossless widening, and
  low-bit truncation. (complete)
- Bit manipulation: hexadecimal and binary literals, bitwise operations, and
  shifts with documented edge-case behavior. (complete)
- Scalar operators: wrapping negation, division and remainder with defined edge
  cases, complete relational comparisons, and short-circuit Boolean logic.
  (complete)
- Raw pointer foundation: prefix pointer types, addressable places, typed loads
  and stores, pointer equality, and conservative aliasing without array decay.
  (complete)
- Structured compiler type model: recursive parsed type syntax and canonical
  resolved types for integers, Boolean values, and nested pointers. (complete)
- Nominal structs: mandatory named initialization, natural layout, nested
  field places, complete value copies, and by-value calls. (complete)
- Fixed-size arrays: recursive `[N]T` types, complete and repetition literals,
  `u64` indexing, value semantics, predictable layout, and bounds traps.
  (complete)
- Address operations: element-scaled `i64`/`u64` pointer offsets, unchecked
  pointer indexing, explicit integer-pointer conversions, and pointer
  reinterpretation. (complete)
- Compile-time layout queries: `sizeof<T>()` and `alignof<T>()` for every
  complete type, returning exact byte counts as `u64`. (complete)
- Volatile memory access: explicit exact-width integer and pointer loads/stores
  with observable source-ordered semantics. (complete)
- Atomic memory access and explicit compiler/CPU fences. (complete)
- External MyLang-ABI function declarations and separately assembled
  implementations. (complete)
- Win64 external calls for scalar register and stack arguments, shadow space,
  alignment, and narrow results. (complete)
- Explicit MyLang-ABI exports for assembly-to-MyLang calls. (complete)
- Private initialized globals with static storage, natural alignment, and
  addressable RIP-relative access. (complete)

### Static data and linkage (complete)

- Evaluate pure scalar expressions at compile time using the same defined
  arithmetic semantics as runtime evaluation. (complete)
- Emit compile-time array and structure initializers into static storage.
  (complete)
- Support pointer/address initializers through linker relocations. (complete)
- Import and explicitly export global variables. (complete)
- Compile and link multiple MyLang source units through declared public
  boundaries. (complete)

### Foreign interoperability (later)

- Win64 exports, foreign aggregate layouts and ABI classification, and broader
  assembly interoperability.

## 3. Hosted 1.0

This milestone defines the first versioned Windows x64 contract. See the
[specification](language-specification.md), [ABI](calling-convention.md) and [changelog](../CHANGELOG.md).
The [verification guide](verification.md) describes the checks for a hosted release.

- Explicit linkage and checked cross-unit signatures.
- Scoped constants, fixed-size array lengths and checked borrowed slices.
- Transparent aliases, distinct enums and switch dispatch with scoped arms.
- Typed MyLang function references and indirect calls.
- Typed control flow, readable IR, reference and optimized code generation.
- Optional core library units and a Windows I/O layer.
- Native examples spanning callbacks, byte streams and file processing.

## 4. Compiler hardening after 1.0

- Extend differential tests for optimization, especially around traps,
  escaping addresses and ordered memory operations.
- Measure runtime and code size separately from static IR counts. Improve
  instruction selection and investigate register allocation.
- Explore debug information and richer diagnostic recovery.
- Evaluate proposed language additions against the 1.x compatibility
  policy. Modules, unions, explicit foreign layouts and inline assembly
  remain design questions.

## 5. Library growth

The [core library](../stdlib/README.md) already includes memory operations,
byte searches, integer conversion, heapsort and binary search. The
[Windows layer](../stdlib/windows/) handles synchronous I/O. Future work
includes additional algorithms, platform services and explicit allocation
interfaces. Keep platform dependencies out of the core.

## 6. Freestanding target

- Generate code without an operating-system runtime.
- Define the freestanding entry-point contract.
- Reuse the freestanding standard-library core without making it mandatory.
- Define the executable/object format and linker contract for the bare-metal
  target.
- Run compiler-generated code in an emulator.

## 7. Bare metal and kernel

- Write a bootloader.
- Load and enter a MyLang kernel.
- Add serial output, interrupts, and memory management incrementally.
