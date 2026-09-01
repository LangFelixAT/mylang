# Struct foundation acceptance checklist

This checklist maps the initial nominal-structure contract to permanent tests.
The file-backed native acceptance program is `examples/structs.my` and must
compile, link, execute, and return `42`.

- [x] Top-level definitions, named fields, literals, and postfix access:
  `test_parses_struct_definition_literal_and_field_access`.
- [x] Recursive parsed and resolved type models include nominal structures:
  parser, semantic-layout, and type-formatter tests.
- [x] Fields use declaration-order natural size, alignment, padding, and tail
  padding: `test_analysis_resolves_struct_fields_and_natural_layout`.
- [x] Duplicate/empty definitions, duplicate fields, unknown types, and
  recursive-by-value layouts are rejected: `test_rejects_invalid_struct_definitions`.
- [x] Recursion through a raw pointer has finite layout and is accepted:
  `test_allows_recursive_structs_through_pointers`.
- [x] Every field is initialized exactly once with the exact field type:
  `test_rejects_invalid_struct_initializers`.
- [x] Field access is type checked, while implicit whole-struct equality is
  rejected: `test_rejects_unknown_fields_and_struct_equality`.
- [x] Malformed and truncated struct syntax produces clean parser diagnostics:
  `test_reports_malformed_struct_syntax`.
- [x] Field access is a place when its base is a place, supporting reads,
  writes, address-of, dereference, and chained nested access: code-generation
  tracer and the native acceptance program.
- [x] Declarations and assignments copy complete independent values:
  `test_generated_struct_values_copy_independently`.
- [x] Parameters and returns preserve by-value semantics through the internal
  aggregate ABI: `test_generated_struct_parameters_and_returns_are_by_value`.
- [x] Padded and nested structs, literals from existing struct values, pointers,
  chained fields, calls, copies, hidden returns, and stack-passed aggregate
  arguments execute together as native code:
  `test_generated_struct_program_returns_expected_result`.
