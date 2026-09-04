# Layout-query acceptance checklist

This checklist maps the compile-time layout-query contract to permanent tests.
The file-backed native acceptance program is `examples/layout_queries.my` and
must compile, link, execute, and return `42`.

- [x] The lexer reserves `sizeof` and `alignof`:
  `test_tokenizes_layout_query_keywords`.
- [x] Both queries parse as dedicated expression nodes and accept recursive
  pointer and array type syntax:
  `test_parses_layout_queries_over_recursive_type_syntax`.
- [x] Truncated query forms receive parser diagnostics rather than internal
  exceptions: `test_reports_truncated_layout_query_syntax`.
- [x] Integer, Boolean, pointer, array, zero-length-array, and nominal struct
  types resolve through the ordinary type model, and both queries have type
  `u64`: `test_layout_queries_resolve_every_current_type_and_return_u64`.
- [x] Unknown types and a `sizeof` result too large for `u64` receive semantic
  diagnostics rather than backend failures: `test_rejects_invalid_layout_queries`.
- [x] Zero-length arrays have size zero while retaining their element alignment:
  semantic coverage and `examples/layout_queries.my`.
- [x] Queries lower directly to immediate constants:
  `test_layout_queries_generate_immediate_constants`.
- [x] The exact file-backed program combines scalar, Boolean, pointer, padded
  struct, and zero-length-array layouts before returning `42`:
  `test_generated_layout_query_program_returns_expected_result`.
