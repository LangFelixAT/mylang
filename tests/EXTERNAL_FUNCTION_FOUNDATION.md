# External-function acceptance checklist

This checklist maps the external MyLang and Win64 boundaries to permanent tests.
The file-backed MyLang source is `examples/external_function.my`, its separately
assembled implementation is `examples/external_function.s`, and the linked
program must return `42`.

- [x] The lexer reserves `extern` and recognizes a same-line quoted ABI name:
  `test_tokenizes_external_declaration_abi_string`.
- [x] Unterminated ABI names and unsupported escape syntax receive precise
  lexer diagnostics: `test_rejects_invalid_abi_strings`.
- [x] A bodyless external signature parses as a dedicated AST declaration:
  `test_parses_external_mylang_function_declaration`.
- [x] Truncated declarations, missing semicolons, and accidental bodies receive
  parser diagnostics: `test_reports_malformed_external_declarations`.
- [x] External functions enter the ordinary signature table and reject wrong
  argument counts and types:
  `test_external_mylang_function_uses_normal_signature_checks` and
  `test_external_calls_reject_invalid_arguments`.
- [x] Unsupported ABIs, duplicate parameters, collisions with definitions, and
  an external-only `main` are rejected:
  `test_reports_an_unsupported_external_abi`,
  `test_reports_duplicate_parameters_in_an_external_declaration`,
  `test_external_declaration_and_definition_cannot_share_a_name`, and
  `test_external_declaration_cannot_replace_the_main_definition`.
- [x] Win64 declarations accept integer, Boolean, and pointer signatures while
  rejecting aggregate parameters and results:
  `test_external_win64_function_accepts_scalar_signatures` and
  `test_external_win64_function_rejects_aggregate_signatures`.
- [x] Code generation emits an unmangled `.extern` plus a normal MyLang call,
  without generating a body:
  `test_generates_an_external_symbol_call_without_a_body`.
- [x] Clang/LLD separately assemble the generated MyLang assembly and the
  hand-written provider, link both, and execute a result of `42`:
  `test_generated_external_function_program_returns_expected_result`.
- [x] Win64 lowering provides four register arguments, later stack arguments,
  32-byte shadow space, nested-call alignment, and narrow result normalization:
  `test_generates_win64_register_stack_shadow_and_result_rules`.
- [x] The six-argument file-backed Win64 program links to its hand-written
  provider and returns `42`:
  `test_generated_win64_external_program_returns_expected_result`.
- [x] `export "mylang"` parses as an explicit property of a definition, while
  malformed prefixes receive parser diagnostics:
  `test_tokenizes_exported_function_prefix`,
  `test_parses_exported_mylang_function_definition`, and
  `test_reports_malformed_exported_function_definitions`.
- [x] Exported definitions keep ordinary MyLang type checking; unsupported
  export ABIs and an explicitly exported `main` are rejected:
  `test_exported_mylang_function_is_an_ordinary_typed_definition` and
  `test_rejects_invalid_exported_function_abis`.
- [x] Only selected definitions receive an unmangled `.globl` directive:
  `test_exports_only_explicit_mylang_function_definitions`.
- [x] The file-backed assembly bridge calls an exported MyLang definition and
  the complete round trip returns `42`:
  `test_assembly_calls_an_exported_mylang_function_and_returns_expected_result`.
