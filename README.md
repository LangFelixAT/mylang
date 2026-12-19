# MyLang

[![Windows CI](https://github.com/LangFelixAT/mylang/actions/workflows/hosted.yml/badge.svg?branch=main)](https://github.com/LangFelixAT/mylang/actions/workflows/hosted.yml)
[![Version](https://img.shields.io/badge/version-1.0.0-16766e)](CHANGELOG.md)
[![Target](https://img.shields.io/badge/target-Windows_x64-284765)](docs/build.md)
[![MIT](https://img.shields.io/badge/license-MIT-805320)](LICENSE)

MyLang is a statically typed systems language with a handwritten compiler.
It turns source into readable x86-64 assembly and builds native Windows
programs. The compiler runs in Python. The executables run without it.

[Get started](docs/getting-started.md) · [Language reference](docs/language-specification.md) · [Compiler internals](docs/architecture.md) · [All documentation](docs/README.md)

<p align="center">
  <a href="examples/raytracer/README.md"><img width="424" src="docs/assets/afterglow.gif" alt="Five reflective spheres at sunset as the camera moves across a checkerboard"></a>
</p>

**[Afterglow](examples/raytracer/README.md)** uses fixed-point arithmetic for
everything from camera motion to recursive reflections. Watch the little
gold sphere in the chrome one. A MyLang executable computes every pixel.
[View the shading code](examples/raytracer/scene.my) · [Still image](examples/raytracer/preview.png)

## Run a first program

The [Fibonacci example](examples/fibonacci.my) uses recursion and signed
64-bit integers. The result is the process exit code.

```c
i64 fibonacci(i64 n) {
    if (n < 2) {
        return n;
    }
    return fibonacci(n - 1) + fibonacci(n - 2);
}

i64 main() {
    return fibonacci(10);
}
```

With Python 3.12+ and Windows LLVM on PATH, run these commands in PowerShell
from the repository root.

```powershell
python -m compiler check examples/fibonacci.my
python -m compiler build examples/fibonacci.my -O1 -o build/fib.exe
if ($LASTEXITCODE -ne 0) { throw "Compilation failed" }
.\build\fib.exe
$LASTEXITCODE  # 55
```

Only have Python? [Inspect the IR and assembly](docs/getting-started.md)
without installing LLVM. To install the `mylangc` command, run
`python -m pip install .` inside a virtual environment.

## Follow the compiler

![The checked syntax tree goes directly to code generation at O0 or through an optimized graph at O1. Clang and LLD produce a Windows executable.](docs/assets/pipeline.svg)

The default `-O0` path generates code directly from the checked syntax tree.
At `-O1`, the compiler builds a typed control-flow graph, propagates constants
and removes unreachable paths and unused computations when safe.

For [`return 6 * 7;`](examples/return_42.my), the compiler can do the entire
calculation before the program runs.

| Stage | Output |
| --- | --- |
| Unoptimized IR | `return multiply(6:i64, 7:i64):i64` |
| Optimized IR | `return 42:i64` |
| Optimized instructions | `mov rax, 42` followed by `ret` |

What happens when *both* branches compute 42 but evaluating the condition
changes a global? The [optimizer walkthrough](docs/optimization.md) explains
which operations survive and how to reproduce the measurements.

## Explore the language

| Example | What to look for |
| --- | --- |
| [Dispatch table](examples/callbacks.my) | Function signatures, static references and indirect calls |
| [Sum and maximum](examples/reduce/main.my) | An enum switch selects a callback for a borrowed slice across two source files |
| [Streaming word counter](examples/wc/README.md) | State carried across 4 KiB input chunks |
| [Measurement report](examples/stdlib/README.md) | Parse integers and write a CSV using the [standard library](stdlib/README.md) |
| [Julia sets](examples/julia/README.md) | Generate 180 frames with fixed-point arithmetic and verify the full output |

<details>
<summary>Watch the Julia set sweep</summary>

![Julia set sweep with a palette applied in Python](examples/julia/preview.gif)

</details>

## Scope

Version 1.0 targets hosted Windows x64. Programs manage their own memory.
Slices check bounds, but the programmer must keep their backing storage alive.
There is no floating-point type, garbage collector or freestanding target.
A hobby operating system remains a [long-term goal](docs/roadmap.md).

[Run the tests](docs/verification.md) · [Compatibility and migration](CHANGELOG.md) · [MIT license](LICENSE)
