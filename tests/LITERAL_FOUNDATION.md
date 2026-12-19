# Literal foundation acceptance

The implemented rules live in [the language specification](../docs/language-specification.md). The permanent regression
suite is [test_literals.py](test_literals.py). Its native acceptance test compiles
[literal_library.my](programs/literal_library.my) and
[literal_foundation.my](programs/literal_foundation.my) independently, links them,
checks read-only COFF/PE flags and relocations, and executes with result 42.

| Capability | Coverage |
| --- | --- |
| All five spellings and decoded values | `test_decoded_tokens`; native programs |
| UTF-8 byte lengths, non-BMP scalars, no normalization | Decoder/location tests; native UTF-8 checks |
| ASCII byte characters and arbitrary escaped bytes | Decoder and invalid-literal tests; native binary values |
| Explicit NUL, embedded-NUL rejection, empty strings | Decoder/rejection tests; native empty/terminated arrays |
| Empty literal as the only read-only object | Standalone empty-literal native link/execution test |
| Simple, hex, and Unicode escapes | Decoder/rejection tests; native escaped bytes |
| Exact two-digit hex consumption | Decoder `\x41B` / `\xABC` cases |
| Malformed, truncated, multiscalar, and surrogate diagnostics | Invalid-literal and every-prefix truncation tests |
| Fixed `u8`/`u32` character types | Constant tests and invalid-type cases |
| Literal/repetition-only outer array inference | Valid/global tests; native numbers, rows, copies, shadowing |
| No inference in signatures, fields, or nested dimensions | Inference boundary tests |
| Exact lengths, no padding/truncation, no decay | Invalid-use cases |
| Read-only literal places and explicit mutable copies | Invalid-write cases; native copies, arguments, returns |
| Static addresses, byte offsets, and lifetime past return | Pooling/relocation test; native persistent pointers |
| Direct literal indexing at compile time/runtime | Constant/index tests; native constant/dynamic subscripts |
| Constexpr integration without aggregate constexpr | Character/index constants and rejected aggregate declaration |
| Existing repetition evaluation order, including zero length | Native `tick()` counter |
| Read-only volatile/atomic reads | Native load checks; write-rejection cases |
| Cross-unit symbol isolation and exported literal-backed data | Independently compiled native pair |
| No runtime encoding/allocation/startup requirement | Native link with `-nostdlib` |

Array-length query syntax, raw/multiline strings, interpolation, and a runtime
string library are not part of this milestone.
