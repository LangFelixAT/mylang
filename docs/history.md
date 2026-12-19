# MyLang language notes

This document records how the language evolved. The consolidated current
rules live in the [language specification](language-specification.md). See the
[calling convention](calling-convention.md) and [design decisions](design.md)
for implementation details and rationale.

## Goals

- Compile directly to readable x86-64 assembly.
- Support hosted programs first and freestanding programs later.
- Provide fixed-width values and predictable memory layout.
- Make operating-system and hardware programming possible without a required
  runtime.
- Keep unsafe operations explicit when pointers and direct memory access arrive.

## Version 0

The first implementation supports only:

- the `i64` type;
- integer literals;
- `+`, `-`, and `*` expressions;
- parentheses;
- functions without parameters;
- `return` statements; and
- one required `main` function.

Example:

```text
i64 main() {
    return (6 + 1) * 6;
}
```

### Grammar

```text
program        = function, EOF;
function       = type, "main", "(", ")", block;
type           = "i64";
block          = "{", return_statement, "}";
return_statement = "return", expression, ";";
expression     = term, { ("+" | "-"), term };
term           = primary, { "*", primary };
primary        = INTEGER | "(", expression, ")";
```

### Initial semantics

- Expressions evaluate from left to right, subject to operator precedence.
- Multiplication binds more tightly than addition and subtraction.
- `i64` uses two's-complement representation.
- Arithmetic overflow wraps modulo 2^64; it is not undefined behavior.
- `main` returns its result to the hosted environment.

## Version 1: initialized local variables

Version 1 adds explicitly typed local variables and name expressions:

```text
i64 main() {
    i64 x = 20;
    i64 y = x + 22;
    return y;
}
```

These productions replace the corresponding Version 0 productions:

```text
block                = "{", { variable_declaration }, return_statement, "}";
variable_declaration = type, IDENTIFIER, "=", expression, ";";
primary              = INTEGER | IDENTIFIER | "(", expression, ")";
```

Local-variable semantics:

- Every variable declaration requires an initializer.
- Initializers and declarations execute from top to bottom.
- A variable is visible only after its initializer has been evaluated.
- A name must refer to an earlier declaration in the same function.
- Declaring the same name twice is an error.
- Declarations precede the function's one required final `return`.

## Version 2: assignment

Version 2 allows an existing local variable to receive a new value:

```text
i64 main() {
    i64 x = 20;
    x = x + 22;
    return x;
}
```

This production replaces Version 1's `block` production and adds assignment
statements:

```text
block                = "{", { variable_declaration | assignment_statement },
                       return_statement, "}";
assignment_statement = IDENTIFIER, "=", expression, ";";
```

Assignment semantics:

- The assignment target must have been declared earlier in the same function.
- The right-hand expression is evaluated before the target receives its new
  value, so `x = x + 1;` reads the old value of `x`.
- Assignment is a statement and does not produce a value.
- Statements execute from top to bottom.
- Declarations and assignments precede the function's one required final
  `return`.

## Version 3: booleans and comparisons

Version 3 adds a distinct `bool` type, the literals `true` and `false`, and
the comparison operators `<`, `==`, and `!=`:

```text
i64 main() {
    i64 x = 20;
    bool less = x < 22;
    bool equal = less == true;
    return 42;
}
```

These productions replace the corresponding Version 2 productions:

```text
type       = "i64" | "bool";
expression = equality;
equality   = comparison, { ("==" | "!="), comparison };
comparison = additive, { "<", additive };
additive   = term, { ("+" | "-"), term };
term       = primary, { "*", primary };
primary    = INTEGER | "true" | "false" | IDENTIFIER
           | "(", expression, ")";
```

Boolean and comparison semantics:

- `bool` and `i64` are distinct types with no implicit conversion between
  them.
- `true` and `false` are the only boolean literals.
- Boolean values are normalized to `1` for true and `0` for false.
- `<` compares two signed `i64` values and produces a `bool`.
- `==` and `!=` require two operands of the same type and produce a `bool`.
- Arithmetic operators require two `i64` operands.
- Variable initializers, assignments, and return expressions must match their
  declared destination type.
- Operator precedence, from tightest to loosest, is `*`, `+`/`-`, `<`,
  then `==`/`!=`.
- The hosted `main` function still returns `i64`.

## Version 4: conditional control flow

Version 4 adds `if` statements with an optional `else` branch:

```text
i64 main() {
    i64 result = 0;
    if (20 < 22) {
        result = 42;
    } else {
        result = 1;
    }
    return result;
}
```

These productions replace Version 3's `block` production and add conditional
statements:

```text
block            = "{",
                   { variable_declaration | assignment_statement
                   | if_statement },
                   return_statement, "}";
if_statement     = "if", "(", expression, ")", assignment_block,
                   [ "else", assignment_block ];
assignment_block = "{", { assignment_statement }, "}";
```

Conditional semantics:

- The condition must have type `bool`; integers are not accepted as
  conditions.
- Parentheses around the condition and braces around each branch are required.
- Exactly one branch executes when `else` is present.
- With no `else`, a false condition skips the body.
- Execution continues after the selected branch.
- Branches can initially contain only assignments to variables declared
  earlier in the function. Declarations, returns, and nested control flow come
  later.
- The function's one final `return` remains required.

## Version 5: while loops

Version 5 adds condition-controlled repetition:

```text
i64 main() {
    i64 result = 0;
    while (result < 42) {
        result = result + 1;
    }
    return result;
}
```

These productions replace Version 4's `block` production and add loop
statements:

```text
block           = "{",
                  { variable_declaration | assignment_statement
                  | if_statement | while_statement },
                  return_statement, "}";
while_statement = "while", "(", expression, ")", assignment_block;
```

Loop semantics:

- The condition must have type `bool`.
- The condition is evaluated before every iteration.
- A false initial condition executes the body zero times.
- A true condition executes the body once and then returns control to the
  condition.
- Parentheses around the condition and braces around the body are required.
- Loop bodies initially contain only assignments to variables declared earlier
  in the function.
- Execution continues after the loop when its condition becomes false.

## Version 6: nested control flow

Version 6 allows `if` and `while` statements to appear inside each other's
bodies:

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

These productions replace the corresponding Version 5 productions:

```text
if_statement     = "if", "(", expression, ")", control_flow_block,
                   [ "else", control_flow_block ];
while_statement  = "while", "(", expression, ")", control_flow_block;
control_flow_block = "{",
                     { assignment_statement | if_statement
                     | while_statement },
                     "}";
```

Nested-control-flow semantics:

- Assignments, `if` statements, and `while` loops may be nested to any
  syntactic depth.
- All nested statements use variables declared earlier at function level.
- Declarations and `return` statements are still not allowed inside
  control-flow blocks.
- The compiler assigns unique labels across the complete function, including
  all nesting levels.

## Version 7: functions and zero-argument calls

Version 7 allows a program to define multiple named functions and use their
results in expressions:

```text
i64 twenty_two() {
    i64 value = 22;
    return value;
}

i64 main() {
    i64 value = 20;
    return value + twenty_two();
}
```

These productions replace the corresponding Version 6 productions:

```text
program         = function, { function }, EOF;
function        = "i64", IDENTIFIER, "(", ")", block;
primary         = INTEGER | "true" | "false" | IDENTIFIER
                | call_expression | "(", expression, ")";
call_expression = IDENTIFIER, "(", ")";
```

Function-call semantics:

- A program must define exactly one function named `main`.
- Function names must be unique.
- Every function currently returns `i64` and accepts no arguments.
- A function may call any function in the program, regardless of definition
  order.
- Calling an unknown function is an error.
- A call is an expression whose type is the called function's return type.
- Each invocation receives its own local-variable stack frame.
- The returned `i64` value is passed in the x86-64 `rax` register.

## Version 8: function parameters and arguments

Version 8 adds typed parameters and argument expressions:

```text
i64 add(i64 left, i64 right) {
    left = left + right;
    return left;
}

i64 main() {
    return add(20, 22);
}
```

These productions replace the corresponding Version 7 productions:

```text
function        = "i64", IDENTIFIER, "(",
                  [ parameter_list ], ")", block;
parameter_list  = parameter, { ",", parameter };
parameter       = "i64", IDENTIFIER;
call_expression = IDENTIFIER, "(", [ argument_list ], ")";
argument_list   = expression, { ",", expression };
```

Parameter and argument semantics:

- Parameters and arguments currently have type `i64` only.
- A function may have at most six parameters.
- The `main` function remains parameterless because it is the hosted program
  entry point.
- A call must supply exactly one argument for each parameter.
- Arguments are evaluated from left to right and must match their corresponding
  parameter types.
- Parameters are mutable function-local variables. Each invocation copies its
  incoming argument values into its own stack frame.
- The first six arguments use the System V x86-64 integer registers, in order:
  `rdi`, `rsi`, `rdx`, `rcx`, `r8`, and `r9`.
- Passing further arguments on the stack is not implemented yet.

## Version 9: ordinary blocks and control flow

Version 9 removes the special ordering and nesting restrictions from earlier
versions. Every braced block now contains the same kinds of statements:

```text
bool identity(bool value) {
    return value;
}

i64 main() {
    i64 value = 0;
    while (value < 100) {
        value = value + 1;
        if (value < 42) {
            continue;
        }
        break;
    }

    if (value == 42) {
        i64 answer = value;
        return answer;
    } else if (identity(false)) {
        return 1;
    } else {
        return 0;
    }
}
```

The complete statement-level grammar is now:

```text
program              = function, { function }, EOF;
function             = type, IDENTIFIER, "(",
                       [ parameter_list ], ")", block;
type                 = "i64" | "bool";
parameter_list       = parameter, { ",", parameter };
parameter            = type, IDENTIFIER;
block                = "{", { statement }, "}";
statement            = variable_declaration | assignment_statement
                     | call_statement | if_statement | while_statement
                     | return_statement | break_statement
                     | continue_statement;
variable_declaration = type, IDENTIFIER, "=", expression, ";";
assignment_statement = IDENTIFIER, "=", expression, ";";
call_statement       = call_expression, ";";
if_statement         = "if", "(", expression, ")", block,
                       [ "else", (if_statement | block) ];
while_statement      = "while", "(", expression, ")", block;
return_statement     = "return", expression, ";";
break_statement      = "break", ";";
continue_statement   = "continue", ";";
```

Block and control-flow semantics:

- A declaration may appear anywhere a statement may appear. Statements still
  execute from top to bottom.
- Each `if`, `else`, and `while` body introduces a lexical scope. A name declared
  there is not visible after that block ends.
- An inner block may shadow an outer name. The inner declaration's initializer
  is evaluated before the new name becomes visible, so it can read the outer
  name.
- Duplicate names remain errors within the same scope.
- `return` may appear anywhere in a function and immediately exits that function.
- Every function must definitely return on all paths. An `if` guarantees a return
  only when both its `if` and `else` branches do; loops are conservatively assumed
  not to guarantee a return.
- A function call may be used as a statement when its result is intentionally
  ignored. Other expressions cannot be used as statements.
- `else if` can be written directly without an extra pair of braces.
- `break` exits the nearest enclosing loop. `continue` begins its next iteration
  by rechecking that loop's condition. Both are errors outside a loop.
- Functions and parameters may use either `i64` or `bool`. Arguments and returned
  values must match exactly; there are no implicit conversions.
- The hosted entry point remains exactly one parameterless `i64 main()` function.
- `//` starts a comment that continues through the end of the current line.

## Version 10: hardened foundations

Version 10 removes the remaining artificial block and parameter restrictions,
and makes numeric and function-completion behavior precise.

Standalone blocks are statements:

```text
statement = variable_declaration | assignment_statement | call_statement
          | block | if_statement | while_statement | return_statement
          | break_statement | continue_statement;
```

A standalone block creates a lexical scope just like an `if`, `else`, or
`while` body. It may contain every statement kind, including another standalone
block, and its local names cease to exist at the closing brace.

Function completion is based on control-flow outcomes rather than merely finding
a final `return`:

- Reaching the closing brace of a function returning a value remains an error.
- A function whose execution cannot reach its closing brace is valid even if it
  does not return, allowing intentional `while (true)` loops.
- A reachable `break` can make an otherwise infinite loop fall through.
- `return`, `break`, and `continue` in unreachable constant-boolean branches do
  not affect the completion result.
- Conditions other than the literals `true` and `false` are analyzed
  conservatively because their runtime value is not known to the compiler.

Decimal `i64` literals range from `0` through `9223372036854775807` (`2^63 - 1`).
Larger literals are rejected by the compiler. Arithmetic continues to wrap
modulo `2^64`.

Functions no longer have a six-parameter language limit. For internal MyLang
calls on x86-64:

- The first six arguments use `rdi`, `rsi`, `rdx`, `rcx`, `r8`, and `r9`.
- Additional arguments are placed on the stack, with the seventh argument
  nearest the return address.
- Arguments are still evaluated from left to right.
- The caller restores the outgoing argument space after the call.
- The callee copies every incoming parameter into its own mutable stack slot.
- The stack is aligned to 16 bytes at each call boundary.

Malformed or truncated source is reported as a lexer, parser, or semantic error;
it must not escape as a Python implementation exception or invalid assembly.

## Version 11: unsigned 64-bit integers and contextual literals

Version 11 adds `u64` as the first unsigned machine-integer type:

```text
u64 increment(u64 value) {
    return value + 1;
}

i64 main() {
    u64 maximum = 18446744073709551615;
    u64 wrapped = increment(maximum);
    if (wrapped == 0) {
        return 42;
    }
    return 0;
}
```

The `type` production becomes:

```text
type = "i64" | "u64" | "bool";
```

Decimal integer literals may contain values through `2^64 - 1`. A literal is a
compile-time integer until context resolves it to `i64` or `u64`. Destination
types and adjacent concrete integer operands provide context; otherwise the
literal defaults to `i64`. Values outside the resolved type's range are errors.

`i64` and `u64` do not implicitly convert. Arithmetic and ordered comparisons
require operands of the same integer type. Both types wrap modulo `2^64`, while
`<` uses signed ordering for `i64` and unsigned ordering for `u64`.

Semantic analysis now retains resolved expression types for code generation.
The backend uses those types to select signed or unsigned machine comparisons
without repeating the type checker's inference.

Smaller integer widths, bitwise operations, shifts, and explicit conversions
remain later systems-language milestones.

## Version 12: machine-oriented integer literal notation

Version 12 adds hexadecimal and binary spelling plus separators between digits:

```text
u64 page_mask = 0xffff_ffff_ffff_f000;
u64 flags = 0b1010_0001;
i64 answer = 0x2a;
```

Both lowercase and uppercase prefixes are accepted: `0x`/`0X` and `0b`/`0B`.
Hexadecimal digits are case-insensitive. A separator must have a valid digit on
both sides, so spellings such as `1_`, `0x_ff`, and `0b1__0` are errors.
Leading zeroes remain decimal; MyLang does not inherit C's implicit octal
notation.

All bases produce the same contextual integer literals introduced in Version
11. Range checking therefore happens against the resolved `i64` or `u64` type,
and diagnostics preserve the literal's source spelling. Malformed prefixes and
invalid base-specific digits are lexer errors rather than multiple misleading
tokens.

## Version 13: bitwise integer operations

Version 13 adds the binary bitwise operators `&`, `^`, and `|`, plus unary
complement `~`:

```text
u64 low_byte = value & 0xFF;
u64 combined = low_byte | flags;
u64 toggled = combined ^ mask;
u64 inverted = ~toggled;
```

Each operator works on both `i64` and `u64`. Binary operands must have the same
concrete integer type, and the result preserves that type. Complement flips all
64 representation bits and likewise preserves its operand's type. `bool` is not
an integer type and is rejected by all four operators.

The precedence order, from tightest to loosest, is now `~`, `*`, `+`/`-`, `<`,
`==`/`!=`, `&`, `^`, then `|`. Binary bitwise operators associate from left to
right; repeated complement associates from right to left. Evaluation order
remains left to right.

The x86-64 backend maps these operations directly to `and`, `xor`, `or`, and
`not`. The file-backed `examples/bitwise_operations.my` acceptance program
exercises the complete feature and returns 42 as native code.

Shift operators remain the unfinished part of the bit-manipulation milestone.
Their out-of-range count behavior must be decided before implementation.

## Version 14: defined shift operations

Version 14 adds left shift `<<` and right shift `>>`:

```text
u64 page_size = 1 << 12;
u64 byte = value >> 8;
i64 sign = signed_value >> 63;
```

The left operand may be `i64` or `u64` and determines the result type. The shift
count is always `u64`; a literal count receives that type from the operator.
This asymmetric rule prevents negative counts and avoids C's integer promotions.

Left shift inserts zero low bits. Right shift inserts zero high bits for `u64`
and copies the sign bit for `i64`. Counts from zero through 63 match the
corresponding x86-64 operations.

Counts of 64 or greater have language-defined behavior rather than x86-64's
masked-count behavior:

- left shift produces zero;
- unsigned right shift produces zero;
- signed right shift produces zero for a nonnegative value and `-1` for a
  negative value.

Shift operators associate from left to right and bind less tightly than `+` and
`-` but more tightly than `<`. Expressions continue to evaluate from left to
right.

The backend uses `shl`, `shr`, or `sar` and conditionally substitutes the
language-defined oversized result. The file-backed
`examples/shift_operations.my` acceptance program covers ordinary counts,
counts of 64 and 65, the maximum `u64` count, signed behavior, and precedence
before returning 42 as native code.

## Version 15: explicit same-width bitcasts

Version 15 introduces the first explicit conversion operation:

```text
u64 bits = bitcast<u64>(signed_value);
i64 signed_value = bitcast<i64>(bits);
```

`bitcast<T>(value)` requires the source and target to be integer types with the
same width. It preserves every representation bit and changes only the static
type through which those bits are interpreted. The initial `i64` and `u64`
cases therefore emit no conversion instruction.

The target type never supplies context to the operand. An untyped literal inside
`bitcast` defaults to `i64`, while an already typed value retains its source
type. The operand evaluates exactly once, including when it contains a function
call.

`bool` is not an integer representation type and cannot be bitcast. Different
widths will use separately named widening or truncating operations rather than
overloading `bitcast` or adopting a general C-style cast.

The syntax reserves `bitcast` and uses `<` and `>` around its target type. A
standalone `>` is a structural token but is not currently a greater-than
comparison operator.

The file-backed `examples/bitcasts.my` acceptance program reinterprets all-one
and sign-bit patterns in both directions, performs a nested round trip, bitcasts
a function-call result, and returns 42 as native code.

## Version 16: first narrow integers and width conversions

Version 16 adds signed and unsigned 8-bit integers alongside the existing
64-bit types:

```text
u8 byte = 255;
i8 signed_byte = 0 - 1;
u64 wide = widen<u64>(byte);
u8 low = truncate<u8>(0x1234);
```

`i8` contains `-128` through `127`; `u8` contains `0` through `255`. Arithmetic,
bitwise operations, complement, comparisons, and shifts use the operand's exact
width without C-style integer promotion. Eight-bit arithmetic wraps modulo
`2^8`. Unsigned values use unsigned ordering, signed values use signed ordering,
and oversized shifts begin at a count of 8 for an 8-bit left operand.

The compiler keeps narrow values canonical in its current word-sized internal
calling convention: `u8` values are zero-extended and `i8` values are sign-
extended. This implementation choice makes later operations unambiguous while
the language-visible results remain exact 8-bit values.

The conversion family now has three deliberately separate meanings:

- `bitcast<T>` preserves bits and requires an equal-width integer target;
- `widen<T>` requires a strictly wider integer target whose range contains the
  complete source range, so every accepted widening is lossless;
- `truncate<T>` requires a strictly narrower integer target, keeps its low bits,
  and interprets them using the target signedness.

Consequently, `u8` can widen to either `u64` or `i64`, `i8` can widen to `i64`
but not `u64`, and either 64-bit signedness can truncate to either 8-bit
signedness. Conversion targets do not contextually type literal operands.

The file-backed `examples/eight_bit_integers.my` acceptance program exercises
wrapping arithmetic, signed and unsigned ordering, complement, ordinary and
oversized shifts, same-width reinterpretation, widening, and truncation before
returning 42 as native code.

## Version 17: complete fixed-width integer family

Version 17 adds `i16`, `u16`, `i32`, and `u32`, completing the signed and
unsigned 8-, 16-, 32-, and 64-bit integer family:

```text
u16 port = 0x03f8;
u32 page_flags = 0x8000_0003;
i64 wide_signed = widen<i64>(page_flags);
u16 low_word = truncate<u16>(page_flags);
```

Every existing integer rule scales by the declared width. Arithmetic wraps
modulo `2^N`; bitwise operations affect exactly `N` bits; signed and unsigned
comparisons use their respective ordering; and a shift becomes oversized when
its count reaches `N`. MyLang continues to perform no implicit integer
promotion or signedness conversion.

The existing conversion operations now work across the full width family.
`bitcast<T>` requires equal widths, `widen<T>` requires a strictly wider target
whose range contains every source value, and `truncate<T>` keeps the low target-
width bits. This permits lossless unsigned-to-signed widening only when the
signed target has enough value bits—for example `u16` to `i32`, but not `u32`
to `i32`.

The x86-64 backend keeps all sub-64-bit values canonical in its word-sized
internal convention. It sign- or zero-extends from `al`, `ax`, or `eax` after an
operation according to the result type. This is an internal calling-convention
choice; future aggregate layout will retain each type's language-visible width.

The file-backed `examples/fixed_width_integers.my` acceptance program exercises
wrapping arithmetic, bitwise operations, signed and unsigned comparisons,
ordinary and oversized shifts, same-width bitcasts, every widening boundary,
and truncation through adjacent widths before returning 42 as native code.

## Version 18: complete scalar operator family

Version 18 completes the ordinary scalar expression operators with unary
negation, division and remainder, the full relational family, and strict Boolean
logic:

```text
i32 quotient = -7 / 3;
i32 remainder = -7 % 3;
bool in_range = minimum <= value && value <= maximum;
bool outside = !in_range || value > maximum;
```

Unary `-` preserves the concrete integer type and wraps at its width, including
for unsigned integers. A negated literal remains contextual, so `-1 < byte`
infers the type of `byte`, and each signed minimum literal is expressible even
though its positive magnitude is one beyond that type's maximum.

`/` and `%` join `*` at multiplicative precedence. Operands must have the same
integer type. Signed division truncates toward zero, remainder follows the
dividend's sign, and unsigned operations use ordinary quotient and remainder.
Division by zero traps. The signed `MIN / -1` case produces `MIN` and
`MIN % -1` produces zero instead of inheriting x86-64's divide-overflow fault.
The backend handles that 64-bit special case explicitly; narrower results wrap
through their normal width canonicalization.

The relational level now contains `<`, `<=`, `>`, and `>=`, using signed or
unsigned ordering according to the operand type. Equality remains available to
both matching integers and matching Boolean values.

Boolean `!`, `&&`, and `||` accept only `bool`. Logical AND and OR bind more
loosely than every bitwise operator and evaluate left to right with conventional
short-circuiting. The code generator gives logical expressions deterministic
branch labels from the same per-program counter used by control flow.

The file-backed `examples/complete_operators.my` acceptance program covers
signed and unsigned ordering, contextual and wrapping negation, signed remainder
rules, the `MIN / -1` cases, multiplicative precedence, and both directions of
short-circuit evaluation. Its skipped operands call an intentionally trapping
divide-by-zero function, making eager evaluation fail observably, and the valid
program returns 42 as native code.

## Version 19: raw pointer foundation

Version 19 crosses from scalar values into directly addressable memory. Pointer
types use a recursive prefix spelling that keeps the complete type together:

```text
i64 value = 42;
*i64 pointer = &value;
**i64 pointer_to_pointer = &pointer;
```

This deliberately avoids C's declarator grammar, where a star binds to one name
inside a declaration rather than visibly forming the type. Pointer types work as
local types, parameter types, and function return types. Matching pointers may be
compared with `==` and `!=`; there is no pointer arithmetic, ordering, null
literal, or implicit conversion.

The compiler now distinguishes values from storage locations, called places. A
name is a place, dereferencing `*T` produces a place of type `T`, and `&` accepts
only a place. Assignment targets therefore became expressions rather than a
special name field: both `value = 42;` and `*pointer = 42;` use the same semantic
place analysis. A pointer-store target is evaluated before its value, each
exactly once.

The x86-64 backend uses `lea` for the address of a stack object and performs
loads and stores at the pointee width. Signed narrow loads sign-extend, unsigned
and Boolean loads zero-extend, and pointer values occupy one machine word. Stack
slots remain word-sized internally, but a typed pointer store changes only the
one, two, four, or eight bytes promised by the pointee type. Ordinary narrow
variable reads now canonicalize their stored bytes so a preceding pointer write
is observed correctly.

Raw pointers intentionally use a simple typed-address model. They carry no
hidden lifetime or allocation provenance, and the compiler assumes accesses may
alias unless it can prove otherwise. Invalid addresses are unchecked and may
fault or access whatever storage currently exists there. Volatile and atomic
access remain separate future operations.

The file-backed `examples/pointers.my` acceptance program exercises aliases,
pointer parameters and returns, pointer-to-pointer access, equality, `&*pointer`,
call-based store targets, and exact-width Boolean and integer stores before
returning 42 as native code.

## Long-term constraints

These guide the language's long-term design; some are already implemented:

- Fixed-width signed and unsigned integers.
- Explicit conversions rather than surprising implicit coercions.
- Arrays and structs with documented layouts.
- Raw pointers and explicit volatile memory operations.
- Interoperation with external functions and assembly.
- A freestanding mode with no dependency on Windows or a standard library.

## Version 20: structured compiler type model

Version 20 changes the compiler's representation of types without changing
source syntax or language semantics. The parser now preserves a type as recursive
syntax: i64 is a named type node, *i64 is a pointer node containing it, and
**i64 adds another pointer node.

Semantic analysis resolves that syntax to canonical type objects. Integer types
carry width and signedness directly, Boolean is distinct, and pointer types carry
their resolved pointee. Scopes, function signatures, expression-type results,
integer range checks, memory-width selection, and signed/unsigned code-generation
choices all consume those objects. Type strings are now produced only when a
diagnostic needs the canonical source spelling.

This is a behavior-preserving foundation for arrays, structs, layout, and future
type qualifiers: those features can extend the type tree rather than introducing
more string parsing throughout the compiler.

## Version 21: nominal structs

Version 21 adds named structure definitions and complete value semantics:

```text
struct Pair {
    i64 left;
    i64 right;
}

Pair pair = Pair { left: 20, right: 22 };
pair.right = 23;
```

Structure types are nominal: declarations with different names remain different
types even if their fields match. Definitions may appear anywhere at top level
and may reference other structures in the same source file. Direct or indirect
recursive containment by value is rejected, while recursion through a pointer
is valid.

Initializers name every field exactly once, may use any field order, and evaluate
values left to right in source order. Postfix `.` access composes across nested
values and produces a writable place when its base is a place. Thus fields can
be read, assigned, addressed, and reached through explicit pointer
dereferencing such as `(*pointer).field`. Whole-structure equality is not
implicitly defined.

The x86-64 layout is declaration-order natural layout. Each field is aligned to
its own natural alignment, internal padding is inserted as needed, and tail
padding rounds the complete size to the maximum field alignment. Struct locals
occupy their full aligned size rather than one scalar stack word.

Declarations, assignments, parameters, and returns copy complete structure
values. The internal calling convention transports a struct argument by address
and immediately copies it into callee-owned storage. A struct return uses a
hidden caller-provided destination pointer, preventing pointers into expired
callee frames from escaping. This is an internal MyLang convention, not a
foreign C or Windows aggregate ABI.

The file-backed `examples/structs.my` acceptance program combines padded and
nested structures, literals containing existing struct values, independent
copies, pointers, chained fields, arguments, and returns before returning 42 as
native code.

## Version 22: fixed-size arrays and `usize` (partly superseded)

Version 22 adds recursive fixed-array types whose length remains part of the
type rather than decorating a declaration name:

```text
[4]i64 values = [10, 20, 30, 40];
[2][4]i64 rows = [[1, 2, 3, 4], [5, 6, 7, 8]];
*[4]i64 pointer_to_array = &values;
```

This prefix construction composes predictably with pointers and avoids C's
inside-out array declarators. Arrays never decay to pointers. They are complete
values: declarations, assignments, parameters, and returns copy every element,
and changing a copy does not affect its source. The internal aggregate ABI now
uses its existing address transport and hidden return destination for both
structs and arrays, including aggregate arguments passed on the stack.

Explicit literals provide every element in left-to-right evaluation order.
`[value; N]` evaluates `value` once and copies it into all `N` elements, which
makes large zero-filled buffers concise without repeating side effects. Empty
`[]` initializes a zero-length array. Such an array has size zero while retaining
its element alignment, keeping nested and enclosing layouts deterministic.

Postfix indexing produces a writable place when its base is a place, so nested
indexing, assignment, address-of, and chained struct fields use one uniform
model. Indices use the new `usize` type. On x86-64 it has the same 64-bit
unsigned representation as `u64`, but it is a distinct language type and does
not mix implicitly. This gives indices and future object sizes an explicit
semantic role without reintroducing C's platform-dependent `int` rules.

Bounds behavior is defined rather than inherited from unchecked address
arithmetic. A constant out-of-range index is rejected during semantic analysis.
Every dynamic index is checked before its address is formed; the current x86-64
backend reaches a deliberate `ud2` trap when the check fails. Raw unchecked
memory access remains available explicitly through pointers, while arrays keep
the safer default. Whole-array equality is not synthesized.

Array layout is contiguous: alignment equals element alignment and size is the
length multiplied by the completed element size. This supports arrays of padded
structs, structs containing arrays, nested arrays, arrays of pointers, and arrays
of structs without special cases in source semantics.

The file-backed `examples/arrays.my` acceptance program combines explicit and
repetition literals, zero-length and nested arrays, arrays inside structs,
arrays of structs, indexed places, pointers to elements, independent copies,
dynamic indices, by-value parameters and returns, and stack-passed aggregate
arguments before returning 42 as native code.

## Version 23: fixed-width sizes and indices

Version 23 removes the distinct `usize` primitive introduced with arrays. The
language currently targets only x86-64, where `usize` had exactly the same
width and machine representation as `u64`. Keeping it distinct introduced
conversion rules and another primitive without providing additional range or
code-generation capability for the target we actually support.

Array indices now use `u64`. Future object sizes, lengths, alignments, and
numerical addresses will also use `u64`, while signed pointer offsets will use
`i64`. This keeps the core integer model entirely fixed-width and makes the
x86-64 assumption explicit. If a target with another pointer width is added,
target-sized integer types can be designed then from concrete requirements
rather than complicating the initial language in advance.

The change does not alter array layout, bounds checking, value semantics, or
generated x86-64 instructions. Contextual index literals resolve to `u64`, and
narrower unsigned indices must be widened explicitly before indexing.

## Version 24: address operations

Version 24 makes raw pointers useful for traversing buffers and representing
machine-provided addresses while retaining familiar C-like arithmetic syntax:

```text
*i64 next = pointer + 1;
*i64 previous = pointer - 1;
i64 value = pointer[index];
```

The offset to pointer `+` or `-` may be `i64` or `u64` and is scaled by the
completed pointee size. Address calculation wraps modulo `2^64`; it does not
perform memory access, bounds checks, alignment checks, or C-style
allocation-object validation. The pointer must remain the left operand, so the
historical C forms `index + pointer` and `index[pointer]` are not accepted.
Pointer-pointer subtraction remains future work.

Pointer indexing requires a `u64` index and produces an unchecked place. This
contrasts deliberately with fixed-array indexing, whose constant and dynamic
bounds remain checked. A temporary pointer expression can be indexed and used
as a place, which permits direct machine-address stores without an unnecessary
local pointer variable.

Three explicit conversions replace C's universal cast syntax:

```text
u64 address = to_address(pointer);
*i64 restored = from_address<*i64>(address);
*u8 bytes = ptrcast<*u8>(restored);
```

All three preserve the exact 64 address bits and require no runtime conversion
instruction. `from_address` accepts any `u64`, including zero, noncanonical
values, and values misaligned for the requested pointee type. Merely creating or
changing a raw pointer cannot fault; an invalid address becomes relevant when
the program dereferences it. A dedicated null literal remains a later
convenience rather than an implicit integer conversion.

The file-backed `examples/address_operations.my` acceptance program combines
signed and unsigned pointer offsets, struct-size scaling, pointer subtraction by
an integer, raw indexing and field places, integer-address round trips, pointer
reinterpretation, temporary pointer places, and wrapping at the top of the
64-bit address space before returning 42 as native code.

## Version 25: compile-time layout queries

Version 25 exposes the deterministic layout already used by the compiler:

```text
u64 bytes = sizeof<[128]u8>();
u64 alignment = alignof<Header>();
```

`sizeof<T>()` returns the completed byte size of `T`, while `alignof<T>()`
returns its required byte alignment. Both accept the ordinary recursive type
syntax, are compile-time expressions of type `u64`, and generate no runtime
operation. This deliberately uses one unambiguous type-query form instead of
C's overloaded type-or-expression `sizeof` syntax.

All currently complete types are supported: fixed-width integers, `bool`, raw
pointers, fixed-size arrays, and nominal structs. Queries compose through nested
types. A zero-length array has size zero but keeps its element alignment, just
as it does when nested inside another aggregate.

Because a layout result is a `u64`, any array type whose completed size exceeds
`2^64 - 1` is rejected during semantic analysis instead of reaching the
assembler or silently wrapping. The file-backed `examples/layout_queries.my`
acceptance program combines scalar, pointer, padded-struct, and zero-length-array
queries before returning 42 as native code.

## Version 26: explicit volatile memory access

Version 26 separates hardware-facing access from ordinary pointer
dereferencing:

```text
u32 status = volatile_load(status_register);
volatile_store(command_register, 1);
```

`volatile_load(pointer)` is an expression that performs exactly one observable
read and returns the pointee value. Its result may also be discarded as a
statement because the access itself remains observable.
`volatile_store(pointer, value);` is statement-only: it evaluates the pointer
before the value, each once, then performs exactly one observable write. The
compiler preserves source order among volatile operations and does not remove,
merge, duplicate, or invent them.

Volatile access supports fixed-width integer and raw-pointer pointees and uses
their exact one-, two-, four-, or eight-byte width. `bool` is excluded because
arbitrary hardware bytes need not contain its canonical zero-or-one
representation. Arrays and structs are excluded because an aggregate operation
would require multiple machine accesses and make the meaning of “exactly one”
ambiguous.

The explicit operation syntax avoids introducing C-style volatile-qualified
types and shows the hardware interaction at each call site. Volatile is not
atomic, does not synchronize threads, and inserts no compiler or CPU fence;
those are separate future facilities. The file-backed
`examples/volatile_access.my` acceptance program exercises integer widths,
pointer values, discarded reads, nested pointers, and call operands before
returning 42 as native code.

## Version 27: atomic memory access and fences

Version 27 adds explicit concurrency-facing operations without introducing
atomic-qualified storage:

```text
u64 observed = atomic_compare_exchange(
    &state, expected, desired, acq_rel, acquire
);
thread_fence(seq_cst);
```

Atomic loads, stores, exchanges, strong compare-exchanges, and integer fetch
operations request atomic behavior at each access site. Fixed-width integers
and pointers are supported where x86-64 provides naturally aligned, always
lock-free one-, two-, four-, and eight-byte operations. Misaligned atomic
addresses trap before access rather than silently losing atomicity or calling a
hidden lock runtime.

The memory orders are `relaxed`, `acquire`, `release`, `acq_rel`, and
`seq_cst`. Load, store, read-modify-write, compare-exchange failure, and fence
positions each reject orders that have no valid meaning there. `consume` and
weak compare-exchange are intentionally deferred. Compare-exchange returns the
observed old value and never fails spuriously.

Compiler fences and thread fences are separate statements. This preserves the
important distinction between constraining compiler transformations and
requesting machine-visible inter-thread ordering. On x86-64, only a
sequentially consistent thread fence needs an explicit `mfence`; weaker fences
still carry their language-level compiler-ordering contract.

The backend uses ordinary moves where x86-64 already supplies the requested
atomicity and ordering, `xchg` for exchange and sequentially consistent stores,
`lock cmpxchg` for compare-exchange and bitwise retry loops, and `lock xadd` for
fetch-add/subtract. The file-backed `examples/atomic_access.my` program
exercises every operation family and memory order before returning 42 as
native code.

## Version 28: external MyLang-ABI functions

Version 28 creates the first separately compiled boundary:

```text
extern "mylang" i64 external_add(i64 left, i64 right);

i64 main() {
    return external_add(20, 22);
}
```

An external declaration has a normal typed function signature but no body.
`"mylang"` explicitly selects the compiler's documented internal calling
convention. Calls receive ordinary argument-count and type checking, while code
generation emits an unresolved `.extern` symbol and no duplicate function
body. The linker must receive a separately assembled or compiled definition
whose unmangled symbol name and implementation obey that convention.

Quoted ABI names are deliberately restricted syntax rather than general string
values. Only `"mylang"` is accepted in this first slice; `"win64"`, C ABI
support, symbol exports, and foreign data layout remain later milestones. An
external declaration also cannot stand in for the required MyLang-defined
`i64 main()` entry point.

`examples/external_function.my` calls `external_add` from
`examples/external_function.s`. The native acceptance test separately
assembles both files, links them into one executable, and observes exit status
42.

## Version 29: Win64 scalar external calls

Version 29 gives an external declaration its first platform calling convention:

```text
extern "win64" i64 win64_sum_six(
    i64 a, i64 b, i64 c, i64 d, i64 e, i64 f
);
```

The Win64 lowering evaluates arguments left to right, places the first four in
`rcx`, `rdx`, `r8`, and `r9`, writes later arguments to their platform stack
slots, reserves the mandatory 32-byte shadow space, and maintains 16-byte
pre-call stack alignment even when nested inside another expression. Narrow
integer and Boolean results are normalized after returning.

This first platform boundary supports fixed-width integers, `bool`, and raw
pointers. Aggregate parameters and returns are rejected deliberately: their
Win64 classification belongs with the later foreign-layout milestone.
Floating-point and variadic calls likewise remain future capabilities.

`examples/external_win64.my` calls the separately assembled
`examples/external_win64.s` implementation with six arguments. That provider
reads both register and stack arguments according to Win64 and returns 42.

## Version 30: exported MyLang functions

Version 30 completes the first bidirectional assembly boundary:

```text
export "mylang" i64 exported_add(i64 left, i64 right) {
    return left + right;
}
```

Ordinary definitions remain local linker symbols. An explicit
`export "mylang"` emits `.globl` for the exact, unmangled source name while
retaining the internal MyLang entry and calling convention. This keeps the
external surface deliberate without changing source-level calls or function
body semantics. Hosted `main` remains implicitly exported and cannot repeat the
annotation.

Only MyLang-ABI exports are implemented. A future `export "win64"` must generate
a Windows-compatible function entry and honor its nonvolatile-register rules;
accepting the spelling without that lowering would be misleading.

The file-backed `examples/exported_function.my` imports an assembly bridge,
which calls back into its exported `exported_add` definition from
`examples/exported_function.s`. The complete MyLang-to-assembly-to-MyLang path
returns 42.

## Version 31: scalar global variables

Version 31 introduces static storage without introducing runtime initialization:

```text
u64 counter = 0;
u64 amount = 40;
bool enabled = true;

i64 main() {
    counter = amount + 2;
    return bitcast<i64>(counter);
}
```

Top-level integer and Boolean declarations are mutable, naturally aligned, and
visible to every function regardless of source order. Locals and parameters
shadow globals, while duplicate global names and function/global collisions are
errors. Initializers are deliberately limited to integer and Boolean literals,
including a negated signed literal.

The x86-64 backend uses instruction-pointer-relative addressing for ordinary,
volatile, and atomic access. Nonzero values are emitted in `.data`; zero values
reserve loader-zeroed storage in `.bss`. The symbols remain linker-private.
`examples/scalar_globals.my` combines reads, writes, address-taking, an atomic
load, source-order-independent lookup, and both storage sections before
returning 42 as native code.

## Version 32: compile-time scalar expressions

Version 32 replaces the literal-only global initializer restriction with typed
constant evaluation:

```text
u8 wrapped_zero = 255 + 1;
u64 mask = (1 << 8) - 1;
u64 header_size = sizeof<Header>();
bool enabled = 20 + 22 == 42;
```

The evaluator supports every current scalar arithmetic, bitwise, shift,
comparison, equality, and Boolean operator; integer `bitcast`, `widen`, and
`truncate` conversions; and layout queries. Values retain an explicit type and
exact representation bits, so wrapping and signed interpretation cannot leak
Python's unbounded-integer behavior into generated data.

Runtime and compile-time arithmetic share the language contract. Signed
division truncates toward zero, `MIN / -1` wraps, remainders follow the
dividend, oversized shifts use the defined fill value, and narrow results wrap
at their own width. An evaluated divide or remainder by zero is diagnosed
during compilation.

Logical operators retain short-circuit evaluation, so a trapping arithmetic
operation in an unevaluated branch does not execute. Constant eligibility is
checked across the complete expression, however: calls, variable references,
memory access, atomic or volatile operations, and pointer/address conversions
remain forbidden even in a skipped branch.

`examples/constant_expressions.my` exercises arithmetic, wrapping, conversions,
layout queries, comparison, short-circuiting, and `.data`/`.bss` selection
before returning 42 as native code.

## Version 33: aggregate global variables

Version 33 extends typed constants and static storage recursively:

```text
struct Header {
    u8 tag;
    u64 length;
}

[4]u8 magic = [0x7f, 0x45, 0x4c, 0x46];
Header header = Header { tag: 1, length: 42 };
```

Array constants contain one typed constant per element. Structure constants
retain one named value per field in resolved layout order. Their object
representations use ordinary contiguous array layout and natural structure
layout, little-endian integer bytes, and deterministic zero bytes for every
structure padding region.

Explicit array elements remain ordered. A repetition expression is evaluated
once and its immutable constant result is reused for every element, including
the required evaluation for a zero-count repetition. Nested arrays and
structures are supported without a special depth limit.

Aggregate globals use `.bss` when their complete representation is zero and
`.data` otherwise. A global aggregate expression produces its RIP-relative
address internally, allowing the existing value-copy machinery to provide
whole-object declarations and assignments, fields, indices, address-taking,
arguments, and returns without introducing reference semantics.

Pointer-valued static initialization remains excluded because symbolic
addresses require linker relocations, which are the next static-data milestone.
`examples/aggregate_globals.my` exercises nested constants, both data sections,
whole-value copies, mutation, address-taking, and by-value calls before
returning 42 as native code.

## Version 34: pointer-valued globals and relocations

Version 34 lets static data contain addresses without adding hidden startup
execution:

```text
u64 answer = 42;
[3]u64 values = [10, 20, 22];
*u64 answer_pointer = &answer;
*u64 last_pointer = &values[2];
```

The constant representation now separates initialized bytes from symbolic
address fixups. An address of a global begins as `symbol + 0`; statically
selected array elements and structure fields add their layout byte offset.
Constant pointer arithmetic scales its offset by the pointee size, while
`ptrcast` and `to_address`/`from_address` preserve the same symbolic value.
Pointers may occur recursively inside arrays and structures, including forward
and self references.

The textual backend emits every symbolic address as an eight-byte `.quad`
expression. Clang's assembler records the relocation and LLD supplies the
symbol's final address when it lays out the executable. Static data containing
a relocation belongs in `.data` even when all placeholder bytes are zero;
absolute all-zero addresses can still use `.bss`.

The restriction remains deliberately narrower than arbitrary constant
evaluation: a static address must follow fields and constant array indices from
a global object, and it cannot read or dereference a stored pointer. This keeps
initialization independent of mutable state and runtime ordering.
`examples/pointer_global_initializers.my` exercises direct, indexed, nested,
forward, self-referential, converted, and absolute addresses before returning
42 as native code.

## Version 35: imported and exported global variables

Version 35 extends the explicit function-linkage model to static data:

```text
extern "mylang" u64 supplied_elsewhere;
export "mylang" u64 shared_value = 42;
u64 private_value = 0;
```

An external declaration introduces a typed place but allocates no storage; the
generated assembly emits `.extern supplied_elsewhere`. An exported definition
uses the same constant initialization, layout, `.data`/`.bss` selection, and
RIP-relative access as a private global, then emits `.globl shared_value`.
Private definitions remain the default.

The `"mylang"` name identifies an exact symbol and MyLang data-layout contract.
It is not a calling convention for data, and it does not make the assembler or
linker verify that another object allocated the declared type correctly.
Imports and definitions cannot be repeated under the same name within one
source unit.

Imported objects participate in every existing global operation, including
ordinary and atomic access and address-taking. A static initializer can point
at imported storage: the existing relocation representation simply names the
external symbol for the linker to resolve.

`examples/global_linkage.my` and `examples/global_linkage.s` exercise both
directions in one native program. MyLang writes an assembly-defined global
through both a direct reference and a statically relocated pointer, while
assembly reads a MyLang-exported global; their values combine to return 42.

## Version 36: separate MyLang compilation

Version 36 turns the existing symbol contracts into a complete MyLang-to-
MyLang build path. The command-line compiler still processes exactly one source
file at a time, but `--library` permits a unit with no hosted entry point:

```powershell
python -m compiler separate_library.my --library -o separate_library.s
python -m compiler separate_main.my -o separate_main.s
```

Normal mode continues to require `i64 main()`. Library mode removes only that
existence requirement: a present `main` still receives its exact signature
checks, and all other semantic validation is unchanged. The backend emits
`.globl main` only for a unit that actually defines it.

Each generated assembly file is assembled to an independent object. Private
symbols are object-local, allowing different units to use the same helper or
global name. Explicit `extern "mylang"` and `export "mylang"` declarations are
the cross-unit boundary. Because object files currently contain no MyLang type
metadata, matching function signatures, global types, and separately repeated
nominal struct layouts are a contract between the source files rather than
something the linker verifies.

All initializers remain complete static object data, so separate compilation
introduces neither a hidden runtime nor initialization ordering.
`examples/separate_library.my` and `examples/separate_main.my` are compiled in
separate compiler processes and assembled into separate objects. They exchange
aggregate arguments and returns, a mutable exported global, and a relocation to
that global while deliberately reusing one private symbol name; the linked
program returns 42.

## Version 37: const storage and pointer permissions

Version 37 adds recursive prefix `const` qualification without changing object
layout or the calling convention:

```text
const i64 answer = 42;
*const i64 view = &answer;
```

Const applies to locals, parameters, globals, and fields. It propagates into
aggregate subobjects but stops at pointer targets. Reading or copying a const
object removes only outer storage const. Initializers may initialize const
fields; subsequent writes, including whole-aggregate assignments that overwrite
const fields, are rejected.

The type checker distinguishes a read-only pointer object (`const *T`) from
a pointer to read-only storage (`*const T`). Immediate write permissions may
be reduced implicitly, but cannot be increased. Deep qualification conversions
and pointer reinterpretations that bypass nested permissions are rejected.
Volatile and atomic reads accept readonly targets; all modifying operations
require writable storage.

Const globals use the hosted backend's read-only `.rdata` section, including
zero initializers and symbolic address relocations. Const locals may initialize
at runtime, and const names are not compile-time substitutions. Explicit raw
address conversions remain a permission escape, not a memory-safety guarantee.

`tests/test_const.py` checks syntax, qualification normalization, ordinary and
indirect write rejection, aggregate propagation and copying, function
boundaries, memory operations, malformed input, and static section selection.
Its native acceptance test independently compiles `const_library.my` and
`const_foundation.my`, verifies read-only COFF/PE section flags and relocations,
then runs the linked program, which returns 42.

## Version 38: named compile-time scalar values

Version 38 adds `constexpr T name = expression;` for fixed-width integers and
Booleans. These names carry typed compile-time values, not ordinary const
objects. They allocate no stack/static storage, have no address, and produce
no linker symbol. Their initializers reuse the existing evaluator and defined
scalar semantics rather than adding a second arithmetic implementation.

Top-level constants support forward references; local constants follow lexical
scope and become visible after initialization. Runtime variables, including
ordinary const objects, cannot supply a compile-time value. Pointer and
aggregate constexpr values, imported/exported constexpr symbols, and constexpr
functions are not part of this milestone.

Array type lengths and literal repetition counts now accept `u64` constant
expressions, including constexpr names and layout queries. Struct layout and
constant evaluation resolve dependencies lazily and diagnose cycles. Each
resolved type occurrence is cached with its lexical meaning so later shadowing
cannot change code generation. Literal and named constexpr Boolean conditions
participate in return-path checking, and named constexpr array indices receive
the same compile-time bounds diagnostics as literal indices.

`tests/test_constexpr.py` covers typed values, wrapping and short-circuiting,
scope/shadowing, forward references, constant/layout cycles, invalid storage
and runtime dependencies, count expressions, malformed input, and zero-storage
code generation. Its native acceptance program
`tests/programs/constexpr_foundation.my` exercises static data, layout queries,
array parameters and returns, local scopes, all integer widths, and single
evaluation of repeated elements (including zero-length arrays), returning 42.

## Version 39: literals and inferred array lengths

Version 39 adds UTF-8 text (`"Hello"`), arbitrary bytes (`b"\xFF"`), and
explicitly zero-terminated UTF-8 (`c"Hello"`) as ordinary fixed `u8` arrays.
Unicode character literals (`'ä'`) have fixed type `u32`; byte characters
(`b'A'`) have fixed type `u8`. Decoding validates Unicode scalars, ASCII-only
direct byte characters, exact two-digit hex escapes, and braced Unicode
escapes. C strings reject embedded zeros. No new runtime string type exists.

Literal backing storage is read-only and static. Identical bytes may be pooled.
Value copies may initialize mutable arrays; explicit addresses preserve const
permissions and may escape a function or appear in static relocations. There
is no implicit decay, allocation, runtime encoding, or initialization function.
Character values and directly indexed literal bytes participate in the
existing scalar constant evaluator.

`[_]T` infers only a declaration's outer array length from a string, explicit
array literal, or repetition. It supports local/global storage and preserves
explicit element types. Fields, function signatures, nested inferred
dimensions, and inference from calls/array variables remain unsupported.
Explicit lengths must match exactly, with no truncation or padding.

`tests/test_literals.py` covers decoding, token locations, invalid escapes and
Unicode, fixed types, inference boundaries, readonly writes, byte-count
diagnostics, constant values, pooling, and relocations.
`literal_library.my` and `literal_foundation.my` compile independently, link,
verify object/PE read-only storage, and execute with result 42. They exercise
UTF-8, all literal forms, aggregate copies and calls, static addresses and
escaping pointers, scoped inference, and once-only repetition evaluation.

## Version 40: C-style for loops

Version 40 adds `for (initializer; condition; update) { ... }`. Each clause
may be omitted independently; an absent condition means true. The initializer
executes once, the condition is checked before each iteration, and the update
executes after normal body completion or `continue`. `break` and `return`
skip the update. Both loop-control statements target the nearest enclosing
`while` or `for` loop.

The initializer supports one ordinary initialized declaration, a `constexpr`
declaration, or an existing simple action. Updates accept assignments, calls,
and observable memory/fence actions without introducing declarations, the comma
operator, assignment expressions, or increment/decrement syntax.
The loop owns a lexical initializer scope and its body is a nested scope;
body-local names never leak into the condition/update or beyond the loop.

The parser keeps a dedicated for-loop AST node. Semantic checking reuses
statement rules and loop outcome analysis. The backend emits explicit condition,
update, and exit labels, shares initializer bindings across the header/body,
and visits all header expressions for call frames and aggregate temporary
allocation. The calling convention and existing while-loop behavior are unchanged.

`tests/test_for.py` covers optional clauses, complete/truncated syntax, name
visibility and shadowing, const/constexpr and aggregate headers, Boolean
conditions, infinite-loop/return outcomes, statement restrictions, and header
call traversal. `tests/programs/for_foundation.my` compiles, links, and executes
with result 42, checking order, nested loop targets, skipped updates, aggregate
copies, scoped declarations, memory operations, and stack-passed call arguments.

## Version 41: fixed-size array lengths

`len(expression)` returns the outer array count as a compile-time `u64`.
It works for local, global, imported and inferred arrays, parameters, fields,
nested rows, array-valued calls and string literals. Existing source using
`len` as an identifier must rename it.

Semantic analysis checks the operand without evaluating it. Resolving global
types and function signatures on demand allows forward references from
constant expressions and diagnoses circular dependencies. Generated code
loads an immediate. Array storage, pointer representation and the ABI are
unchanged.

[The native example](../examples/array_length.my) sums two rows, checks encoded
byte lengths and verifies a call inside a query has no side effects. It exits
with code 42. [The test suite](../tests/test_array_length.py) also checks
diagnostics, static initialization, lexical shadowing and emitted assembly.

## Hosted 1.0

The numbered versions above describe implementation stages. The compiler
package version follows the [release numbering in the changelog](../CHANGELOG.md).
The [reference](language-specification.md) takes precedence over historical descriptions.

### Names and control flow

A file-level `alias Row = [2]i64;` gives an existing type another spelling.
Forward references resolve in declaration scope. Cycles are errors.
An `enum State { Waiting, Reading, Done }` creates a distinct type.
Select a member with `State::Reading`. The representation is unsigned 32-bit.
Values outside the named members are possible. Declarations crossing unit boundaries
must agree on member order.

```text
i64 classify(State value) {
    switch (value) {
        case State::Waiting: { return 0; }
        case State::Reading: { return 1; }
        default: { return 2; }
    }
}
```

Switch evaluates its selector once. Each arm has a braced scope and ends
without falling through. Supply at least one case, use distinct constant
labels, and put the optional default last. Inside a loop, `break` and
`continue` retain their loop meanings. See [states.my](../examples/states.my).

### Passing behavior

`fnptr(i64, i64):i64` describes a MyLang function taking two signed
64-bit integers and returning one. Obtain a reference with `fnref(add)`
and call it with `invoke(operation, 20, 22)`. The callee is evaluated
before its arguments. The compiler checks the complete signature, including
the result. This mechanism targets the MyLang ABI. Win64 imports cannot
serve as these callbacks. See [callbacks.my](../examples/callbacks.my).

### Borrowing part of an array

```text
i64 main() {
    [4]i64 data = [1, 20, 22, 4];
    slice<i64> all = view(data);
    slice<const i64> pair = view(all, 1, 2);
    if (len(pair) != 2) { return 1; }
    return pair[0] + pair[1];
}
```

Use `view(array)` for a whole addressable array. In `view(base, start, count)`,
the base can be an array or a slice. Both bounds are `u64`. The third argument counts elements.
The view borrows its backing storage. Copies share that storage, and the
owner must outlive every use. Bounds checks apply to the requested range
and to indexed access. Raw pointer indexing remains unchecked.

`len(sliceValue)` reads a runtime element count. The older `len(array)`
is still a compile-time query with an unevaluated operand. Write
`slice<const T>` to prevent writes through the view. Qualifying only the
descriptor with `const` prevents rebinding it.
