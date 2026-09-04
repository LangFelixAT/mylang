# Pointer-valued global initializer acceptance checklist

This checklist maps relocatable static addresses to permanent tests. The
file-backed native acceptance program is
`examples/pointer_global_initializers.my` and must compile, link, execute, and
return `42`.

- [x] Pointer globals accept absolute and symbol-relative compile-time values:
  `test_builds_symbolic_address_constants_and_nested_relocations`.
- [x] Addresses of global array elements and structure fields become exact
  symbol-plus-byte-addend values:
  `test_builds_symbolic_address_constants_and_nested_relocations` and the
  native acceptance program.
- [x] Pointer arithmetic, `ptrcast`, `to_address`, and `from_address` preserve
  relocatable addresses while using ordinary type and scaling rules: the
  constant-model test, `test_formats_negative_symbol_addends`, and native
  acceptance program.
- [x] Pointer values may occur recursively in arrays and structures, including
  forward and self references: the constant-model test and native acceptance
  program.
- [x] Static images preserve deterministic bytes and carry ordered eight-byte
  relocation records at their exact layout offsets:
  `test_builds_symbolic_address_constants_and_nested_relocations`.
- [x] Relocatable objects use `.data` and emit `.quad symbol + addend`, while an
  absolute all-zero pointer can use `.bss`:
  `test_emits_symbol_relocations_and_keeps_absolute_zero_in_bss`.
- [x] Reading mutable globals, calling functions, pointer-rooted indexing, and
  out-of-range computed indices and compile-time pointer equality receive
  stable diagnostics; arbitrary integer operations over unresolved symbols are
  likewise rejected explicitly:
  `test_rejects_runtime_dependent_pointer_initializers`.
- [x] The exact file-backed program is assembled and linked by Clang/LLD, then
  validates every address at runtime and returns `42`:
  `test_generated_pointer_global_initializer_program_returns_expected_result`.
