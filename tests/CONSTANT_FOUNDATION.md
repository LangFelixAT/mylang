# Constant-expression acceptance checklist

This checklist maps the compile-time scalar-expression contract to permanent
tests. The file-backed native acceptance program is
`examples/constant_expressions.my` and must compile, link, execute, and return
`42`.

- [x] Constants retain their resolved integer or Boolean type and exact
  representation bits: `test_evaluates_every_scalar_constant_expression_family`.
- [x] Wrapping arithmetic, signed division/remainder, the `MIN / -1` edge case,
  bitwise operations, defined oversized shifts, comparisons, Boolean logic,
  integer conversions, and layout queries evaluate at compile time:
  `test_evaluates_every_scalar_constant_expression_family`.
- [x] `&&` and `||` skip trapping arithmetic in an unevaluated right operand:
  `test_constant_boolean_operators_short_circuit_trapping_arithmetic`.
- [x] An evaluated division or remainder by zero receives a source diagnostic:
  `test_rejects_a_constant_operation_that_would_trap`.
- [x] Mutable variable references, calls, pointer/address operations, and
  runtime dependencies remain forbidden across the complete syntax tree,
  including skipped branches:
  `test_rejects_runtime_dependencies_even_when_short_circuited`.
- [x] Evaluated zero and nonzero bit patterns select `.bss` and `.data`:
  `test_constant_expression_results_select_data_or_bss`.
- [x] The exact file-backed program combines all major constant-expression
  families with runtime global reads and returns `42`:
  `test_generated_constant_expression_program_returns_expected_result`.
