# Volatile-access acceptance checklist

This checklist maps the initial machine-facing volatile contract to permanent
tests. The file-backed native acceptance program is
`examples/volatile_access.my` and must compile, link, execute, and return `42`.

- [x] The lexer reserves `volatile_load` and `volatile_store`:
  `test_tokenizes_volatile_access_keywords`.
- [x] Loads parse as dedicated expressions and stores as statement-only nodes:
  `test_parses_volatile_load_expression_and_store_statement`.
- [x] Truncated load and store forms receive parser diagnostics rather than
  internal exceptions: `test_reports_truncated_volatile_access_syntax`.
- [x] Integer and pointer pointees are accepted, results retain the pointee
  type, contextual store literals use that type, and discarded volatile loads
  remain valid observable statements:
  `test_volatile_accesses_accept_integer_and_pointer_values`.
- [x] Non-pointers, `bool`, arrays, structs, and mismatched store values are
  rejected: `test_rejects_invalid_volatile_accesses` and
  `test_rejects_volatile_aggregate_store`.
- [x] Every signed and unsigned integer width and pointer width lowers to
  exactly one correctly sized load or store:
  `test_volatile_accesses_use_exactly_one_width_specific_memory_operation`.
- [x] Pointer and value expressions containing function calls retain correct
  left-to-right evaluation and stack behavior:
  `test_volatile_store_evaluates_call_operands_left_to_right` and
  `test_generated_volatile_access_program_returns_expected_result`.
- [x] The exact file-backed program combines discarded reads, integer widths,
  pointer-valued volatile access, nested pointers, and call operands before
  returning `42`:
  `test_generated_volatile_access_program_returns_expected_result`.
