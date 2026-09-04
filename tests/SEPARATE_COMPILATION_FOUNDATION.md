# Separate compilation acceptance checklist

This checklist maps independent MyLang source units to permanent tests. The
file-backed pair `examples/separate_library.my` and
`examples/separate_main.my` must be compiled by separate compiler processes,
assembled into separate objects, linked, executed, and return `42`.

- [x] Normal semantic analysis continues to require a hosted `main`, while
  explicit library analysis permits its absence:
  `test_library_analysis_allows_a_source_unit_without_main`.
- [x] Library mode removes only the entry-point existence requirement and still
  checks the signature of a present `main`:
  `test_library_analysis_still_validates_a_present_main`.
- [x] The CLI accepts `--library` and emits library assembly without an
  implicit `.globl main`: `test_cli_library_mode_compiles_without_main`.
- [x] Default CLI behavior still diagnoses a source unit without `main`:
  `test_cli_program_mode_continues_to_require_main`.
- [x] Two independent compiler processes and assembler invocations exchange
  exported/imported functions, mutable data, aggregate values, and a static
  relocation while identical private names remain object-local:
  `test_independently_compiled_mylang_units_link_and_return_42`.
