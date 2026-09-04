# Address foundation acceptance checklist

This checklist maps the initial raw-address contract to permanent tests. The
file-backed native acceptance program is `examples/address_operations.my` and
must compile, link, execute, and return `42`.

- [x] The lexer reserves `to_address`, `from_address`, and `ptrcast`:
  `test_tokenizes_explicit_address_conversion_keywords`.
- [x] Pointer `+`/`-`, pointer indexing, and all three explicit conversion forms
  parse into structured expression nodes:
  `test_parses_pointer_arithmetic_indexing_and_address_conversions`.
- [x] Truncated conversion forms receive parser diagnostics rather than internal
  exceptions: `test_reports_truncated_address_conversion_syntax`.
- [x] Pointer offsets accept exactly `i64` or `u64`, keep the pointer type, and
  reject pointer-pointer subtraction and integer-plus-pointer:
  `test_pointer_offsets_indices_and_address_conversions_resolve_types` and
  `test_rejects_invalid_pointer_address_operations`.
- [x] Pointer indexing requires `u64`, is unchecked, and produces a place even
  from a temporary pointer expression: semantic diagnostics,
  `test_pointer_offsets_indices_and_address_conversions_resolve_types`, and
  `test_pointer_offsets_scale_and_pointer_indices_are_unchecked`.
- [x] `to_address` returns `u64`, `from_address<*T>` accepts only `u64`, and
  `ptrcast<*T>` requires pointer source and target types: positive semantic
  tracing and `test_rejects_invalid_pointer_address_operations`.
- [x] Address conversion accepts zero and preserves arbitrary bits without
  dereferencing them: the semantic tracer and `examples/address_operations.my`.
- [x] Code generation scales offsets by the completed pointee size, performs
  wrapping 64-bit arithmetic, emits no raw-pointer bounds trap, and lowers
  address conversions without runtime conversion instructions:
  `test_pointer_offsets_scale_and_pointer_indices_are_unchecked` and the native
  acceptance program.
- [x] The exact file-backed program combines signed and unsigned displacement,
  pointer subtraction by an integer, struct-size scaling, unchecked indexing,
  indexed field places, address round trips, pointer reinterpretation, and
  top-of-address-space wrapping before returning `42`:
  `test_generated_address_operations_program_returns_expected_result`.
