# Verifying a hosted MyLang release

Run the [release verifier](../tools/verify_release.py) on Windows x64 from the repository root. Use 64-bit Python 3.12,
Git and Windows LLVM with Clang, LLD and llvm-dlltool. The compiler itself
has no Python package dependencies. The release tool uses pip, setuptools
and pytest from the Python environment that launches it.

```powershell
Get-Command git, clang, lld-link, llvm-dlltool
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade "pip>=23" "setuptools>=77.0.3,<83" "pytest>=8,<10"
.\.venv\Scripts\python.exe tools/verify_release.py
```

For a 1.0.0 release, replace the last command above with the version-pinned
invocation below. It retains the wheel after all checks pass.

```powershell
git status --short
.\.venv\Scripts\python.exe tools/verify_release.py --expect-version 1.0.0 --output dist
```

Review any local changes before treating the result as evidence for a
specific commit. The tool copies **current working files**, including
uncommitted edits and non-ignored new files reported by Git. Deleted files,
ignored build products and Git metadata are absent. It uses separate
temporary trees for package construction and source tests. Use a clean
checkout to verify only committed content. Reserve a few hundred megabytes
of temporary space for the native suite and raw Julia frames.

## What the verifier checks

1. Confirm the Windows x64 environment, record the Python and Clang versions
   and check project metadata. Build a single wheel without package-index
   access or a cached wheel. Verify its MIT metadata and license text. Install it without dependencies into a fresh
   virtual environment. Run both the console command and the isolated
   Python module outside the checkout and compare their versions.
2. Check valid and invalid sources. Confirm that a failing check returns 1
   and reports the offending line with a caret. Exercise typed IR emission
   and assembly generation.
3. Check that the [first program](getting-started.md) returns 55 at both levels.
   Build and execute the separate compilation and callback reduction examples, the streaming word
   counter and the standard library summary application at both optimization
   levels. Check the first two programs’ exit codes, a binary input spanning
   the 4096-byte read boundary, and exact console and file output.
4. Compile the Julia renderer with optimization. Capture the full native
   byte stream, verify its SHA-256 digest and compare 100 pixels per frame
   with the independent Python calculation. This gate requires no Pillow.
5. Run the entire pytest suite in the separate source snapshot. Missing
   tests, skipped tests or failures block acceptance. A successful run
   prints the test count, wheel name and SHA-256 digest. The optional
   output directory receives the tested wheel only after these gates pass.

Run time varies with CPU and process startup costs. The tool prints commands
as it reaches them, imposes subprocess time limits and exits with status 1
on gate failure. An old wheel in the output directory does not indicate
success. Check the exit status and the reported digest. The script does
not publish, tag, or change the checked-out branch.

The [Windows workflow](../.github/workflows/hosted.yml) uses the same
script on pushes, pull requests and manual runs. The runner must have
Windows LLVM under Program Files. Successful workflows retain the wheel
as a workflow artifact for seven days, subject to repository access settings.

## Reading diagnostics

`mylangc check` and `mylangc build` keep the file, line and column on the
first line. Locations are one-based. The following lines show the source
and the indicated character.

```text
broken.my:2:12: unknown variable 'missing'
2 |     return missing;
  |            ^
```

A tab counts as one character in the location and expands to four-column
tab stops in the display. The original assembly command keeps its concise
single-line diagnostic. File errors and errors without a valid source
position omit the excerpt. Run `python -m pytest tests/test_diagnostics.py`
for focused checks without LLVM.
