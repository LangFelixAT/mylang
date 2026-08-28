# MyLang design decisions

This document distinguishes intentional language rules from temporary compiler
limitations. The rules are part of the language unless a later documented
decision changes them.

## Intentional rules

### Variables require initializers

MyLang does not create uninitialized language-level variables. This prevents
accidental reads of indeterminate values and makes a declaration's starting state
explicit. Later low-level memory operations may still expose raw or uninitialized
storage deliberately.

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

`bool` and `i64` do not convert implicitly. This keeps low-level representation
changes visible and avoids condition rules that treat arbitrary integers as
booleans.

## Temporary implementation boundaries

- The compiler accepts one source file containing the complete program.
- Functions have definitions only; external declarations and separate
  compilation are not implemented.
- Hosted output relies on Clang/LLD to assemble and link textual assembly.
- The internal calling convention is not a Windows foreign-function interface.
- Diagnostics stop after the first error and do not yet display source excerpts.
- Optimization and debug-information generation are not implemented.

These are engineering milestones, not desired permanent restrictions on the
language.
