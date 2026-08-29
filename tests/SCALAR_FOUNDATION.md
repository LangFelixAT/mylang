# Scalar foundation acceptance checklist

This checklist closes the scalar-language milestone by mapping each implemented
capability to durable public-seam coverage.

The primary acceptance source is
[`programs/scalar_foundation.my`](programs/scalar_foundation.my). The test
`test_scalar_foundation_program_compiles_and_exits_with_42` in
[`test_cli.py`](test_cli.py) sends that exact file through the compiler CLI,
Clang/LLD, and the Windows process loader, then requires exit code `42`.

## Lexical and expression foundation

- [x] UTF-8 identifiers, whitespace locations, keywords, punctuation, and EOF:
  `café` in the acceptance source plus `test_lexer.py` lexer tests.
- [x] `//` whole-line and trailing comments: acceptance source and
  `test_ignores_line_comments`.
- [x] Contextual decimal, hexadecimal, and binary literals through `2^64 - 1`,
  including digit separators, signed minimum literals, adjacent typed-operand
  inference, and destination-specific range rejection: lexer, semantic, and
  native tests.
- [x] Signed and unsigned 8-, 16-, 32-, and 64-bit integers plus `bool`, with
  exact type separation: parser, semantic, and native code-generation tests.
- [x] Binary `+`, `-`, `*`, `/`, `%`; unary `-`; parentheses; precedence;
  associativity; and left-to-right evaluation: expression parser, semantic,
  code-generation, and native tests.
- [x] Arithmetic wraps at each integer width, including unsigned negation and
  `MIN / -1`; division by zero traps rather than becoming undefined behavior:
  semantic/code-generation tests and `examples/complete_operators.my`.
- [x] Complete signed and unsigned `<`, `<=`, `>`, `>=` comparisons plus
  same-type `==`/`!=`: semantic, exact-assembly, and native tests.
- [x] Strict Boolean `!`, `&&`, and `||`, including observable short-circuit
  evaluation: semantic and exact-assembly tests plus the deliberately trapping
  skipped calls in `examples/complete_operators.my`.
- [x] Operator diagnostics point to the responsible token: arithmetic and
  comparison semantic tests.

## Variables and lexical scopes

- [x] Required initializers and visibility only after initialization:
  `test_requires_a_variable_initializer` and
  `test_variable_is_not_visible_in_its_own_initializer`.
- [x] Mutable locals and parameters: acceptance source plus assignment and
  parameter semantic/codegen tests.
- [x] Declarations before and after control flow: acceptance source and
  `test_generated_declaration_after_a_loop_uses_a_new_local`.
- [x] Nested declarations, shadowing, and outer-name use in a shadow initializer:
  acceptance source and `test_generated_nested_scope_preserves_the_outer_variable`.
- [x] Standalone lexical blocks and block-local lifetime: acceptance source plus
  standalone-block parser, semantic, and native tests.
- [x] Duplicate and unknown names are rejected: semantic name tests.

## Functions and calls

- [x] Multiple functions, forward calls, and zero-argument calls: acceptance
  source plus function parser/semantic/codegen tests.
- [x] Recursion and independent stack frames: `sum_to` in the acceptance source.
- [x] `i64` and `bool` parameters and return values: acceptance source plus Boolean
  function tests.
- [x] Exact argument count and types: semantic call tests.
- [x] Mutable register parameters and stack parameters after the sixth:
  acceptance source and `test_generated_stack_arguments_preserve_order_and_are_mutable`.
- [x] Calls as expressions and calls as result-discarding statements: acceptance
  source plus call-statement parser/semantic/codegen tests.
- [x] Duplicate and unknown functions are rejected: semantic function tests.

## Control flow and completion

- [x] `if`, `else if`, `else`, and `if` without `else`: acceptance source plus
  parser/codegen branch tests.
- [x] `while`, nested control flow, `break`, and `continue`: acceptance source plus
  nested and nearest-loop tests.
- [x] Early returns and returns from standalone blocks: acceptance source plus
  early-return and nested-return tests.
- [x] A function may not fall through its closing brace:
  `test_reports_a_function_that_may_exit_without_returning`.
- [x] A provably non-returning `while (true)` function is accepted, while reachable
  and unreachable breaks are distinguished: control-flow semantic tests.
- [x] `break` and `continue` are rejected outside loops: semantic loop-control
  tests.
- [x] Unreachable source remains name- and type-checked:
  `test_unreachable_code_is_still_analyzed`.

The non-returning infinite-loop case is intentionally not embedded in the native
acceptance executable. Avira quarantined the larger no-runtime executable when it
contained an unused explicit infinite loop. Its compiler behavior remains covered
at the semantic seam, while the smaller `examples/foundations.my` provides a
separate compilable example.

## Program and diagnostic contracts

- [x] Exactly one parameterless `i64 main()` is required: semantic entry-point
  tests.
- [x] The CLI emits assembly for valid input and never writes output for rejected
  input: CLI tests.
- [x] Missing braces, parentheses, semicolons, and argument separators have stable
  source-located parser errors: hostile parser tests.
- [x] Truncated calls, declarations, parameter lists, expressions, and unexpected
  EOF produce `ParserError`, never internal Python exceptions: hostile parser
  tests.
- [x] Lexer, parser, and semantic failures reach CLI users without tracebacks: CLI
  diagnostic tests.
- [x] The original scalar acceptance source and the extended complete-operator
  source both compile, link, execute, and exit with `42`:
  `test_scalar_foundation_program_compiles_and_exits_with_42` and
  `test_generated_complete_scalar_operators_return_expected_result`.
