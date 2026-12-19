# Streaming word count

This is a native Windows x64 filter written in two MyLang source units.
It reads standard input until EOF and prints three decimal counts in order
followed by a newline.

| Field | Rule |
| --- | --- |
| Lines | Number of LF bytes. A trailing fragment without LF adds no line. |
| Words | Runs of bytes outside ASCII whitespace (9 through 13 and 32). |
| Bytes | Every input byte, including NUL, CR and non-ASCII bytes. |

## Build and run

From the repository root in PowerShell, with Python 3.12+ and LLVM
(`clang`, `lld-link`, `llvm-dlltool`) on PATH, run

```powershell
python -m compiler check examples/wc/main.my examples/wc/core.my
python -m compiler build examples/wc/main.my examples/wc/core.my --def examples/wc/kernel32.def -o build/wc.exe
python -c "import subprocess; subprocess.run(['build/wc.exe'], input=b'hello world\nagain', check=True)"
```

The last command sends exactly 17 bytes. The expected output is

```text
1 3 17
```

For file input in a Windows command prompt, use `build\wc.exe < README.md`.
A PowerShell text pipeline may re-encode text or change line endings. Use
binary input for byte-for-byte comparisons.

## Design

[core.my](core.my) exports a pure counting function. The caller passes a
`Counts` structure by value, a pointer to read-only bytes and a byte count.
A single Boolean tracks whether the previous chunk ended inside a word.
The caller must supply enough readable memory. The three unsigned 64-bit
counters wrap on overflow.

[main.my](main.my) owns Windows I/O, a 4,096-byte static input buffer and
a 63-byte decimal output buffer. The compiler resolves `len(input)` and
`len(output)` at compile time. The executable calls the four Windows API
functions in [kernel32.def](kernel32.def). It treats a successful zero-byte
read and a closed input pipe (`ERROR_BROKEN_PIPE`) as EOF and retries short
writes. Exit status 0 means success, 1 means an input error and 2 means an
output error. The program accepts no filename options or locale settings.

## Verify

```powershell
python -m pytest tests/test_wc.py
```

The [native tests](../../tests/test_wc.py) pass both pipes and files to the
executable. They check empty input, binary data, a split CRLF, words spanning
multiple reads, long streams and failures on invalid handle permissions.

See the [build guide](../../docs/build.md) for toolchain setup and diagnostics.
