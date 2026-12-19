# MyLang

MyLang is a small systems language with a Python compiler that emits readable
x86-64 assembly. Programs run as native Windows executables. My long-term goal
is to write a hobby operating system in the language.

## Hosted compiler 0.2.0

You can check source, inspect assembly and build multi-file Windows programs.
The [language specification](SPEC.md) documents the current grammar and
semantics. The [ABI](ABI.md) describes the generated calling convention.

### Build a native filter

Use Python 3.12+ and Windows x64 with clang, lld-link and llvm-dlltool
on PATH. From this checkout, run

```powershell
python -m compiler check examples/wc/main.my examples/wc/core.my
python -m compiler build examples/wc/main.my examples/wc/core.my --def examples/wc/kernel32.def -o build/wc.exe
python -c "import subprocess; subprocess.run(['build/wc.exe'], input=b'hello world\nagain', check=True)"
```

The expected result is `1 3 17` for one newline, three words and seventeen bytes.
The [counter](examples/wc/README.md) handles words split across 4 KiB
buffers. Its counting logic has no Windows dependencies. A separate unit
calls the operating system, handles short writes and formats decimal results.
The compiler checks both units agree about the shared structure layout.

[Install the compiler and build other programs](BUILD.md) ·
[Release notes and limitations](CHANGELOG.md) ·
[Array length example](examples/array_length.my)

## Drawing Julia sets with integers

![Animated Julia sets rendered by a native MyLang program](examples/julia/preview.gif)

The [Julia set example](examples/julia/) uses signed integers, shifts, loops,
a fixed-size array and two Windows API calls. The executable computes one byte
per pixel for 180 frames. Python verifies the results and applies the palette.

On Windows x64 with Python 3.12+, Pillow and LLVM installed, run

```powershell
python examples/julia/render.py
Start-Process build/julia/julia.gif
```

See the [build instructions](examples/julia/README.md) for dependencies and
the [source](examples/julia/julia.my) for the fixed-point arithmetic.

## How the compiler works

The [lexer](compiler/lexer.py) and [parser](compiler/parser.py) build a syntax tree.
[Semantic analysis](compiler/semantic.py) checks types, scopes and control flow.
The [backend](compiler/codegen.py) emits assembly for Clang and LLD. The compiler
itself has no third-party Python dependencies.

MyLang currently targets hosted Windows. A freestanding target, bootloader
and kernel are [future work](ROADMAP.md).

<details>
<summary>Implemented language features</summary>

The compiler supports initialized and mutable signed and unsigned 8-, 16-, 32-,
and 64-bit integers plus `bool`, contextual decimal, hexadecimal, and binary
integer literals with digit separators, lexical block scopes, strict type
checking, complete signed and unsigned comparisons, width-aware wrapping
arithmetic including negation, division, and remainder, bitwise `&`, `^`, `|`,
and `~`, defined `<<` and `>>` shifts, short-circuit `!`, `&&`, and `||`,
explicit same-width `bitcast<T>`, lossless `widen<T>`, low-bit `truncate<T>`,
ordinary `if`/`else if`, `while`, and C-style `for` control flow, early returns, `break`,
`continue`, and line comments.
For loops support optional initializer/condition/update clauses, a loop-local
initializer declaration, and existing assignment/call/memory-operation actions.
`continue` runs the update before checking the condition; `break` exits directly.
Programs can define functions with typed register and stack parameters, use
standalone lexical blocks, and work with raw prefix pointer types, address-of,
typed dereference loads and stores, nested pointers, pointer equality,
element-scaled `+`/`-`, unchecked pointer indexing, exact `u64` address
round-trips, explicit pointer reinterpretation, and exact-width
`volatile_load`/`volatile_store` operations for integer and pointer values.
Explicit lock-free atomic loads, stores, exchanges, compare-exchanges, integer
fetch operations, five memory orders, and separate compiler/thread fences
provide the first concurrency-facing machine primitives.
Bodyless `extern "mylang"` declarations can call separately assembled symbols
through the documented internal ABI while retaining normal signature checks.
`extern "win64"` adds Windows x64 scalar calls with register and stack
arguments, shadow space, alignment, and canonicalized narrow results.
`export "mylang"` exposes selected function and global definitions;
`extern "mylang"` imports functions and globals supplied by another linked
object, while unmarked definitions remain linker-private.
Globals provide naturally aligned static storage, typed
constant-expression initialization, source-order-independent lookup, local
shadowing, and ordinary addressable access. Constant evaluation
supports scalar operators, explicit integer conversions, layout queries, and
short-circuiting with the same defined behavior as runtime execution. Zero
mutable values occupy `.bss` while nonzero mutable values occupy `.data`.
Const globals occupy read-only `.rdata`, including zeros and relocations.
Arrays and structures
may also live in static storage with recursive constant initialization,
deterministic zero padding, natural layout, and ordinary aggregate value
semantics. Pointer globals and pointer fields may use absolute addresses or
relocatable addresses of globals and their statically selected fields/elements;
the assembler and linker resolve symbolic addresses without runtime startup
code. Independent source units can be compiled in explicit `--library` mode
without `main`, assembled separately, and linked through their declared public
function and data symbols; private names remain local to each object.
Prefix `const` supports read-only locals, parameters, globals, and aggregate
subobjects. `const *T` and `*const T` distinguish fixed pointer storage from
read-only pointees. Value copying, immediate pointer permission reduction, and
const-aware ordinary/volatile/atomic access retain the existing representation
and ABI without adding a runtime.
Typed integer/Boolean `constexpr` names provide compile-time values without
addressable storage. They support forward top-level dependencies, lexical local
scope, global initializers, and `u64` constant-expression array lengths and
repetition counts. Cyclic constant/layout dependencies are diagnosed.
UTF-8 `"text"`, byte `b"bytes"`, and zero-terminated `c"text"` literals use
read-only static `u8` arrays. Unicode `'A'` and byte `b'A'` character literals
produce fixed `u32` and `u8` values. Escapes are checked at compile time.
Local/global declarations can infer their outer array length with `[_]T`,
including `const [_]u8 message = "Hällo";`, without counting UTF-8 bytes.
Literal copies, pointers, and static relocations reuse the existing array,
const, and address rules without allocation or a runtime string object.
Nominal structs add deterministic natural layout, mandatory named initialization,
nested field places, complete value copies, and by-value parameters and returns
while recursive fixed-array types add contiguous layout, complete and repetition
literals, bounds-checked `u64` indexing, nested element places, zero-length
arrays, and the same complete by-value behavior before programs are translated
into textual x86-64 assembly. Compile-time `sizeof<T>()` and `alignof<T>()`
queries expose every current type's deterministic layout as `u64`.

</details>

## Compile a program

```text
i64 add(i64 left, i64 right) {
    left = left + right;
    return left;
}

i64 main() {
    return add(20, 22);
}
```

To inspect each stage separately, first emit assembly.

```powershell
python -m compiler examples/ordinary_control_flow.my -o ordinary_control_flow.s
```

Then use Clang and LLD to create and run a runtime-free hosted Windows
executable:

```powershell
clang -fuse-ld=lld -nostdlib "-Wl,/entry:main" "-Wl,/subsystem:console" ordinary_control_flow.s -o ordinary_control_flow.exe
.\ordinary_control_flow.exe
$LASTEXITCODE
```

The final command prints `42`.

Compile a source unit that does not define `main` with:

```powershell
python -m compiler examples/separate_library.my --library -o separate_library.s
python -m compiler examples/separate_main.my -o separate_main.s
clang -c separate_library.s -o separate_library.obj
clang -c separate_main.s -o separate_main.obj
clang -fuse-ld=lld -nostdlib "-Wl,/entry:main" "-Wl,/subsystem:console" separate_library.obj separate_main.obj -o separate.exe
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

The [driver tests](tests/test_driver.py) exercise native linking and interface checks.
The [length tests](tests/test_array_length.py) cover unevaluated operands and compile-time use.
The [word counter tests](tests/test_wc.py) run the native program with file and pipe input.

The completed scalar-language feature coverage is mapped in
[tests/SCALAR_FOUNDATION.md](tests/SCALAR_FOUNDATION.md), and the raw-pointer
foundation is mapped in [tests/POINTER_FOUNDATION.md](tests/POINTER_FOUNDATION.md),
structs are mapped in [tests/STRUCT_FOUNDATION.md](tests/STRUCT_FOUNDATION.md),
arrays are mapped in [tests/ARRAY_FOUNDATION.md](tests/ARRAY_FOUNDATION.md), and
address operations are mapped in
[tests/ADDRESS_FOUNDATION.md](tests/ADDRESS_FOUNDATION.md), layout queries are
mapped in [tests/LAYOUT_FOUNDATION.md](tests/LAYOUT_FOUNDATION.md), and volatile
access is mapped in [tests/VOLATILE_FOUNDATION.md](tests/VOLATILE_FOUNDATION.md).
Atomic access and fences are mapped in
[tests/ATOMIC_FOUNDATION.md](tests/ATOMIC_FOUNDATION.md).
External MyLang-ABI functions are mapped in
[tests/EXTERNAL_FUNCTION_FOUNDATION.md](tests/EXTERNAL_FUNCTION_FOUNDATION.md).
Scalar globals are mapped in
[tests/GLOBAL_FOUNDATION.md](tests/GLOBAL_FOUNDATION.md).
Compile-time scalar expressions are mapped in
[tests/CONSTANT_FOUNDATION.md](tests/CONSTANT_FOUNDATION.md).
Aggregate globals are mapped in
[tests/AGGREGATE_GLOBAL_FOUNDATION.md](tests/AGGREGATE_GLOBAL_FOUNDATION.md).
Pointer-valued global initialization and relocations are mapped in
[tests/POINTER_GLOBAL_INITIALIZER_FOUNDATION.md](tests/POINTER_GLOBAL_INITIALIZER_FOUNDATION.md).
Imported and exported data symbols are mapped in
[tests/GLOBAL_LINKAGE_FOUNDATION.md](tests/GLOBAL_LINKAGE_FOUNDATION.md).
Independent source-unit compilation is mapped in
[tests/SEPARATE_COMPILATION_FOUNDATION.md](tests/SEPARATE_COMPILATION_FOUNDATION.md).
Const storage and pointer-permission regressions live in
[tests/test_const.py](tests/test_const.py); its native test compiles
[const_library.my](tests/programs/const_library.my) and
[const_foundation.my](tests/programs/const_foundation.my) separately, verifies
read-only object/executable sections and relocations, and executes the result.
Named compile-time values and expression-based array counts are covered by
[tests/test_constexpr.py](tests/test_constexpr.py), including compilation and
native execution of
[constexpr_foundation.my](tests/programs/constexpr_foundation.my).
Literal decoding, inferred array lengths, diagnostics, and static storage are
covered by [tests/test_literals.py](tests/test_literals.py) and mapped in
[tests/LITERAL_FOUNDATION.md](tests/LITERAL_FOUNDATION.md). Its native test
links [literal_library.my](tests/programs/literal_library.my) with
[literal_foundation.my](tests/programs/literal_foundation.my), verifies read-only
object/executable sections and relocations, and runs the result.

For-loop syntax, scope, header traversal, and return-path checks are covered by
[tests/test_for.py](tests/test_for.py). Its file-backed native acceptance program,
[for_foundation.my](tests/programs/for_foundation.my), exercises nested loops,
control transfers, side-effect order, header calls, aggregates, and shadowing,
then returns 42. Coverage is mapped in
[tests/FOR_FOUNDATION.md](tests/FOR_FOUNDATION.md).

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

See [SPEC.md](SPEC.md) for the current language, [ABI.md](ABI.md) for x86-64
calling details, [DESIGN.md](DESIGN.md) for deliberate constraints,
[LANGUAGE.md](LANGUAGE.md) for the development history, and
[ROADMAP.md](ROADMAP.md) for planned milestones.
