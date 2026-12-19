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

The agreed semantic direction is recorded in [DESIGN.md](DESIGN.md); syntax and
edge cases listed there as open remain to be decided at the relevant milestone.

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

## 3. Language surface completion

Settle a coherent kernel-capable source language before treating its syntax and
type system as stable. Features are added only after their semantics and
low-level costs are explicit.

Const storage, pointer permissions, named compile-time scalar values, and
text/byte/character literals are complete, as are C-style `for` loops.
Fixed-size array lengths are available through `len(array)`. Type aliases
and function pointers are the next planned additions.
Ordinary const objects remain distinct from constexpr names.

- Const locals, parameters, globals, fields, and pointer permissions, including
  read-only static storage and cross-unit acceptance coverage. (complete)
- Typed integer/Boolean constexpr names, lexical scope, forward top-level
  dependencies, constant-expression array lengths/repetition counts, and native
  acceptance coverage. (complete)
- UTF-8 text, arbitrary byte strings, explicitly zero-terminated text, fixed
  character types, checked escapes, read-only static literal storage,
  declaration-only outer array-length inference, and cross-unit native
  acceptance coverage. (complete)
- C-style `for` loops with optional clauses, scoped initialization, Boolean
  conditions, existing statement actions, correct nested `break`/`continue`,
  control-flow analysis, and native acceptance coverage. (complete)
- Decide whether `switch` or other control-flow forms earn language support.
- Fixed-size array length queries with compile-time checking, no operand
  evaluation and native acceptance coverage. (complete)
- Consider broader array inference when needed.
- Decide the roles of enums and unions.
- Define the boundary between checked slices and raw pointers.
- Add function pointers and type aliases.
- Decide whether modules/imports should provide higher-level source
  organization beyond explicit import/export linkage.
- Add the minimum explicit low-level facilities required by kernels, including
  inline assembly and layout/section/alignment attributes.
- Resolve the remaining open questions in `DESIGN.md` and close this phase with
  comprehensive acceptance programs.

This phase does not require copying every C feature. Its completion criterion is
that normal applications, libraries, and kernel code no longer require expected
major changes to the grammar or core type system.

### Hosted compiler release boundary

A hosted Windows preview can ship during phase 3. Its contract covers the
documented source language, assembly output and native Windows x64 examples.
Before tagging a preview, check a clean checkout with the documented Python
and LLVM versions, run all compiler and native tests, reproduce the examples,
and record installation steps, known limitations and breaking changes. In
particular, version 41 reserves `len` as a keyword. The internal ABI and
language surface can still change.

A stable compiler requires the remaining phase 3 decisions and a versioned
specification with the hardening work below. A freestanding target and a booting
kernel have their own acceptance criteria in phases 6 and 7.

## 4. Compiler hardening and optimization

- Consolidate a stable versioned language specification.
- Introduce a typed lower-level intermediate representation and explicit
  control-flow representation where they make analysis and optimization clear.
- Preserve a readable unoptimized mode as a correctness reference.
- Establish representative benchmarks and assembly-quality regression tests.
- Add constant folding, dead-code elimination, copy propagation, improved
  instruction selection, register allocation, and later higher-level
  optimizations incrementally.
- Improve diagnostics and add debug information without weakening freestanding
  behavior.

## 5. Standard library

- Build a freestanding core with no operating-system dependency or hidden
  allocation.
- Add memory, string/byte, slice, integer, and foundational algorithm support.
- Keep hosted Windows facilities such as files, terminal I/O, processes, and
  allocation in a separate platform layer.
- Use real library programs to expose remaining language gaps and to guide
  continued optimization with representative workloads.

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
