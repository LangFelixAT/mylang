# MyLang documentation

[Build your first program](getting-started.md) or go straight to the
[language specification](language-specification.md).

## Use MyLang

| Guide | What it covers |
| --- | --- |
| [Getting started](getting-started.md) | Check, compile and run a recursive function |
| [Build guide](build.md) | Command-line options, multiple source units and Windows imports |
| [Standard library](../stdlib/README.md) | Buffer ownership, byte strings, algorithms, formatting and file I/O |
| [Language specification](language-specification.md) | Grammar, types, expressions, statements and storage |
| [Calling convention](calling-convention.md) | Value layout, register assignments and foreign calls |
| [Changes and compatibility](../CHANGELOG.md) | Migration from 0.2 and the 1.x contract |

## Explore the implementation

- [Compiler architecture](architecture.md) follows a small function through the compiler.
- [Control flow and optimization](optimization.md) explains the optimizer and reproduces the benchmark results.
- [Verification](verification.md) describes the isolated installation and native tests.
- [Design decisions](design.md), [development history](history.md) and the [roadmap](roadmap.md) explain what led to 1.0 and what comes next.

## Build an application

Start with the [word counter](../examples/wc/README.md) to read from a pipe,
then try the [measurement report](../examples/stdlib/README.md) to write a file.
For graphics, [Julia sets](../examples/julia/README.md) use a single source
unit. [Afterglow](../examples/raytracer/README.md) separates image output,
fixed-point math and scene shading across three units.
