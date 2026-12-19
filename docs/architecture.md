# From source to a Windows executable

![Compiler stages including the direct and optimizing paths](assets/pipeline.svg)

Follow [return_42.my](../examples/return_42.my) through the compiler from the
repository root. These commands produce text using Python alone.

```powershell
python -m compiler examples/return_42.my --emit-ir -O0 -o build/before.ir
python -m compiler examples/return_42.my --emit-ir -O1 -o build/after.ir
python -m compiler examples/return_42.my -O1 -o build/after.s
```

## Front end

The [lexer](../compiler/lexer.py) recognizes `6`, `*` and `7` as three
tokens. The [parser](../compiler/parser.py) constructs a multiplication
expression under a return statement. [Semantic analysis](../compiler/semantic.py)
uses the return type of `main` to resolve the literal types to `i64`.
It also checks that every reachable path returns or continues forever.
For multiple files the [interface checker](../compiler/interfaces.py)
compares shared declarations and the layouts reachable from their types.

## Two code generation paths

At `-O0`, [code generation](../compiler/codegen.py) visits the checked tree
directly. The optional IR dump shows an equivalent graph for inspection.
At `-O1`, [lowering](../compiler/ir.py) builds a graph of typed operations in
basic blocks. The [optimizer](../compiler/ir_opt.py) uses the language's
[constant evaluator](../compiler/constants.py) to fold the multiplication
with the same integer semantics as the source.

```text
; MyLang typed CFG -O0
fn @main() -> i64 {
bb0:
  return multiply(6:i64, 7:i64):i64
}
```

```text
; MyLang typed CFG -O1
fn @main() -> i64 {
bb0:
  return 42:i64
}
```

The [branching benchmark](optimization.md) adds an effectful call. It shows
why an optimizer must preserve more than the returned value.

## Back end

Both paths emit Intel-syntax x86-64 assembly. The optimized example needs
only two instructions. The [calling convention](calling-convention.md)
places scalar results in `rax`.

```asm
main:
.Lbb0:
    mov rax, 42
    ret
```

The [build driver](../compiler/driver.py) asks Clang to assemble one object
per source unit. For DLL definitions, llvm-dlltool creates import libraries.
LLD links the objects and libraries into a console executable with `main`
as the entry point. The [build guide](build.md) shows how to supply external
objects and the [verification guide](verification.md) covers native tests.
