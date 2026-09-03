# Array foundation acceptance checklist

This checklist maps the initial fixed-array contract to permanent tests. The
file-backed native acceptance program is `examples/arrays.my` and must compile,
link, execute, and return `42`.

- [x] The lexer recognizes `[` and `]`, while `usize` is not reserved as a
  primitive type: `test_tokenizes_array_punctuation` and
  `test_usize_is_not_a_reserved_primitive_type`.
- [x] Recursive `[N]T` types, explicit literals, and postfix indexing parse into
  structured syntax nodes: `test_parses_array_types_literals_and_indexing`.
- [x] Resolved array types retain their element type and length recursively:
  `test_formats_recursive_array_types`.
- [x] Arrays use contiguous element layout, element alignment, and lengths that
  participate in type identity: `test_analyzes_array_layout_initialization_and_index_places`.
- [x] Zero-length arrays are valid, have zero size, retain element alignment, and
  participate in enclosing struct layout: `test_allows_zero_length_arrays`.
- [x] Explicit literals initialize every element exactly once and repetition
  literals require the declared length: `test_rejects_invalid_array_operations`.
- [x] `[value; N]` evaluates `value` once and then copies it into all elements:
  `test_generated_arrays_copy_across_repetition_calls_and_returns`.
- [x] Indices have type `u64`; narrower unsigned values require explicit
  widening, constant out-of-bounds indices are rejected, and dynamic
  out-of-bounds indices reach an explicit trap path: semantic diagnostics and
  `test_generated_array_index_assignment_returns_expected_result`.
- [x] Indexing is a place when its base is a place, supporting reads, writes,
  address-of, nested indexing, and chained struct fields: the semantic tracer
  and `examples/arrays.my`.
- [x] Arrays never decay to pointers; element addresses require explicit `&`:
  the type model, pointer rules, and native acceptance program.
- [x] Declarations, assignments, parameters, and returns copy complete independent
  array values: `test_generated_arrays_copy_across_repetition_calls_and_returns`.
- [x] Array arguments and hidden array returns work across register and stack
  positions in the internal aggregate ABI: `test_generated_array_program_returns_expected_result`.
- [x] Nested arrays, arrays in structs, arrays of structs, zero-length arrays,
  pointers to complete arrays and elements, dynamic indices, copies, calls, and returns execute
  together as native code: `test_generated_array_program_returns_expected_result`.
- [x] Malformed and truncated array syntax produces clean parser diagnostics:
  `test_reports_malformed_array_syntax`.
- [x] Implicit whole-array equality is rejected:
  `test_rejects_invalid_array_operations`.
