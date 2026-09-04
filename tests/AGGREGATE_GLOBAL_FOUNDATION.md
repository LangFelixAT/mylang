# Aggregate-global acceptance checklist

This checklist maps recursive aggregate constants and static storage to
permanent tests. The file-backed native acceptance program is
`examples/aggregate_globals.my` and must compile, link, execute, and return
`42`.

- [x] Arrays and structures form recursive typed constants, structure fields
  are retained in layout order, array repetition copies one constant value, and
  serialization uses exact little-endian bytes:
  `test_builds_recursive_aggregate_constants_in_layout_order`.
- [x] Natural structure padding is zero, nonzero representations use `.data`,
  all-zero representations use `.bss`, and zero-length arrays retain alignment:
  `test_aggregate_constant_bytes_drive_data_and_bss_emission`.
- [x] Calls and pointer/address conversions remain invalid within nested
  aggregate constants, while a zero-count repetition still evaluates a
  trapping source expression:
  `test_rejects_runtime_or_trapping_aggregate_initializers`.
- [x] The exact file-backed program exercises nested initialization, global
  field/index reads and writes, whole-aggregate copies, address-taking,
  aggregate arguments and returns, and both static sections:
  `test_generated_aggregate_globals_program_returns_expected_result`.
