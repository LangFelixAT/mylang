# MyLang standard library

The library consists of optional MyLang source units. The [core](core/)
uses caller-owned memory and has no operating-system imports. The
[Windows layer](windows/) provides synchronous byte I/O and file handles.
The [measurement report](../examples/stdlib/) combines both in a native
Windows program.

## Use a function

Declare the imported function with its exact MyLang type and include its
source unit in the compiler command. The compiler checks public signatures
and reachable structure layouts across the supplied units.

```text
extern "mylang" bool parse_i64(*const u8 data, u64 count, *i64 result);

i64 main() {
    const [_]u8 text = "42";
    i64 answer = 0;
    if (!parse_i64(&text[0], len(text), &answer)) {
        return 1;
    }
    return answer;
}
```

With this saved as `answer.my` in the repository root, run

```powershell
python -m compiler build answer.my stdlib/core/integer.my -o build/answer.exe
.\build\answer.exe
$LASTEXITCODE
```

The expected exit code is 42. The Python compiler and LLVM tools are needed
only at build time. Each unit links independently except that `bytes.my`
requires `memory.my`. The Windows unit requires its import definitions.

## Core contracts

Use the exported declarations in each linked source as the signature
reference. Byte lengths and element counts are unsigned 64-bit quantities.
The caller owns every buffer for the duration of a call and supplies valid,
correctly aligned ranges of the stated size. Raw pointers cannot prove
capacity. A zero count causes no memory access to the corresponding range.
Output pointers for successful parsing must designate a writable integer.

### [Memory](core/memory.my)

| Operation | Contract |
| --- | --- |
| `mem_fill(dst, capacity, byte, count)` | Fill the first count bytes. |
| `mem_copy(dst, capacity, src, count)` | Copy in the correct direction for overlapping ranges, including self-copy. |
| `mem_compare(a, b, count)` | Lexicographic unsigned byte comparison returning −1, 0 or 1. |

Fill and copy return false without writes when count exceeds destination
capacity. Otherwise they return true. Comparison can stop at the first
difference and is unsuitable for constant-time comparisons.

### [Counted byte strings](core/bytes.my)

A string is a pointer and a byte count. Embedded zero bytes are ordinary
data. There is no implicit decoding, allocation or terminator scan.

| Operation | Contract |
| --- | --- |
| `bytes_find(data, size, byte)` | First matching offset, or size if absent. |
| `bytes_search(data, size, needle, count)` | First matching byte sequence, or size if absent. An empty needle matches at zero. Worst-case time is proportional to size × count. |
| `bytes_equal(a, n, b, m)` | Identical sizes and contents. |
| `bytes_starts_with(data, size, prefix, count)` | Test a prefix. An empty prefix matches. |
| `bytes_ends_with(data, size, suffix, count)` | Test a suffix. An empty suffix matches. |
| `cstr_length(data, limit)` | Count bytes before the first NUL. The result equals limit if no NUL was found in range. |
| `ascii_space(byte)` | Recognize ASCII 9 through 13 and 32. |
| `ascii_lower(byte)` | Map ASCII A through Z to lowercase and leave other bytes unchanged. |

### [Decimal integers](core/integer.my)

- `format_u64(dst, capacity, value)` and `format_i64(dst, capacity, value)`
  return the number of ASCII bytes written. They add no terminator or
  padding. An insufficient buffer returns zero and remains unchanged.
  Twenty bytes suffice for either type, including −9223372036854775808.
- `parse_u64(data, count, result)` accepts one or more decimal digits.
  `parse_i64(data, count, result)` also accepts one leading minus sign.
  Leading zeros are allowed. A plus sign, whitespace, an empty input or
  overflow returns false and leaves the output unchanged. Successful calls
  store the exact value and return true.

### [Algorithms](core/algorithm.my)

- `sort_i64(data, count)` returns the input pointer after sorting in ascending
  order. Iterative heapsort uses constant auxiliary space and O(n log n)
  worst-case time. Equal values need no stable order.
- `lower_bound_i64(data, count, key)` expects ascending order. Binary search
  returns the first index with value at least key, or count if none exists.
  The result is a valid insertion position, including for an empty range.

## [Windows x64 I/O](windows/io.my)

Include `stdlib/windows/io.my --def stdlib/windows/kernel32.def` with the
source units in a build command. Standard handles are borrowed. A caller
owns every successfully opened file handle and closes it exactly once.

| Operation | Contract |
| --- | --- |
| `io_stdin()`, `io_stdout()`, `io_stderr()` | Get a standard handle. A missing or invalid handle will fail a nonempty I/O operation. |
| `io_read(handle, dst, capacity)` | Read up to 65,536 bytes once. Return a positive byte count, zero for EOF, a closed input pipe or zero capacity, and −1 for failure. |
| `io_write_all(handle, src, count)` | Retry short writes until complete. False indicates an error or no progress. A prefix might have been written. |
| `file_open_read(path, size)` | Open an existing file for reading. Return zero on failure. |
| `file_create_new(path, size)` | Create a new writable file. Return zero on failure, including when a file already exists. |
| `file_close(handle)` | Close an owned file handle and report success. |

File paths are counted UTF-8 bytes **without** a trailing NUL. The Windows
layer rejects empty paths, embedded zero bytes, invalid UTF-8 and paths that
exceed 511 UTF-16 code units after conversion. Windows path and sharing rules
still apply. File contents and redirected streams are binary. Console
interpretation depends on the active Windows code page. Calls can block.
There is no background I/O, rollback of partially written files or automatic
handle management.

## Verification

Run the [native acceptance suite](../tests/test_stdlib.py) from a Windows
checkout with Python, pytest, Clang, LLD and llvm-dlltool available.

```powershell
python -m pytest tests/test_stdlib.py
```

The tests compare decimal conversion, sorting, lower bounds and streamed
reports with Python results. They exercise overlapping copies, invalid
ranges, embedded NULs, malformed paths, a binary pipe larger than 128 KiB,
and the signed and unsigned 64-bit boundaries. The core programs link
without Windows import definitions. The reporting program uses only the
seven imports listed in [kernel32.def](windows/kernel32.def).

See the [build guide](../docs/build.md) for toolchain setup and diagnostics.
