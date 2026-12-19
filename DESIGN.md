# MyLang 1.0 design decisions

This document distinguishes intentional language rules from temporary compiler
limitations. The rules are part of the language unless a later documented
decision changes them.

## Intentional rules

### Variables require initializers

MyLang does not create uninitialized language-level variables. This prevents
accidental reads of indeterminate values and makes a declaration's starting state
explicit. Later low-level memory operations may still expose raw or uninitialized
storage deliberately.

### Global initialization and linkage are explicit

Globals, like locals, require an initializer and are mutable by default.
Integer, Boolean, pointer, array, and structure globals accept recursively typed
constant expressions, so startup does not hide runtime initialization code or
an ordering protocol. Constant evaluation uses the same defined arithmetic,
short-circuit, aggregate-value, and layout rules as runtime execution. Static
addresses are limited to globals, string literals, and statically selected subobjects, then
represented as symbol-plus-byte-addend linker relocations. This permits forward
and self references without reading mutable global values or inventing startup
code. Static structure padding is deterministically zero.

Definitions are linker-private by default. `export "mylang"` opts a definition
into exact-name external visibility, while `extern "mylang"` declares storage
supplied by another linked object and performs no allocation or initialization.
The explicit forms avoid C's implicit external linkage and separate data
linkage from source-order visibility. Data linkage currently accepts only the
MyLang layout contract; foreign layouts remain future explicit work.

### Const describes storage, not compile-time execution

Prefix `const T` composes with prefix pointers and arrays: `const *T` fixes a
pointer object, whereas `*const T` grants only read access to its target.
Read-only aggregate storage makes its subobjects read-only without recursively
freezing objects reached through pointers. Value copies remove only outer
storage const, and whole-object assignment cannot overwrite const fields.

Const locals may be initialized at runtime. Const globals retain the existing
static-initializer restriction and use read-only storage. Named `constexpr`
values have a distinct role rather than making
ordinary objects double as compiler substitutions.

Pointers can implicitly lose immediate write permission, never gain it.
Deep implicit qualification and reinterpretations that alter nested const
permissions are rejected. Explicit integer address round trips remain a raw
escape, not a safe const cast. Const is not ownership, non-aliasing, or evidence
that memory cannot change through another writable view.

### Compile-time names are typed values, not objects or textual macros

`constexpr` binds a fixed-width integer or Boolean value during compilation.
It uses ordinary type checking, arithmetic semantics, and lexical scope, with
no addressable object or linker symbol. This keeps a named buffer length
distinct from a read-only runtime object and avoids a textual preprocessing
mechanism. It does not introduce compile-time function execution.

Top-level constants use forward lookup like globals; local constants follow
ordinary declaration-before-use scope. Array counts are `u64` constant
expressions rather than runtime-sized arrays. Constant evaluation and struct
layout resolve dependencies lazily with cycle diagnostics. Resolved type
occurrences retain their lexical meaning for code generation.

### Source units are independently compiled

Each unit is analyzed in its own scope. The check and build commands can
compare public signatures and nested layouts across units after analysis.
The driver has no equivalent type information for prebuilt foreign objects. Private definitions become object-local symbols
and may repeat across units. Only explicit `extern`/`export` contracts cross
that boundary. This keeps the underlying object/linker model visible and avoids
requiring a module system before it has a concrete organizational role.

Hosted compilation requires `i64 main()` by default. Explicit `--library` mode
allows a unit without an entry point but does not weaken any other type,
control-flow, initializer, or linkage check. Separately compiled units must
repeat compatible struct and signature declarations; the native linker cannot
verify their MyLang types.

### Only calls are expression statements

`perform();` is useful when a function's result is intentionally ignored.
Statements such as `1 + 2;` compute and discard a value without an observable
effect, so they are rejected rather than silently accepted.

### Hosted `main` has one exact signature

The hosted entry point is `i64 main()`. It has no parameters, and its result is
the process exit status. A future freestanding target will define a separate
entry-point contract rather than weakening this one.

### Unreachable code remains valid source

Code after an unconditional transfer is still parsed and checked. A misspelled
name or invalid type does not become acceptable merely because current control
flow cannot execute it. Unreachable-code warnings may be added later without
changing this rule.

### Conversions are explicit

`bool` and integer types do not convert implicitly, nor do integer widths or
signedness. This keeps low-level representation changes visible and avoids
condition rules that treat arbitrary integers as booleans.

## Systems-language direction

The following decisions guide the systems-language core. Some are now partially
implemented, while others remain design constraints for future compiler work.
Exact syntax remains open where noted below.

### Machine integers have exact widths

Integer types state both width and signedness. `i8`, `u8`, `i16`, `u16`, `i32`,
`u32`, `i64`, and `u64` are implemented. Because the sole target is currently
x86-64, sizes, lengths, indices, alignments, and numerical addresses use `u64`,
while signed address offsets use `i64`. MyLang does not add distinct `usize` or
`isize` primitives that would have the same representations. If architectures
with another pointer width are added later, target-sized types can be designed
when they solve a concrete portability need. Plain platform-dependent integer
types such as C's `int` will not be added.

Integer literals will be compile-time values whose concrete type is supplied by
their context when possible. This allows `u64 flags = 42;` without treating an
already typed `i64` value as implicitly convertible to `u64`. A literal that
cannot be represented by its required type is an error.

Operations on concrete integer values require compatible types. MyLang will not
adopt C's integer promotions or usual arithmetic conversions; mixing signedness
or widths requires an explicit conversion. Decimal, hexadecimal, and binary
literals provide readable notation for masks, addresses, and hardware fields,
including separators between digits.

### Integer behavior is predictable

Ordinary integer arithmetic wraps modulo the width of its result. Signed
overflow is therefore defined rather than undefined. Constant folding and
runtime execution must produce the same result. Checked and saturating
operations may be added as explicitly named alternatives.

Unary negation wraps at the operand width, including for unsigned integers.
Signed division truncates toward zero, and remainder follows the dividend's
sign. Division by zero is a trap rather than undefined behavior. The otherwise
overflowing `MIN / -1` case wraps to `MIN`, while `MIN % -1` is zero, keeping
ordinary division within the same defined-overflow model as other arithmetic.

Boolean `&&` and `||` short-circuit from left to right. They are distinct from
eager fixed-width bitwise operations, and integers never act as implicit
conditions.

Bitwise operations operate on fixed-width integer values without implicit
signed/unsigned conversion. They require matching integer types and preserve
that type.

Shifts use an unsigned count rather than treating their operands symmetrically.
Left shift and unsigned right shift produce zero when the count reaches the
operand width. Signed right shift fills with the original sign bit, producing
zero or -1 for an oversized count. A backend must reproduce these rules even
when its target CPU masks shift counts, as x86-64 does.

### Conversions state their intent

MyLang distinguishes numeric conversion, widening, narrowing or truncation, bit
reinterpretation, and integer-pointer conversion. One C-style cast does not
silently cover all of these operations.

`bitcast<T>(value)` is the representation-preserving operation. Source and
target must have the same width, and every bit remains unchanged.
`widen<T>(value)` is accepted only when the target is strictly wider and its
range contains every source value, making the operation mathematically
lossless. `truncate<T>(value)` requires a strictly narrower target and keeps the
low target-width bits before interpreting them with the target signedness.
`to_address(pointer)` exposes exact pointer bits as `u64`,
`from_address<*T>(address)` constructs a typed pointer from `u64`, and
`ptrcast<*U>(pointer)` changes only the pointee type. These machine-address
operations remain separate from integer bitcasts. Checked numeric conversion
remains a future design.

### Values, arrays, and pointers remain distinct

A fixed-size `[N]T` array is a value whose element count is part of its type. It
does not silently decay to a pointer when passed to a function. Arrays use
contiguous element layout and complete value copies. Explicit literals name
every element; repetition literals evaluate one value once and copy it to all
elements. Zero-length arrays are valid and retain their element alignment.

Array indices have type `u64`. A constant out-of-bounds index is a compile-time
error. A dynamic out-of-bounds index traps; the x86-64 backend
uses `ud2`. Indexed elements are places when their array base is a place, so raw
unchecked access remains available explicitly by taking an element address and
using pointers. Whole-array equality is not synthesized.

Raw pointers have no implied length. A slice pairs a borrowed address with a runtime count. No array implicitly decays to either representation.

Raw memory access is available through prefix pointer types such as `*i64`,
address-of `&place`, and dereference `*pointer`. Raw pointers are typed numerical
machine addresses without hidden lifetime or allocation-origin provenance. The
compiler makes conservative aliasing assumptions instead of adopting C's strict
aliasing rules: unless two accesses are proven independent, they may refer to the
same storage. This predictable baseline deliberately trades some future
optimization freedom for low-level transparency; explicit uniqueness or
`noalias` contracts may recover that freedom later.

Pointer `+` and `-` retain familiar C-like spelling without C's object-bound
arithmetic restrictions. Their `i64` or `u64` offsets are scaled by the pointee
size and the numerical address wraps modulo `2^64`. Raw pointer indexing is the
unchecked place operation corresponding to this arithmetic; array indexing
remains bounds checked. Integer-plus-pointer and C's unusual `index[pointer]`
form are deliberately rejected.

Address conversion accepts arbitrary bit patterns, including zero, without
validation or memory access. A bad, noncanonical, or misaligned address matters
when it is dereferenced, not when it is calculated or converted. Pointer
difference and a null literal remain future work. Atomic access has the
additional rule that a dynamically misaligned address traps before the access.
Whether raw pointer operations must appear in an `unsafe` region remains open.

### Compiler types are structural

Parsed type syntax and resolved semantic types are separate compiler concepts.
The parser builds recursive syntax nodes such as a named i64 nested beneath one
or more pointer nodes. Semantic analysis resolves those nodes to canonical
integer, Boolean, and pointer type objects. Later passes inspect properties such
as width, signedness, and pointee type rather than parsing type-name strings.
Canonical spellings are produced only at user-facing boundaries such as
diagnostics.

This is an implementation invariant rather than a new source-language feature.
It prevents increasingly fragile string manipulation as arrays, structs,
qualifiers, and target-dependent types are introduced.

### Layout and machine-facing access are explicit

Structs are nominal types and use their declared name directly, without C's
separate `struct` tag spelling at every use. Every field is named exactly once
during initialization. Ordinary struct values copy on declaration, assignment,
argument passing, and return.

The implemented natural x86-64 layout keeps fields in declaration order, aligns
each field to its type's natural alignment, and rounds the completed size to the
largest field alignment. Recursive containment by value is rejected, while
recursion through a pointer is valid. Structure equality is not synthesized
implicitly.

Layout is available to source programs through the explicit compile-time
queries `sizeof<T>()` and `alignof<T>()`. They accept types rather than runtime
expressions, always return `u64`, and generate no hidden calls or memory access.
This keeps layout-dependent systems code readable while avoiding C's dual
`sizeof(type)`/`sizeof expression` forms and their parsing and accidental-
evaluation subtleties.

Future layout modes such as C-compatible or packed layout will be requested
explicitly rather than silently becoming the default for every struct.

Ordinary, volatile, and atomic memory access are separate concepts.
`volatile_load(pointer)` and `volatile_store(pointer, value)` make individual
hardware-facing accesses explicit at the operation site rather than adding C-
style type qualifiers whose effects propagate through declarations. Each
volatile operation produces exactly one source-ordered access. Fixed-width
integers and raw pointers are supported; `bool` is excluded because arbitrary
hardware bits need not be canonical, and aggregates are excluded because one
operation could not promise one indivisible machine access.

Volatile access does not imply atomicity, inter-thread synchronization, or a
compiler or CPU fence. Atomicity is instead requested at the access site with
`atomic_load`, `atomic_store`, exchange, compare-exchange, and fetch
read-modify-write operations. This avoids C's split between qualified object
types and a separate atomic API while keeping potentially expensive operations
visible.

The memory-order vocabulary follows the established `relaxed`, `acquire`,
`release`, `acq_rel`, and `seq_cst` model. `consume` is deliberately omitted
because its intended dependency semantics have historically been difficult for
compilers to implement usefully. Compare-exchange is initially strong only and
returns the observed old value, making success explicit as
`observed == expected` without an in/out expected pointer.

Atomic operations cover the target's naturally aligned, always-lock-free
one-, two-, four-, and eight-byte integer and pointer operations. There is no
hidden lock runtime. A dynamic alignment guard traps before a misaligned
access. Compiler and thread fences are distinct statements so source code says
whether it constrains only optimization or also machine-visible ordering.

### External boundaries declare their ABI

MyLang code may use its own documented internal calling convention. The first
external boundary is `extern "mylang"`: a bodyless, type-checked function
declaration resolved by the linker and called with that same convention. This
already permits small assembly helpers without giving them special status in
the compiler.

Definitions remain linker-private by default. `export "mylang"` exposes a
chosen definition under its exact source name, allowing assembly to call into
MyLang without making every helper part of the external surface. This explicit
visibility follows the same design rule as explicit volatile and atomic access:
machine-facing effects should be apparent where they are declared.

`extern "win64"` is the first platform boundary. It deliberately begins with
integer, Boolean, and pointer signatures, where the Windows rules are compact
and deterministic. Aggregates wait for explicit foreign-layout and ABI
classification work instead of accidentally inheriting MyLang's internal
representation.

Future foreign data structures will request a compatible layout explicitly.
External compatibility will not force every internal language rule to imitate
C.

### Low-level execution has no hidden runtime work

Core language operations will not require garbage collection, implicit heap
allocation, exceptions, or a mandatory standard library. Freestanding programs
must remain possible. Features may provide safety checks only with documented
behavior and a freestanding failure contract; raw lower-level operations will
remain available when a kernel needs direct control.

These rules govern semantic cost, but they do not promise optimized assembly by
themselves. Code-generation quality, register allocation, and optimization are
separate compiler milestones.

### Literals expose bytes without a runtime string type

Text literals encode UTF-8 without an implicit zero; byte literals express
arbitrary byte sequences; `c` literals explicitly request UTF-8 plus a trailing
zero and reject embedded zeros. All three produce existing fixed `u8` arrays.
They are read-only static places, but copying their values can initialize
mutable arrays. Arrays still never decay implicitly to pointers.

The compact `b"..."`, `c"..."`, and `b'...'` spellings draw on modern systems
language conventions, particularly Rust, without importing its string,
borrowing, or character types. A Unicode character is an existing `u32`
scalar; a byte character is an existing `u8` scalar. Fixed types make their
meaning independent of destination context. Unicode scalars and UTF-8 bytes
remain explicitly different concepts.

Explicit termination separates ordinary text from zero-terminated API
conventions. Exact two-digit hex escapes avoid greedily consuming following
hexadecimal-looking text. Text literals validate Unicode; byte literals retain
access to every byte value. Neither rule adds runtime encoding work or claims
that ordinary mutable arrays stay valid text.

`[_]T` infers the outer length of a declaration from a literal/repetition,
so programmers need not count UTF-8 bytes manually. It retains the explicit
element type. Inference preserves layout and applies only to declarations.

`len(array)` exposes the outer count already present in the static type.
It accepts mutable arrays because the count cannot change. Treating the
operand as unevaluated avoids aggregate copies and hidden effects in type
expressions. It also lets a program ask for `len(*p)` when `p` points to an
array without accessing memory. Pointers to individual elements still have
no recoverable count. A slice carries its own count, so len on a slice evaluates the descriptor at runtime.

The compiler may pool literal bytes, so address identity is not a string
comparison mechanism. The core library provides byte operations. Programs manage allocation and text encoding explicitly.

### For loops reuse existing statements and lexical scopes

The familiar `for (initializer; condition; update)` structure provides counted
iteration without requiring new arithmetic operators or a runtime iterator
protocol. Conditions remain strictly Boolean. Headers reuse existing simple
statements, including explicit memory operations, rather than acquiring a
different expression-statement rule. Only the initializer may declare a name.

The loop owns its initializer scope; the braced body is an ordinary child scope.
This keeps shadowing consistent with other blocks and prevents body-local names
from changing the meaning of the update. `continue` targets the update, while
`break` exits without executing it. Omitting the condition explicitly expresses
an unconditional loop and participates in return-path checking.

No comma operator, assignment expressions, `++`/`--`, or optional braces are
needed for this feature. Code generation uses labels and jumps with the existing
stack/call machinery; no iterator object, allocation, or calling-convention
change is involved.

## Hosted language and compiler decisions

### Give values useful names without hiding conversions

A transparent alias resolves in the file scope that declares it. Local
shadowing at a use site cannot change the layout of an aliased type.
The resolved type determines compatibility across source units. A named
enum instead introduces a distinct type. Its ordered member list matters
at the interface because reordering the names changes their numeric values.

### Select one switch arm

The selector is bound once so a call or memory read cannot repeat for
each comparison. Mutually exclusive braced arms give every case a lexical
scope. There is no implicit fallthrough and no new loop target. A break
or continue in a switch refers to the enclosing loop.

### Separate code addresses from data addresses

A function pointer records a MyLang signature including its result type.
The compiler resolves `fnref` against a function and checks the callee and
arguments at `invoke`. Evaluating the callee first matters when an argument
changes a global dispatch slot. Static tables of references need no heap
allocation. Cross-ABI callbacks would also need argument adaptation and a
platform entry convention, which are outside the hosted contract.

### Borrow bounded storage explicitly

A view of an addressable array borrows its original elements. Subviews
retain the parent's element permissions. A range is valid when the start
does not exceed the length and the count does not exceed the remaining
length. This avoids overflow in the check for a large start or count.
An empty range at the end is valid. The descriptor can be copied without
copying data. The caller must keep the original storage alive. A successful
bounds check cannot establish that the address is still valid.

### Keep a reference path through the backend

The default `-O0` path generates assembly from the checked syntax tree.
Its IR dump shows the corresponding control flow. At `-O1`, the backend
and IR printer use the optimized graph. Direct scalar definitions may
disappear only if their values are dead and their evaluation can safely
be removed. The [IR notes](docs/IR.md) explain what happens to calls,
trapping operations, aliases and values at branch joins.

## Open design questions

The direction above intentionally leaves these details unresolved until their
implementation milestone:

- the exact rules and failure behavior of checked numeric conversions and any
  future checked pointer construction;
- dedicated null syntax and pointer-difference semantics;
- value-size queries and any broader array inference;
- whether raw/multiline strings or interpolation justify additional syntax;
- any future aggregate/pointer constexpr values and compile-time function execution;
- whether unions need explicit layout and active-member rules.
- whether modules/imports should sit above explicit linkage declarations, and
  what visibility model they use across separately compiled source units;
- the syntax and layout policy for packed data and foreign representations;
- the explicit syntax and safety boundaries for inline assembly, symbol names,
  section placement, alignment, and special function-entry attributes;
- whether the compiler should diagnose escaping borrows.
- the spelling and scope of any future `unsafe` regions.

## Temporary implementation boundaries

- Globals support compile-time integer, Boolean, pointer, array, and structure
  values, including relocatable addresses of local or imported globals and
  static subobjects. Imports and exports use the MyLang data-layout contract;
  foreign data layouts are not implemented.
- Win64 imports support scalar signatures only. Win64 exports and foreign
  aggregate ABI rules are not implemented.
- Hosted output relies on Clang/LLD to assemble and link textual assembly.
- The internal calling convention is not a Windows foreign-function interface.
- Diagnostics stop at the first error. Check and build show context when available.
- Optimization is intraprocedural. Debug information is unavailable.

These are engineering milestones, not desired permanent restrictions on the
language.
