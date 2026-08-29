# Pointer foundation acceptance checklist

This checklist maps the initial raw-pointer contract to permanent tests. The
file-backed native acceptance program is `examples/pointers.my` and must compile,
link, execute, and return `42`.

- [x] Recursive prefix pointer types in function returns, parameters, and locals:
  `test_parses_pointer_types_and_address_of_expression`.
- [x] Address-of accepts variables and dereferences and produces the corresponding
  pointer type: parser and semantic pointer tests plus the native acceptance
  program.
- [x] Address-of rejects temporary values with an operator-local diagnostic:
  `test_address_of_rejects_a_temporary_value`.
- [x] Dereference requires a pointer and produces its pointee type:
  `test_address_of_and_dereference_resolve_pointer_types` and
  `test_dereference_rejects_a_non_pointer_operand_cleanly`.
- [x] Dereference is an assignable place with exact pointee type checking:
  `test_parses_assignment_through_a_pointer_place` and
  `test_assignment_through_pointer_requires_the_pointee_type`.
- [x] Other expressions are not assignment targets:
  `test_assignment_rejects_a_non_place_target`.
- [x] Pointer equality requires identical pointer types:
  `test_pointer_equality_requires_identical_pointer_types`.
- [x] Address generation, typed loads, and address-first/value-second stores:
  `test_generates_pointer_addresses_loads_and_stores`.
- [x] One-, two-, four-, and eight-byte pointer accesses with correct extension:
  `test_pointer_memory_access_uses_the_pointee_width`.
- [x] Truncated pointer syntax reports clean parser errors:
  `test_reports_truncated_pointer_syntax`.
- [x] Aliasing, nested pointers, pointer parameters and returns, equality,
  call-based store targets, and narrow writes execute as native code:
  `test_generated_pointer_program_returns_expected_result`.