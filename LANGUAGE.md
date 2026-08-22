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

## Long-term constraints

These guide future design but are not version-zero features:

- Fixed-width signed and unsigned integers.
- Explicit conversions rather than surprising implicit coercions.
- Arrays and structs with documented layouts.
- Raw pointers and explicit volatile memory operations.
- Interoperation with external functions and assembly.
- A freestanding mode with no dependency on Windows or a standard library.
