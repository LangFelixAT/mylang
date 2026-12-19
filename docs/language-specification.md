# MyLang 1.0 language specification

This document describes the language implemented by the current compiler.
See the [language history](history.md) for earlier versions and the
[calling convention](calling-convention.md) for machine-level details.

## Source text and tokens

Source files are UTF-8 text. Whitespace separates tokens but is otherwise
insignificant. `//` begins a comment that continues through the end of the line.

Identifiers begin with `_` or an alphabetic Unicode character. Later characters
may also be Unicode alphanumeric characters. The reserved words are `i8`, `u8`,
`i16`, `u16`, `i32`, `u32`, `i64`, `u64`, `bool`, `true`, `false`, `if`,
`else`, `while`, `for`, `break`, `continue`, `return`, `struct`, `extern`, `export`,
`const`, `constexpr`,
`bitcast`,
`widen`, `truncate`, `to_address`, `from_address`, `ptrcast`, `sizeof`,
`alignof`, `len`, `volatile_load`, `volatile_store`, `atomic_load`, `atomic_store`,
`atomic_exchange`, `atomic_compare_exchange`, `atomic_fetch_add`,
`atomic_fetch_sub`, `atomic_fetch_and`, `atomic_fetch_or`, `atomic_fetch_xor`,
`compiler_fence`, `thread_fence`, `relaxed`, `acquire`, `release`, `acq_rel`,
`seq_cst`, `alias`, `enum`, `switch`, `case`, `default`, `fnptr`, `fnref`, `invoke`
and `slice`. The built-in `view(...)` is contextual. A variable or field may be
named `view`, but a function cannot use that name.

Quoted literals begin and end on the same source line. Double quotes produce
byte arrays; single quotes produce fixed-type integer character values.
Immediately adjacent `b` and `c` prefixes select the forms described below.
These prefixes are not reserved identifier words. External/exported ABI names
still require an ordinary double-quoted string without escape sequences.

An integer literal represents a value from `0` through `18446744073709551615`
(`2^64 - 1`). Decimal literals use ASCII digits, hexadecimal literals begin
with `0x` or `0X`, and binary literals begin with `0b` or `0B`. Hexadecimal
digits are case-insensitive. `_` may appear as a separator between two digits;
separators cannot follow a prefix, repeat, or end a literal. Leading zeroes do
not select an octal base. A literal's original spelling is retained for
diagnostics, while its concrete type is determined during semantic analysis.

## Grammar

```text
program              = { top_level }, EOF;
top_level            = struct_definition | function
                     | alias_declaration | enum_declaration
                     | constant_declaration
                     | global_variable_declaration
                     | external_global_declaration
                     | exported_global_definition
                     | external_function_declaration
                     | exported_function_definition;
alias_declaration    = "alias", IDENTIFIER, "=", type, ";";
enum_declaration     = "enum", IDENTIFIER, "{", IDENTIFIER,
                       { ",", IDENTIFIER }, [ "," ], "}";
struct_definition    = "struct", IDENTIFIER, "{",
                       { struct_field }, "}";
struct_field         = type, IDENTIFIER, ";";
function             = type, IDENTIFIER, "(",
                       [ parameter_list ], ")", block;
external_function_declaration =
                       "extern", STRING, type, IDENTIFIER, "(",
                       [ parameter_list ], ")", ";";
exported_function_definition =
                       "export", STRING, type, IDENTIFIER, "(",
                       [ parameter_list ], ")", block;
type                 = "const", type | "*", type | array_type | scalar_type
                     | IDENTIFIER | function_pointer | "slice", "<", type, ">";
function_pointer     = "fnptr", "(", [ type, { ",", type } ], ")", ":", type;
array_type           = "[", (expression | "_"), "]", type;
scalar_type          = "i8" | "u8" | "i16" | "u16"
                     | "i32" | "u32" | "i64" | "u64" | "bool";
parameter_list       = parameter, { ",", parameter };
parameter            = type, IDENTIFIER;
global_variable_declaration =
                       type, IDENTIFIER, "=", expression, ";";
external_global_declaration =
                       "extern", STRING, type, IDENTIFIER, ";";
exported_global_definition =
                       "export", STRING, type, IDENTIFIER, "=",
                       expression, ";";

block                = "{", { statement }, "}";
statement            = variable_declaration | assignment_statement
                     | constant_declaration
                     | call_statement | volatile_load_statement
                     | volatile_store_statement
                     | atomic_expression_statement
                     | atomic_store_statement | fence_statement
                     | block | if_statement | switch_statement
                     | while_statement | for_statement | return_statement
                     | break_statement | continue_statement;
variable_declaration = type, IDENTIFIER, "=", expression, ";";
constant_declaration = "constexpr", type, IDENTIFIER, "=", expression, ";";
assignment_statement = expression, "=", expression, ";";
call_statement       = call_expression, ";";
volatile_load_statement = volatile_load_expression, ";";
volatile_store_statement = volatile_store_action, ";";
volatile_store_action = "volatile_store", "(", expression, ",", expression, ")";
atomic_expression_statement = atomic_load_expression, ";"
                     | atomic_exchange_expression, ";"
                     | atomic_compare_exchange_expression, ";"
                     | atomic_fetch_expression, ";";
atomic_store_statement = atomic_store_action, ";";
atomic_store_action  = "atomic_store", "(", expression, ",",
                       expression, ",", memory_order, ")";
fence_statement      = fence_action, ";";
fence_action         = ("compiler_fence" | "thread_fence"), "(",
                       memory_order, ")";
if_statement         = "if", "(", expression, ")", block,
                       [ "else", (if_statement | block) ];
switch_statement     = "switch", "(", expression, ")", "{", case_clause,
                       { case_clause }, [ "default", ":", block ], "}";
case_clause          = "case", expression, ":", block;
while_statement      = "while", "(", expression, ")", block;
for_statement        = "for", "(", [ for_initializer ], ";",
                       [ expression ], ";", [ for_action ], ")", block;
for_initializer      = type, IDENTIFIER, "=", expression
                     | "constexpr", type, IDENTIFIER, "=", expression
                     | for_action;
for_action           = expression, "=", expression
                     | call_expression | volatile_load_expression
                     | volatile_store_action | atomic_store_action | fence_action
                     | atomic_load_expression | atomic_exchange_expression
                     | atomic_compare_exchange_expression | atomic_fetch_expression;
return_statement     = "return", expression, ";";
break_statement      = "break", ";";
continue_statement   = "continue", ";";

expression           = logical_or;
logical_or           = logical_and, { "||", logical_and };
logical_and          = bitwise_or, { "&&", bitwise_or };
bitwise_or           = bitwise_xor, { "|", bitwise_xor };
bitwise_xor          = bitwise_and, { "^", bitwise_and };
bitwise_and          = equality, { "&", equality };
equality             = comparison, { ("==" | "!="), comparison };
comparison           = shift, { ("<" | "<=" | ">" | ">="), shift };
shift                = additive, { ("<<" | ">>"), additive };
additive             = term, { ("+" | "-"), term };
term                 = unary, { ("*" | "/" | "%"), unary };
unary                = ("-" | "~" | "!" | "&" | "*"), unary | postfix;
postfix              = primary, { ".", IDENTIFIER
                     | "[", expression, "]" };
primary              = INTEGER | "true" | "false" | IDENTIFIER
                     | STRING | BYTE_STRING | C_STRING
                     | CHARACTER | BYTE_CHARACTER
                     | array_literal
                     | call_expression | struct_literal
                     | IDENTIFIER, ":", ":", IDENTIFIER
                     | "fnref", "(", IDENTIFIER, ")"
                     | "view", "(", expression, [ ",", expression, ",", expression ], ")"
                     | conversion_expression | layout_query | length_query
                     | volatile_load_expression
                     | atomic_load_expression
                     | atomic_exchange_expression
                     | atomic_compare_exchange_expression
                     | atomic_fetch_expression
                     | "(", expression, ")";
call_expression      = IDENTIFIER, "(", [ argument_list ], ")"
                     | "invoke", "(", expression, { ",", expression }, ")";
struct_literal       = IDENTIFIER, "{", [ field_initializer_list ], "}";
field_initializer_list = field_initializer, { ",", field_initializer },
                         [ "," ];
field_initializer    = IDENTIFIER, ":", expression;
array_literal        = "[", [ array_elements | array_repetition ], "]";
array_elements       = expression, { ",", expression }, [ "," ];
array_repetition     = expression, ";", expression;
conversion_expression = (("bitcast" | "widen" | "truncate"
                          | "from_address" | "ptrcast"),
                          "<", type, ">", "(", expression, ")")
                      | "to_address", "(", expression, ")";
length_query         = "len", "(", expression, ")";
layout_query         = ("sizeof" | "alignof"), "<", type, ">", "(", ")";
volatile_load_expression = "volatile_load", "(", expression, ")";
atomic_load_expression = "atomic_load", "(", expression, ",",
                         memory_order, ")";
atomic_exchange_expression = "atomic_exchange", "(", expression, ",",
                             expression, ",", memory_order, ")";
atomic_compare_exchange_expression =
                       "atomic_compare_exchange", "(", expression, ",",
                       expression, ",", expression, ",", memory_order,
                       ",", memory_order, ")";
atomic_fetch_expression = ("atomic_fetch_add" | "atomic_fetch_sub"
                        | "atomic_fetch_and" | "atomic_fetch_or"
                        | "atomic_fetch_xor"), "(", expression, ",",
                          expression, ",", memory_order, ")";
memory_order         = "relaxed" | "acquire" | "release" | "acq_rel"
                     | "seq_cst";
argument_list        = expression, { ",", expression };
```

Binary operators associate from left to right. Operator precedence from
tightest to loosest is unary `-`/`~`/`!`/`&`/`*`, `*`/`/`/`%`, `+`/`-`,
`<<`/`>>`, `<`/`<=`/`>`/`>=`, `==`/`!=`, `&`, `^`, `|`, `&&`, then
`||`. Unary
operators associate from right to left. Operands and arguments are evaluated
from left to right. The right operand of `&&` or `||` is evaluated only when
required to determine the result.

## Types and values

For each `N` in 8, 16, 32, and 64, `iN` is a signed two's-complement integer
type containing values from `-2^(N-1)` through `2^(N-1) - 1`, while `uN` is
an unsigned integer type containing values from `0` through `2^N - 1`.
Arithmetic wraps modulo `2^N`, where `N` is the concrete type's width.

An integer literal receives a concrete integer type from its destination or
integer-expression context. This includes variable declarations, assignments,
returns, arguments, and an adjacent concrete integer operand. A literal without
a concrete integer context defaults to `i64`. A literal that does not fit its
resolved type is an error. Unary `-` is part of a negative literal's expression,
so a signed minimum such as `-128` is valid in `i8` context even though the
positive magnitude `128` alone is not.

Character literals have fixed types: `'A'` is `u32` and `b'A'` is `u8`.
Unlike contextual integer literals, they do not implicitly adopt a destination
integer type. Ordinary explicit conversions apply.

The language provides no built-in target-sized integer aliases. On its sole x86-64
target, object sizes, lengths, alignments, array indices, and numerical addresses
use `u64`; signed address offsets use `i64`. A future target with another pointer
width may motivate additional types, but does not change these fixed-width types.

Binary `+`, `-`, `*`, `/`, and `%` require operands of the same integer type and
produce that type. Unary `-` requires an integer, preserves its type, and wraps
at that width; unsigned negation is valid. Concrete integer values of different
types never convert or mix implicitly.

Unsigned `/` and `%` use ordinary quotient and remainder. Signed division
truncates toward zero, and a nonzero remainder has the dividend's sign. Division
by zero traps and is never undefined behavior. For a signed type's minimum value
`MIN`, `MIN / -1` produces `MIN` and `MIN % -1` produces zero. For nonzero
`b`, these rules
preserve `a == (a / b) * b + a % b` under the language's wrapping arithmetic.

`<`, `<=`, `>`, and `>=` require operands of the same integer type and produce
`bool`. They perform signed ordering for `iN` and unsigned ordering for `uN`.

`&`, `^`, and `|` require operands of the same integer type and produce that
type. They operate independently on every representation bit. Unary `~`
requires an integer operand, flips every bit within that operand's width, and
preserves its type. These operators accept every integer type but not `bool`.

`<<` and `>>` require an integer left operand and a `u64` shift count. The
result has the left operand's type. Left shift discards high bits and inserts
zero low bits. Right shift inserts zero high bits for unsigned types and copies
the sign bit for signed types.

For a count greater than or equal to the left operand's width, left shift and
unsigned right shift produce zero. Signed right shift produces zero for a
nonnegative value and `-1` for a negative value. This behavior is part of the
language and does not inherit x86-64's modulo-64 count masking.

`bitcast<T>(value)` requires `T` and the operand to be integer types of the same
width. It preserves every representation bit and produces `T`. The target type
does not provide context to an integer literal operand; such a literal defaults
to `i64` as it would without the bitcast. The operand is evaluated exactly
once.

`widen<T>(value)` requires integer source and target types, a strictly wider
target, and a target range containing every source value. It is therefore
lossless. For example, `u16` can widen to `u32`, `i32`, `u64`, or `i64`, while
`i16` can widen to `i32` or `i64` but not to an unsigned type.

`truncate<T>(value)` requires integer source and target types and a strictly
narrower target. It retains the low `N` representation bits, where `N` is the
target width, then interprets those bits as `T`. Signedness does not otherwise
affect truncation. Like `bitcast`, neither conversion target contextually types
its operand, and each operand is evaluated exactly once.

`bool` has the values `true` and `false`, represented as `1` and `0`. There is no
implicit conversion between `bool` and an integer type. Unary `!` requires
`bool` and inverts it. `&&` and `||` require `bool` operands and produce `bool`;
`&&` skips its right operand when the left is `false`, while `||` skips it when
the left is `true`.

`==` and `!=` require matching integer, Boolean, or pointer operands and produce
`bool`. Structure and array equality are deliberately not implicit. Variable
initializers, assignments, arguments, and returned values must match their
destination value type, with the immediate pointer permission reduction
described below as the only implicit pointer conversion.

## Named compile-time values

`constexpr T name = expression;` defines a typed compile-time value rather
than an object. `T` must be an unqualified fixed-width integer type or `bool`.
The initializer is required, must match that type, and must evaluate during
compilation using the existing scalar constant-expression rules. Contextual
literals, overflow, shifts, explicit conversions, and short-circuit evaluation
behave as they do in other constant expressions.

```text
constexpr u64 BUFFER_SIZE = 256;
constexpr u64 DOUBLE_SIZE = BUFFER_SIZE * 2;
const [BUFFER_SIZE]u8 zeros = [0; BUFFER_SIZE];
```

Named values can appear in runtime expressions, global initializers, other
constexpr initializers, array lengths, and repetition counts. They retain their
declared types: a constexpr `i64` does not implicitly become `u64` just because
its value fits. There is no stack slot, static object, address, or linker symbol
for a constexpr declaration. Assigning to it, taking its address, importing or
exporting it, and declaring constexpr functions are not supported.

Top-level constexpr names are visible throughout their source unit, independent
of declaration order. They share the top-level value namespace with globals
and functions; duplicate names are errors. Constants and struct layouts may
depend on each other only when the dependency graph is acyclic. Cycles are
rejected, including dependencies mentioned in short-circuited branches.
Every declaration is checked even if unused.

Local constexpr declarations follow ordinary lexical scope. They become visible
after their initializer, may refer to earlier local constexpr names, and may
shadow outer names. The initializer sees an existing outer binding of the same
name, not the new binding. Variables, parameters, and constexpr names cannot
duplicate one another within a scope. A runtime binding that shadows a constexpr
name cannot be used as a compile-time value. Type expressions use the bindings
visible at their source occurrence, unaffected by later shadowing.

Reading ordinary variables (even const ones), calling functions, dereferencing
pointers, and volatile/atomic accesses remain forbidden in constant expressions.
Short-circuiting skips evaluation, not syntax/type validation. Pure absolute
address conversions may produce a known scalar integer; a symbolic address
requiring linker relocation cannot be a constexpr value. Pointer and aggregate
constexpr values and compile-time execution of user functions remain future work.

## Const storage and pointer permissions

`const T` qualifies storage of type `T` as read-only. It may appear on local
variables, parameters, globals, struct fields, and within pointer/array types:

```text
const i64 answer = 42;         // read-only integer object
*const i64 view = &answer;     // mutable pointer to a read-only integer
const *i64 fixed = &value;     // read-only pointer to a writable integer
const *const i64 both = &answer;
```

Reading an object produces its value without its outer storage qualification.
Nested pointer permissions remain part of that value's type. A const scalar or
aggregate may therefore initialize a new mutable value copy. Ordinary locals
still require initializers, and a const local initializer may execute at
runtime. A const parameter protects the callee's private parameter copy, not
the caller's argument; argument compatibility ignores that outer const.
Function return types cannot have outer const, since a returned value does not
qualify its destination storage. Returning a pointer such as `*const T` is
supported.

Qualification propagates from a const struct or array to its fields or elements,
including nested aggregates, but stops at a pointer's target. For example,
a const struct containing `*i64 p` cannot replace `p` but can write through it.
Explicit const fields must be initialized and cannot later be assigned. A
whole-aggregate assignment is also rejected if it would overwrite any const
subobject; initializing, passing, and returning complete value copies remain
valid. Other writable fields may still be assigned.

Repeated const is idempotent. Array element qualification is normalized:
`[N]const T` and `const [N]T` mean the same thing, recursively through nested
arrays but not through pointers. This distinguishes `const [N]*T` (read-only
pointer elements) from `[N]*const T` (writable pointers to read-only targets).
Const does not change size, alignment, offsets, or object representation.

Address-taking requires addressable storage, not writable storage: `&` preserves
the complete qualified place type. Dereference, pointer indexing, and pointer
offsets retain pointee permissions. Assignments and all writes through pointers
require writable storage. `volatile_load` and `atomic_load` accept read-only
integer or pointer storage and produce ordinary values; volatile/atomic stores,
exchanges, compare-exchanges, and fetch operations require writable targets.
All existing width, alignment, and memory-order rules still apply.

A pointer may implicitly reduce its immediate pointee permission: `*T` can
initialize `*const T`, with the remaining type exactly unchanged. This applies
to initialization, assignment, arguments, and returns. Equality also accepts
operands where either pointer can undergo this reduction to match the other.
Permission cannot implicitly increase, and recursive qualification conversions
are not supported: `**T` cannot become `**const T` or `*const *const T`.
The immediate conversion `**T` to `*const *T` is valid.

`ptrcast` cannot discard immediate const. Reinterpreting an unqualified
pointee's shape is permitted only when neither that source nor target shape
contains nested const, including through struct fields, arrays, or pointers.
Otherwise the unqualified pointee types must be identical. This conservative
rule prevents ordinary reinterpretation from bypassing const fields or nested
pointer permissions. Integer and pointer conversion targets cannot themselves
have outer const; nested pointer qualification is supported.

Const is neither ownership nor a promise of non-aliasing. A read-only view of
mutable data may observe changes made through another writable pointer.
`to_address` still exposes all address bits and `from_address` explicitly
constructs the requested pointer type; the integer carries no permission
metadata. Such raw address round trips can bypass const checking, and writes
into physically read-only memory may fault. Const does not introduce C-style
aliasing/provenance assumptions, a memory-safety guarantee, or runtime checks
for local writes.

Const globals use the normal constant-initializer and linkage rules. A const
object is not a named compile-time value: even a const global's name cannot be
read by another global initializer. Use `constexpr` for a named compile-time
value instead. Top-level const globals occupy read-only static storage, including
zero-filled objects and objects with relocatable addresses. Mutable globals
containing individual const fields retain writable storage for their other
fields. Imports and exports must agree on nested permissions and global storage
qualification as well as layout; the linker does not verify this contract.

## Text, byte, and character literals

| Form | Value type | Encoding and termination |
| --- | --- | --- |
| `"Hello"` | `[5]u8` | UTF-8 bytes, no implicit terminator |
| `b"Hello"` | `[5]u8` | ASCII characters and explicit arbitrary byte escapes |
| `c"Hello"` | `[6]u8` | UTF-8 bytes followed by exactly one added zero |
| `'ä'` | `u32` | One Unicode scalar value, here 228 |
| `b'A'` | `u8` | One ASCII character or escaped byte, here 65 |

Source characters in text strings and Unicode character literals must be valid
Unicode scalar values (0 through U+10FFFF, excluding U+D800 through U+DFFF).
No Unicode normalization is performed. A character literal must decode to
exactly one scalar, not necessarily one displayed character. Direct characters
in byte strings/characters must be ASCII; arbitrary bytes use `\xNN`.
For example, `"ä"` is the two bytes `0xC3, 0xA4`, while `'ä'` is one
four-byte `u32` value, not UTF-8 data.

Supported escapes are `\\`, `\"`, `\'`, `\n`, `\r`, `\t`, `\0`,
`\xNN`, and `\u{H...}`. Hexadecimal byte escapes consume exactly two ASCII hex
digits; a following hex digit is an ordinary subsequent character.
In text strings and Unicode character literals, `\xNN` must be ASCII
(00 through 7F). Unicode escapes contain one to six hex digits and must identify
a valid scalar; byte literals reject Unicode escapes. Unknown, malformed, or
truncated escapes, raw line breaks, and empty/multi-value character literals
are errors. Escaped line breaks are data, not source continuations.

`c` strings reject embedded zero bytes, including escaped zeros, before adding
their trailing zero. Ordinary and byte strings may contain zeros. Thus `""`
and `b""` contain zero bytes, while `c""` contains one zero byte. All lengths
count encoded bytes, including the `c` terminator, not Unicode scalars or
displayed characters. There is no implicit concatenation, raw/multiline string
syntax, or interpolation.

Every string literal is an addressable `const [N]u8` place with static lifetime.
Reading it produces an ordinary `[N]u8` value, following existing const-copy
rules. Literal storage cannot be written through ordinary typed operations;
initializing or assigning a writable array copies the complete bytes.

```text
[_]u8 editable = "abc";
editable[0] = b'A';
const [_]u8 message = "Hällo"; // Six UTF-8 bytes, inferred.
*const u8 pointer = &c"Hello"[0];
*const [3]u8 whole_array = &"abc";
```

Identical byte sequences may share backing storage, including across literal
spellings; literal addresses have no uniqueness guarantee. No allocation,
runtime encoding, or initialization function is required. Arrays do not decay
to pointers, and pointers do not carry lengths or guarantee termination.
`&""[0]` is invalid because the array is empty; `&""` may address the
zero-sized array itself.

String values are valid constant aggregate initializers. Character literals
and direct string-literal indexing by a constant `u64` expression may be used
in scalar constant expressions; an evaluated out-of-bounds index is an error.
Addresses of literals and statically selected bytes may initialize symbolic
pointers/addresses, using the same relocation rules as globals.
Named aggregate constexpr values are still unsupported.

Encoding validation applies to the literal, not future values of its type:
mutable byte arrays need not remain UTF-8, and ordinary `u32` arithmetic need
not preserve Unicode scalar validity. Text algorithms and runtime string
abstractions remain library responsibilities.

## Structures and layout

A `struct` declaration introduces a nominal type. Two separately declared
structures are different types even when they contain identically named and
typed fields. Structure names may be used anywhere a type is accepted, and
definitions may refer to structures declared elsewhere in the same source file.
Across independently compiled source units, matching structure declarations
remain separately checked nominal types; an external MyLang signature using
them is an explicit promise that their definitions and layouts agree. The
linker cannot validate that promise.

A structure must contain at least one field, and field names are unique within
the structure. A structure may contain another structure by value. Direct or
indirect recursive containment by value is rejected because it would have no
finite size; recursion through a pointer is permitted.

A structure literal names every field:

```text
Pair pair = Pair { left: 20, right: 22 };
```

Initializers may appear in any order and are evaluated from left to right in
source order. Every declared field must appear exactly once, and each value must
be compatible with its field type under the initialization rules above.

Field access uses postfix `.` and may chain. If the base is a place, the field
is also a place, so it may be addressed, or assigned when writable. Parentheses make pointer
field access explicit: `(*pointer).field` is supported, while `->` is not
currently separate syntax.

Structures have value semantics. Declaration, assignment, argument passing, and
returning a structure copy its complete value; mutating the destination does not
mutate the source. Structure equality is not defined.

Fields are laid out in declaration order. Each field begins at the next offset
satisfying that field type's natural alignment. Padding may therefore occur
between fields, and the final size is rounded up to the structure's maximum
field alignment so consecutive array elements remain correctly aligned.
Nested structures use their own completed size and alignment. This natural
x86-64 layout is deterministic but is not yet a stable foreign or packed layout.

## Fixed-size arrays

`[N]T` is an array containing exactly `N` values of type `T`. The length is part
of the type, so `[2]i64` and `[3]i64` are different types. Array syntax is
recursive and composes with pointers and other arrays.

Array lengths and repetition counts are constant expressions of type `u64`,
not just integer tokens. Unsuffixed literals receive `u64` context. Counts may
use constexpr names, layout queries and array-length queries. They cannot
read runtime variables or ordinary const objects. There are no variable-length runtime arrays. Count arithmetic
follows the normal wrapping `u64` rules.

```text
[4]i64 values = [0; 4];
*[4]i64 pointer_to_array = &values;
[4]*i64 array_of_pointers = [&values[0]; 4];
[2][4]i64 rows = [[0; 4]; 2];
```

An initialized local or global declaration may use `[_]T` to infer the outer
array length from a string literal, explicit array literal, or repetition
initializer. Parentheses around the initializer do not change this. The element
type remains explicit, and the resolved type is an ordinary fixed array:

```text
[_]i64 numbers = [20, 22];        // [2]i64
const [_]u8 text = "Hällo";       // const [6]u8
[_][2]u8 rows = ["ab", "cd"];     // [2][2]u8
[_]u8 repeated = [0; 2 + 2];     // [4]u8
```

Inference is not allowed in fields, parameter/return types, extern
declarations, layout/conversion queries, nested array dimensions, or behind
pointers. Inference from another array variable or a call is not yet supported.
An explicit length requires an exact match: strings are never silently padded
or truncated. `_` alone inside type brackets denotes inference, even if an
identifier named `_` exists; `[_ + 0]T` can use that identifier as an expression.
Repetition counts retain ordinary expression rules.

### Array length

For a fixed-size array, optionally const, `len(expression)` is a constant
expression of type `u64`. For `[N]T`, the result is `N`, including zero.
[Slice lengths](#checked-borrowed-slices) use runtime evaluation. It counts outer elements independently of byte size.
String literals count their encoded bytes, including the final zero of
a `c` literal. A bare array literal lacks a destination type here. Bind it
to a typed array first. Pointers carry no length. A pointer to an array
requires explicit dereference.

```text
const [_]u8 label = "é";
constexpr u64 BYTES = len(label);   // 2
[3][BYTES]u8 grid = [[0; BYTES]; 3];
[len(grid)]u8 flags = [0; len(grid)];
constexpr u64 WIDTH = len(grid[0]); // 2
```

For an array length query, the compiler type-checks the operand in its lexical scope, including call
arguments, access permissions and known array bounds. It never evaluates
the operand. No call, pointer load, volatile or atomic operation, dynamic
bounds check or scalar arithmetic inside the operand executes. For example,
`len(make_array())` depends only on the checked return type. The ordinary
rules for compile-time constants still apply to any embedded type syntax.
Forward references to top-level declarations are valid. Cycles in signatures,
global types, layouts or named constants are diagnosed.

### Array literals and access

An explicit literal provides exactly one expression per element:

```text
[4]i64 values = [10, 20, 30, 40];
```

A repetition literal evaluates its expression exactly once and copies the
result into every element:

```text
[128]u8 buffer = [0; 128];
```

The repetition count must equal the destination array length. Array literals
receive their array and element types from their destination context; every
element must be compatible with the element type under the initialization rules.
Elements of an explicit literal
are evaluated from left to right. Zero-length arrays are valid and use `[]` as
their explicit literal. A repetition with count zero still evaluates its value
once before performing zero copies.

Arrays use value semantics. Declarations, assignments, arguments, and returns
copy the complete array value, so later mutation of the destination does not
affect the source. Arrays never decay implicitly to pointers. An element address
must be requested explicitly, for example `&values[0]`.

Indexing uses postfix brackets and requires a `u64` index:

```text
u64 index = 2;
i64 value = values[index];
values[index] = 42;
*i64 pointer = &values[index];
```

An integer literal, constexpr name or direct `len(...)` index outside `0` through
`N - 1` is rejected during semantic analysis. A dynamic out-of-bounds index traps before memory is accessed; the
x86-64 backend currently emits `ud2` for that trap. If the array base is a
place, indexing produces a place, allowing assignment, address-of, nested
indexing, and chained struct-field access. Whole-array equality is not defined.

Elements are contiguous in increasing index order. The array's alignment is its
element type's alignment, and its size is `N` times the completed element size.
This naturally preserves padding within struct elements while adding no padding
between array elements. A zero-length array has size zero but retains its
element alignment so enclosing layouts remain deterministic.

## Compile-time layout queries

`sizeof<T>()` produces the number of bytes occupied by a value of complete type
`T`. `alignof<T>()` produces the byte alignment required by `T`. Both are
compile-time expressions of type `u64`; they evaluate no runtime operand and the
current backend emits their values as integer constants.

The queried type uses the ordinary recursive type grammar, so scalar, pointer,
array, nested-array, and nominal struct types are supported. Layout recursively
uses the size and alignment rules documented for those types. In particular,
`sizeof<[0]T>()` is zero while `alignof<[0]T>()` is `alignof<T>()`.

A `sizeof` result greater than `2^64 - 1` is a compile-time error rather than
being truncated. Every alignment supported by the current x86-64 target fits in
`u64`.

## Raw pointers and storage locations

`*T` is a raw pointer to `T`; pointer types may nest, as in `**i64`. On the
x86-64 target every pointer is an eight-byte machine address. Pointer values may
be stored in variables, passed as arguments, returned from functions, and
compared with `==` or `!=` when their types match, including the immediate
const permission reduction described above.

A pointer may be displaced with `pointer + offset` or `pointer - offset`, where
the left operand has type `*T` and the offset has type `i64` or `u64`. The offset
is measured in `T` elements: its numerical contribution is multiplied by the
completed size of `T`. The resulting 64-bit address wraps modulo `2^64`.
Arithmetic itself performs no validity, alignment, bounds, or allocation-origin
check, and the reversed form `offset + pointer` is not defined. Pointer-pointer
subtraction and relational pointer comparison are not currently available.

Postfix `pointer[index]` requires a `u64` index and is equivalent to
`*(pointer + index)`. Unlike array indexing, raw-pointer indexing is unchecked.
It produces a place even when the pointer expression is temporary, allowing
forms such as `from_address<*i64>(address)[0] = value;`. `index[pointer]` is not
defined.

Explicit conversions expose and construct pointer representations:

```text
u64 address = to_address(pointer);
*i64 restored = from_address<*i64>(address);
*u8 bytes = ptrcast<*u8>(restored);
```

`to_address` accepts any raw pointer and returns its exact address bits as
`u64`. `from_address<*T>` accepts exactly `u64` and returns a pointer with those
bits; every value, including zero and noncanonical or misaligned addresses, may
be constructed without accessing memory. `ptrcast<*U>` accepts a raw pointer,
preserves all address bits, and changes only its pointee type subject to the
const permission restrictions above. Conversion and
address arithmetic do not access memory and therefore do not fault by
themselves. There is no null literal yet; address zero can be constructed
explicitly with `from_address<*T>(0)`.

A storage location, or place, is an expression that identifies addressable
storage, which may be writable or const.
A variable name or string literal is a place, dereferencing a pointer produces a place, and
selecting a field from a structure place, indexing an array place, or indexing
a pointer produces a place. Unary
`&` accepts only a place of type `T` and produces `*T`; it rejects temporary
values such as arithmetic results and function-call results. Unary `*` accepts
`*T` and loads a `T` value when used as an expression. Because the dereference is
also a place, `*pointer = value;` stores a `T` value when that storage is writable.
Parentheses preserve whether an expression is a place.

An assignment evaluates its target address first and its value expression
second, each exactly once. The stored value must exactly match the place type.
Taking the address of a parameter addresses the callee's private parameter copy,
not the caller's original argument.

The language-visible sizes of `i8`, `u8`, and `bool` are one byte; `i16` and
`u16` are two bytes; `i32` and `u32` are four bytes; and `i64`, `u64`, and
pointers are eight bytes. Their natural alignments equal those sizes on
x86-64.
A typed pointer load or store accesses exactly the pointee width. Signed integer
loads sign-extend into the internal word-sized value form; unsigned and Boolean
loads zero-extend. Values written through `*bool` are the canonical bytes `0` or
`1`.

Raw pointers are unchecked typed addresses and carry no hidden lifetime or
allocation-origin provenance. Unless it can prove otherwise, the compiler must
assume that pointer accesses may alias the same memory, even across explicitly
converted pointer types. It does not apply C-style strict-
aliasing assumptions. An inaccessible address may cause a hardware fault, while
a stale address may access whatever storage currently occupies that address;
the compiler inserts no hidden validity checks. These ordinary accesses are
neither volatile nor atomic; those effects require explicit operations.

## Volatile memory access

`volatile_load(pointer)` performs exactly one observable read and returns the
pointee value. `volatile_store(pointer, value);` evaluates the pointer first,
then the value, each exactly once, and performs exactly one observable write.
The value must exactly match the pointee type. A volatile load may also be used
as a statement when its result is intentionally discarded.

The pointer must point to a fixed-width integer or another raw pointer.
`bool`, structures, and arrays are deliberately excluded: arbitrary hardware
bits need not form a canonical Boolean, while aggregate access would not define
one indivisible machine operation. The access width is the pointee width, from
one byte through eight bytes. Signed narrow loads sign-extend into the internal
value form; unsigned narrow loads zero-extend.

Every volatile access is an observable side effect. The compiler must not
remove, merge, duplicate, or invent one, and volatile accesses occur in source
order relative to one another. Volatile does not make an access atomic, provide
inter-thread synchronization, or insert a compiler or CPU memory fence. As with
ordinary pointer access, an invalid or misaligned address can fault when
accessed.

## Atomic memory access and fences

Atomic behavior is requested at each access rather than being a property of a
declared storage type. `atomic_load(pointer, order)` reads and returns the
pointee value. `atomic_store(pointer, value, order);` writes a value and returns
nothing. `atomic_exchange(pointer, value, order)` writes the value and returns
the previous one. `atomic_compare_exchange(pointer, expected, desired,
success_order, failure_order)` compares without spurious failure: if the stored
value equals `expected`, it replaces it with `desired`; in either case it
returns the value observed before the attempt. Comparing the returned value
with `expected` therefore determines success.

`atomic_fetch_add`, `atomic_fetch_sub`, `atomic_fetch_and`, `atomic_fetch_or`,
and `atomic_fetch_xor` atomically apply their named operation and return the
previous value. Fetch operations accept fixed-width integers. Load, store,
exchange, and compare-exchange accept fixed-width integers and raw pointers.
`bool` and aggregate values are excluded. All pointer and value operands are
evaluated once from left to right before alignment validation and the access.

Every atomic access is indivisible and participates in one modification order
for its addressed memory location. All concurrent accesses that conflict on a
location must use atomic operations; mixing an ordinary or volatile access
with a concurrent atomic or writing access has no language guarantee.
Operations on different locations receive additional ordering only from their
memory order or fences:

- `relaxed` supplies atomicity and per-location modification order only.
- `release` prevents earlier operations in the same thread from moving after
  the atomic operation.
- `acquire` prevents later operations in the same thread from moving before
  the atomic operation.
- `acq_rel` combines acquire and release behavior.
- `seq_cst` additionally participates in one total order of sequentially
  consistent operations.

A release operation synchronizes with an acquire operation that observes its
value or a value carried forward through its release sequence. Effects before
the release then happen before effects after the acquire. This relationship,
not atomicity alone, is what safely publishes other memory.

Loads allow `relaxed`, `acquire`, or `seq_cst`; stores allow `relaxed`,
`release`, or `seq_cst`; read-modify-write operations allow every order.
Compare-exchange applies its success order to a successful read-modify-write
and its failure order to the unsuccessful load. A failure order cannot contain
release behavior or be stronger than the success order. The allowed pairs are:
`relaxed/relaxed`, `acquire/relaxed|acquire`,
`release/relaxed`, `acq_rel/relaxed|acquire`, and
`seq_cst/relaxed|acquire|seq_cst`.

`compiler_fence(order);` constrains compiler reordering but emits no CPU fence.
`thread_fence(order);` constrains both compiler and machine-visible ordering.
Fences accept `acquire`, `release`, `acq_rel`, or `seq_cst`; a relaxed fence
would do nothing and is rejected.

Atomic accesses must be naturally aligned to their width. The x86-64 target
supports one-, two-, four-, and eight-byte atomic values, guarantees these
operations are lock-free, and traps with `ud2` before a dynamically misaligned
access. Invalid addresses can still cause a hardware fault. Atomic operations
are observable and may be used as statements when their result is discarded.

## Variables and scopes

Every variable declaration has an initializer. The initializer is evaluated
before the new name becomes visible. Parameters and variables are mutable by
default; `const` applies the storage rules above.

A plain or exported top-level integer, Boolean, pointer, array, or structure
definition creates a global variable with static storage duration, mutable
unless qualified `const`. Its
storage exists for the complete execution of the program. Its initializer must
be a compile-time expression with the declared type.

`extern "mylang" T name;` declares a global supplied by another linked object
and allocates no storage in the current source unit. `export "mylang" T name =
expression;` defines ordinary initialized storage and makes its exact,
unmangled name visible to other linked objects. A definition without `export`
is linker-private. All three forms produce ordinary typed places within their
source unit, so permitted reads, writes, address-taking, fields, indices, volatile
operations, atomics, and static address relocations behave uniformly.

`"mylang"` is currently the only data-linkage name. It specifies the symbol and
MyLang type/layout contract, not a function calling convention. The compiler
cannot verify that an external provider allocated a compatible object. Every
top-level name may be declared only once per source unit; an import and a
definition of the same name are therefore an error.

A scalar constant expression may recursively contain integer, character, and Boolean
literals, directly indexed string literals, and constexpr names; `-`, `~`, and `!`;
every scalar arithmetic, bitwise, shift,
comparison, equality, and logical operator; `bitcast`, `widen`, and
`truncate`; and `sizeof`, `alignof` or fixed-array `len`. It uses the same contextual typing,
wrapping, division, remainder, shift, comparison, conversion, and evaluation
rules as an ordinary runtime expression.

Both operands of `&&` and `||` must use constant-eligible syntax, but evaluation
still short-circuits. Consequently, a trapping operation in a skipped operand
does not prevent the expression from being a constant. An evaluated division
or remainder by zero is a compile-time diagnostic because it cannot produce a
stored value.

Reading a variable, calling a function, dereferencing a pointer, or performing
a volatile or atomic operation is not allowed in a constant expression. In
particular, neither a mutable nor a const global can initialize another by
reading its value. A constexpr name is a compile-time value rather than a
variable read, so it is permitted.

A static address expression may take the address of a global, a string literal,
or one of their statically selected subobjects. Field selection follows structure layout, and
an array subscript must itself be a constant `u64` value within the array.
The resulting pointer may use element-scaled `+` or `-` with a constant `i64`
or `u64` offset, `ptrcast`, `to_address`, and `from_address`. Consequently,
forward references, self-referential structures, pointers into global arrays
or structures, and exact pointer-to-`u64` representation round trips are valid
static initializers.

An address path cannot load through a pointer, so forms such as
`&pointer_global[0]` and `&*pointer_global` remain runtime expressions.
Pointer equality is also not evaluated at compile time because equality between
distinct linker symbols is not generally known before layout. `from_address`
may construct an absolute address from any constant `u64`, including zero.
Converting an absolute pointer back with `to_address` produces an ordinary
constant `u64`, which may use the complete scalar constant-expression family.
A symbolic `u64` address may be stored or converted back to a pointer, but
other integer operations on it are deferred because the linker cannot in
general evaluate arbitrary arithmetic over symbols.

An array literal is a constant expression when each of its element expressions
is constant. Explicit elements retain their ordinary left-to-right order. A
repetition expression is evaluated once and its immutable constant value is
copied into every element; a zero-count repetition still evaluates that source
once. A structure literal is constant when every named field initializer is
constant. Arrays and structures may nest recursively.

Static aggregate values use the ordinary array and natural structure layouts.
Integer fields use little-endian byte order on the current x86-64 target, and
every structure padding byte is initialized to zero. Symbolic addresses are
represented as a static-storage symbol plus a wrapped 64-bit byte addend and become
eight-byte linker relocations. A top-level const object is emitted in the
hosted Windows backend's read-only `.rdata` section, even if it is all zero or
contains relocations. For a mutable object, if its complete representation is zero
and contains no relocation, storage is reserved in `.bss`; otherwise its
complete representation, including zero padding and symbolic address slots, is
emitted in `.data`.

All globals are known while every initializer and function body is checked,
independent of source order. A local variable or parameter may shadow a global.
Global names must be unique, and a global and function cannot use the same
top-level name.

A function body owns the scope containing its parameters and outermost local
variables. Every standalone block and every `if`, `else`, `while`, and `for` body creates
a child lexical scope. A declaration may shadow a name from an outer scope, but
duplicate names in the same scope are errors. Names cease to be visible when
their scope ends.

Statements execute from top to bottom until control flow transfers elsewhere.

## Control flow

`if`, `while`, and explicit `for` conditions must have type `bool`.
`break` exits the nearest enclosing `while` or `for` loop.
`continue` begins the next condition check of a `while` loop; in a `for` loop,
it executes the update clause first, then checks the condition. Both are errors
outside a loop. Nested blocks and conditionals do not change the selected loop.

### For loops

```text
for (u64 i = 0; i < 10; i = i + 1) {
    if (i == 3) { continue; }
    if (i == 8) { break; }
}
```

The initializer executes once, before the first condition check. A false
condition exits without executing the body or update. After normal body
completion or a `continue`, the update executes once and the condition is
checked again. `break` and `return` skip the update.

Each header clause may be omitted independently. An absent initializer or update
does nothing; an absent condition means `true`. The two semicolons remain
required, so `for (;;) { ... }` is an unconditional loop. Braces around the
body remain mandatory, including for an empty body: `for (;;) {}`.

A header contains at most one initializer and one update action. Actions reuse
ordinary assignment, function-call, volatile/atomic, and fence statements, with
the header delimiter instead of a statement's trailing semicolon. The initializer
may alternatively declare one initialized variable (including `const`, pointer,
struct, and explicit/inferred array types), or one `constexpr` value. The update
cannot declare a name. Arbitrary discarded arithmetic expressions, comma-separated
actions/declarations, control-flow statements in headers, assignment expressions,
and increment/decrement operators are not introduced.

Every `for` creates a scope containing its initializer declaration, condition,
update, and body. The declared name becomes visible after its initializer, so
its initializer may refer to an outer binding of that name. The body creates
a nested scope, allowing ordinary shadowing; body-local names are not visible
in the condition or update. The initializer name is not visible after the loop.
Header declarations follow all existing const/constexpr/type rules, and every
clause and body is checked even when unreachable.

### Return-path checking

`return` immediately exits the current function. Its expression must have the
function's declared return type.

Execution must not be able to reach a function's closing brace. A function is
therefore valid when every reachable path returns or when a reachable path runs
forever. Omitted `for` conditions, literal `true`/`false`, and constexpr Boolean name conditions are
considered during this check; other conditions are treated conservatively as
potentially true or false. A
reachable `break` can make an otherwise infinite loop reach the following
statement.

Unreachable source is still parsed and checked for name and type errors.

## Functions and programs

Function names are unique and cannot be overloaded or collide with global
variable names. Calls may refer to functions defined or declared later, and
recursion is permitted. A call supplies exactly
one correctly typed argument per parameter. Structure and array arguments and
return values use complete value copies, including initialization of const
subobjects rather than reassignment of them. Calls
are expressions; a call may also be used as a statement when its result is
intentionally ignored. A volatile load or value-returning atomic operation may
likewise be a statement because the access itself is observable. Other
expressions cannot be statements.

An external declaration names a function whose body is supplied as a linker
symbol by separately assembled or compiled code. Its symbol name is the source
identifier without mangling. `extern "mylang"` selects the internal MyLang
calling convention, while `extern "win64"` selects the Windows x64
[calling convention](calling-convention.md).

Both forms participate in the same function namespace and type checking as a
definition. Within one unit a declaration and definition cannot share a name. Win64 signatures
support fixed-width integers, enums, `bool` and raw pointers. Structures,
arrays, slices and MyLang function pointers cannot cross this boundary
as direct parameters or return values. An external declaration cannot provide the
hosted `main` definition.

An ordinary function definition has internal linker visibility.
`export "mylang"` gives a definition external visibility under its exact,
unmangled source identifier while retaining the internal MyLang calling
convention. The body and calls within the same program otherwise behave exactly
like those of a private function. `"mylang"` is currently the only export ABI;
Win64 exports require a future Win64 function-entry implementation. `main` is
exported implicitly by the hosted contract and rejects a redundant explicit
export.

A hosted program contains exactly one parameterless function named `main` with
return type `i64` across all linked source units:

```text
i64 main() {
    return 42;
}
```

Its result becomes the hosted process exit status. Normal command-line
compilation requires that the compiled source unit define this entry point.
`--library` compiles a unit without requiring `main`; if that unit does define
`main`, its signature is still checked and the symbol is exported normally.

The assembly command processes one source unit. The check and build commands
can take several units with exactly one hosted entry point across the program
unless checking a library. Each unit is parsed and analyzed independently.
The driver then checks compatible public symbol kinds, signatures and layouts
across the supplied MyLang units before assembly or linking.
Private function and global symbols are local to their assembled object, so
their names may repeat in other units. `extern` and `export` exact-name symbols
form the only current cross-unit boundary; matching names, types, structure
definitions, layouts, and MyLang calling conventions are promises made by the
source because the assembler and linker do not type-check them. Static
initialization remains local and complete, so linking units introduces no
runtime initialization order.

## Diagnostics

Invalid input is rejected by the lexer, parser, or semantic analyzer before
assembly is emitted. Diagnostics with a source position use one-based `line:column` locations. Syntax
errors name tokens using their source spelling, and operator type errors point to
the responsible operator.

## Transparent type aliases

A file-level declaration such as `alias Row = [2]i64;` defines a second
spelling for a type. The right side must be a complete type expression.
Aliases share the type namespace with structures and may refer forward to
other types and constants. Counts use the file scope even when a local
constant shadows a name at a use site. Circular expansions, including through
pointers, are errors. Recursive structures still use nominal struct names.

Alias names disappear before ABI comparison and code generation. Aliases do
not remove const permissions or create overloads. They are local to each
source unit. The keyword `alias` is reserved from 1.0.

## Integer enums and switches

Declare an enum at file scope using `enum State { Waiting, Reading, Done }`.
Its members are distinct names such as `State::Reading`, numbered from zero
in declaration order. The representation is an unsigned 32-bit integer.
Like other machine integers these are open sets of values, allowing contextual
literals and same-type arithmetic. Distinct enum types and plain u32 require
explicit conversions. The member list is part of the MyLang interface.
An alias can name the type. Qualify members with the defining enum's name.

A switch uses `switch (value) { case State::Reading: { ... } default: { ... } }`.
The expression must yield an integer, enum or bool and runs once. Each case
requires a constant of that type. Duplicate values are errors. There must be
at least one case and at most one final default. Each body has its own scope
and exits the switch automatically. A missing default permits execution to
continue if no label matches. Break and continue target the enclosing loop.
The parser lowers switches to a scoped binding and conditional branches.
The keywords `enum`, `switch`, `case` and `default` are reserved from 1.0.

## Typed function pointers

A value of type `fnptr(i64, i64):i64` designates a MyLang function taking
two i64 arguments and returning i64. The result type must be unqualified.
Use `fnref(add)` to take the address of a declared MyLang function, including
an external MyLang declaration. A reference can initialize a global dispatch
table. Parameter and result types must match, with aliases expanded.

Use `invoke(target, x, y)` to call through a function pointer. The target
is evaluated once before the arguments, which are evaluated left to right.
The ordinary argument count and type rules apply. Matching function pointers
support runtime equality and inequality. Function pointers cannot be
dereferenced as data pointers or used as Win64 callbacks. No closure
environment is captured. See [callbacks.my](../examples/callbacks.my).
The words `fnptr`, `fnref` and `invoke` are reserved from 1.0.

## Checked borrowed slices

A `slice<T>` refers to a contiguous range in existing storage. Construct a
full slice with `view(array)` or a range with `view(source, start, count)`,
where source is an addressable array or a slice. Both bounds have type
`u64` and count is measured in elements. Evaluation proceeds once in source
order. A valid range requires `start <= len(source)` and
`count <= len(source) - start`. This permits an empty range at the end and
avoids overflow. For arrays, the compiler diagnoses invalid ranges it can establish
from integer literals, constexpr names and direct array-length queries.
Invalid dynamic ranges and out-of-range indices trap with `ud2`.

For a slice, `len(s)` evaluates its operand and returns a runtime `u64`.
Indexing with `s[i]` requires a `u64` below this length and accesses the
original element. A copy of the slice shares the same backing storage.
Const arrays yield read-only elements. A `slice<T>` may be copied into a
`slice<const T>`. This conversion cannot remove const or add it at arbitrary
depth. A `const slice<T>` freezes only the descriptor.

No allocation, reference counting or lifetime analysis occurs. Keep the
backing storage alive and stable for every access. Returning a view of a
local array or by-value array parameter leaves dangling storage. Bounds
checks cannot detect stale pointers or corruption through raw memory.
Descriptor fields are private. Raw pointers cannot supply a checked length.
A view cannot borrow a temporary array returned by a call. A view expression
and a slice length are ineligible for constant initialization.

See [the two-unit reduction](../examples/reduce/main.my) and its
[fold implementation](../examples/reduce/fold.my) for a borrowed input range
and a typed callback chosen by an enum switch.
