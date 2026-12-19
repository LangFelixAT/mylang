# Your first MyLang program

Use PowerShell in a fresh checkout. Python 3.12 or newer is enough to
inspect a program. To build an executable you also need Windows x64 and
the Windows LLVM tools on PATH.

```powershell
git clone https://github.com/LangFelixAT/mylang.git
Set-Location mylang
python --version
python -m compiler --version
```

The last command prints `mylangc 1.0.0`. Run every example below from this
directory. The compiler has no third-party runtime dependencies.

## Read and check the program

```powershell
Get-Content examples/fibonacci.my
python -m compiler check examples/fibonacci.my
```

Execution starts at `i64 main()`. It calls `fibonacci(10)`. Each recursive
call returns its argument below 2 and otherwise adds the previous two
Fibonacci numbers. The checker verifies the signatures and return paths
without writing any output files.

## See what the compiler sees

```powershell
python -m compiler examples/fibonacci.my --emit-ir -O1 -o build/fib.ir
Get-Content build/fib.ir
python -m compiler examples/fibonacci.my -O1 -o build/fib.s
Get-Content build/fib.s
```

Find the first branch in the IR. One path immediately returns the argument.
The other contains two calls. The optimizer works within a single function,
so the recursive calls still execute at runtime. Try the
[constant-folding example](architecture.md) to see a calculation disappear.

## Build and run on Windows

Install the Windows x64 distribution of LLVM with Clang and LLD. If PowerShell
cannot find the commands, add its `bin` directory to PATH in this session.
For a default installation use `$env:Path = "$env:ProgramFiles\LLVM\bin;$env:Path"`.

```powershell
Get-Command clang, lld-link
python -m compiler build examples/fibonacci.my -O1 -o build/fib.exe
if ($LASTEXITCODE -ne 0) { throw "Compilation failed" }
.\build\fib.exe
$LASTEXITCODE
```

Expect **55**. This program returns a process status and writes nothing to
the console. For text output, [build the word counter](../examples/wc/README.md).
Programs using DLL definitions also need `llvm-dlltool`.

## Install the command

To use the compiler outside this checkout, install it into a virtual environment.
Using the environment's executable directly works without shell activation.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\mylangc.exe check examples/fibonacci.my
```

The wheel contains the compiler. Keep the checkout for [library sources](../stdlib/README.md)
and examples. See the [build guide](build.md) for all compilation modes.
