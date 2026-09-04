# Scalar-global acceptance checklist

This checklist maps the first static-storage contract to permanent tests. The
file-backed native acceptance program is `examples/scalar_globals.my` and must
compile, link, execute, and return `42`.

- [x] Integer and Boolean declarations parse at top level and can be interleaved
  with functions: `test_parses_scalar_globals_between_function_definitions`.
- [x] Missing initializers, values, and semicolons receive parser diagnostics:
  `test_reports_truncated_global_declarations`.
- [x] Functions see globals regardless of source order, while locals shadow
  globals: `test_scalar_globals_are_visible_regardless_of_source_order_and_can_be_shadowed`.
- [x] Duplicate top-level names, unsupported aggregate/pointer types,
  runtime-dependent initialization, and type mismatches are rejected:
  `test_rejects_invalid_scalar_globals`.
- [x] Nonzero and zero globals use `.data` and `.bss` with natural alignment,
  while reads, writes, and address-taking use RIP-relative access:
  `test_scalar_globals_use_static_sections_and_rip_relative_access`.
- [x] Every integer width and `bool` use their exact storage directive,
  two's-complement bit pattern, and natural alignment:
  `test_scalar_global_storage_matches_every_type_width_and_alignment`.
- [x] The exact file-backed program combines reads, writes, address-taking,
  atomic access, local function calls, both static sections, and returns `42`:
  `test_generated_scalar_globals_program_returns_expected_result`.
