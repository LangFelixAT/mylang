# MyLang language notes

This document records decisions about the language. It should describe behavior
that the compiler actually implements, not an imagined finished language.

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
- Assignment is not supported yet.
- Declarations precede the function's one required final `return`.

## Long-term constraints

These guide future design but are not version-zero features:

- Fixed-width signed and unsigned integers.
- Explicit conversions rather than surprising implicit coercions.
- Arrays and structs with documented layouts.
- Raw pointers and explicit volatile memory operations.
- Interoperation with external functions and assembly.
- A freestanding mode with no dependency on Windows or a standard library.
