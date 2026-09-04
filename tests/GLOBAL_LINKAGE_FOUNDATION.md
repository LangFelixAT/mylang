# Global linkage acceptance checklist

This checklist maps imported and exported data symbols to permanent tests. The
file-backed native pair `examples/global_linkage.my` and
`examples/global_linkage.s` must compile, assemble, link, execute, and return
`42`.

- [x] `extern "mylang" T name;` and
  `export "mylang" T name = expression;` parse into distinct structured global
  declarations: `test_parses_imported_and_exported_global_declarations`.
- [x] Truncated declarations, an initializer on an import, and a missing
  initializer on an export receive parser diagnostics:
  `test_reports_malformed_global_linkage_declarations`.
- [x] Imports are ordinary typed places for reads, writes, address-taking, and
  static relocations: `test_imported_globals_are_typed_addressable_symbols`.
- [x] Only `"mylang"` data linkage is accepted, and duplicate or colliding
  top-level declarations are rejected: `test_rejects_invalid_global_linkage`.
- [x] Imports emit `.extern` without storage, exports emit `.globl` with normal
  scalar or aggregate storage, private globals remain unexported, and
  relocations may name imported objects or subobjects:
  `test_emits_external_and_global_data_symbols`.
- [x] The exact file-backed MyLang/assembly pair proves both linkage directions
  and returns `42`:
  `test_generated_global_linkage_program_returns_expected_result`.
