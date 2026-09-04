# Atomic-access acceptance checklist

This checklist maps the initial atomic memory and fence contract to permanent
tests. The file-backed native acceptance program is
`examples/atomic_access.my` and must compile, link, execute, and return `42`.

- [x] The lexer reserves every operation and memory-order word:
  `test_tokenizes_atomic_access_and_order_keywords`.
- [x] Value-returning operations parse as dedicated expressions while stores
  and fences parse as statements:
  `test_parses_atomic_operations_orders_and_fences`.
- [x] Truncated calls and missing memory orders receive parser diagnostics:
  `test_reports_truncated_atomic_syntax`.
- [x] Integer and pointer values retain their exact types, fetch operations
  remain integer-only, and contextual operands adopt the pointee type:
  `test_atomic_operations_accept_integer_and_pointer_values`.
- [x] Invalid pointer/value types, Boolean and aggregate accesses, invalid
  operation orders, invalid compare-exchange order pairs, and relaxed fences
  are rejected: `test_rejects_invalid_atomic_types_and_orders`.
- [x] Loads, stores, exchanges, compare-exchanges, arithmetic and bitwise fetch
  operations, alignment guards, and compiler/thread fences lower to their
  documented x86-64 instruction families:
  `test_generates_width_specific_x86_64_atomic_operations_and_fences`.
- [x] Pointer, expected, desired, and other value operands retain once-only
  left-to-right evaluation:
  `test_atomic_operations_evaluate_call_operands_left_to_right`.
- [x] The exact file-backed program combines all operation families, all
  memory orders, integer widths, pointer-valued atomic access, fences, success
  and failure paths, then returns `42`:
  `test_generated_atomic_access_program_returns_expected_result`.
