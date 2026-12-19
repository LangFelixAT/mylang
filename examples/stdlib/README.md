# Measurement report

This native Windows x64 example streams signed decimal readings from
`readings.txt`, computes their count and range, and writes the same CSV to
standard output and a **new** `summary.csv` in the working directory.

[main.my](main.my) handles files and formatting. [summary.my](summary.my)
preserves an unfinished number between reads. It passes a summary by pointer
across the source-unit boundary and has no Windows imports. All conversions,
byte operations and I/O come from the [standard library](../../stdlib/).

## Run the sample

Use PowerShell at the repository root with Python 3.12+, Clang, lld-link
and llvm-dlltool on PATH. The following commands build the program and run
the fixture in a fresh directory.

```powershell
python -m compiler build examples/stdlib/main.my examples/stdlib/summary.my stdlib/core/memory.my stdlib/core/bytes.my stdlib/core/integer.my stdlib/windows/io.my --def stdlib/windows/kernel32.def -o build/summary.exe
if ($LASTEXITCODE -ne 0) { throw "Build failed" }
$run = New-Item -ItemType Directory -Path (Join-Path build ([guid]::NewGuid()))
Copy-Item examples/stdlib/readings.txt $run.FullName
Push-Location $run.FullName
try {
    ..\summary.exe
    if ($LASTEXITCODE -ne 0) { throw "Report failed" }
    Get-Item summary.csv
} finally {
    Pop-Location
}
```

The included [readings](readings.txt) produce

```csv
count,min,max
8,-9,13
```

## Input and failure behavior

Use one or more signed 64-bit decimal values separated by ASCII whitespace.
A token may contain an optional leading minus sign and must fit in 20 bytes.
Leading zeros are accepted within that limit. The last number does not need
a trailing newline. The parser reads 4 KiB at a time and uses a fixed amount
of storage regardless of the input file size.

| Exit code | Meaning |
| --- | --- |
| 0 | Report written and echoed. |
| 1 | Cannot open readings.txt. |
| 2 | Read or input close failure. |
| 3 | No numbers, invalid token or out-of-range value. |
| 4 | Cannot create summary.csv, including when it already exists. |
| 5 | Write or output close failure. A partial file may remain. |
| 6 | Standard output failed after the file was written. |

The program only creates its output after validating the complete input.
A second run in the same directory leaves the original CSV untouched.

See the [build guide](../../docs/build.md) for toolchain setup and diagnostics.
