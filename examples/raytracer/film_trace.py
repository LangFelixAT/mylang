"""Read the renderer's clamp function and inspect real compiler products."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
BUILD = ROOT / "build" / "raytracer"
sys.path.insert(0, str(ROOT))

from compiler import ast  # noqa: E402
from compiler.codegen import generate  # noqa: E402
from compiler.ir import lower  # noqa: E402
from compiler.lexer import tokenize  # noqa: E402
from compiler.parser import parse  # noqa: E402
from compiler.semantic import analyze  # noqa: E402
from compiler.types import format_type  # noqa: E402


def extract(source):
    """Match braces in the token stream so comments cannot end the snippet."""
    tokens = tokenize(source)
    start = next(
        i - 1
        for i, t in enumerate(tokens)
        if t.lexeme == "clamp" and i and tokens[i - 1].lexeme == "i64"
    )
    depth = 0
    lines = source.splitlines()
    for t in tokens[start:]:
        if t.lexeme == "{":
            depth += 1
        if t.lexeme == "}":
            depth -= 1
            if depth == 0:
                return "\n".join(lines[tokens[start].line - 1 : t.line])
    raise ValueError("Missing closing brace in scene.my clamp function")


class Trace:
    """Supply visual labels from the lexer, typed AST, graph and instruction stream."""

    def __init__(self, source):
        self.source = extract(source)
        tokens = tokenize(self.source)
        self.lines = [
            [t for t in tokens if t.line == i and t.lexeme]
            for i in range(1, len(self.source.splitlines()) + 1)
        ]
        p = parse(tokens)
        a = analyze(p, require_main=False)
        fn = p.functions[0]
        decl = fn.body.statements[0]
        expr = decl.initializer
        if (
            not isinstance(expr, ast.BinaryExpression)
            or expr.operator is not ast.BinaryOperator.SHIFT_LEFT
        ):
            raise ValueError(
                "The opening clamp expression changed. Review the parser shot."
            )
        self.shift = [expr.left.value, expr.right.value]
        self.types = [format_type(a.type_of(x)) for x in (expr.left, expr, expr.right)]
        self.operator = expr.operator.name.lower()
        self.shift_tokens = self.lines[1][3:6]
        self.expression = " ".join(t.lexeme for t in self.shift_tokens)
        self.opt = lower(fn, a, optimize=1)
        self.nodes = {}
        self.operations = {}
        for index, block in self.opt.blocks.items():
            op = block.body[-1]
            root = op.roots[0]

            def operand(v):
                if id(v.source) in op.folded:
                    return str(op.folded[id(v.source)].value)
                return v.slot.name

            if op.opcode == "branch":
                left, right = map(operand, root.operands)
                sign = {ast.BinaryOperator.LESS: "<", ast.BinaryOperator.GREATER: ">"}[
                    root.source.operator
                ]
                label = f"{left} {sign} {right}"
            elif op.opcode == "return":
                label = "return " + operand(root)
            else:
                raise ValueError("Unexpected clamp control flow")
            self.nodes[index] = (label, block.successors)
            self.operations[index] = op
        self.ids = list(self.nodes)
        if (
            len(self.ids) != 5
            or self.nodes[0][1] != tuple(self.ids[1:3])
            or self.nodes[self.ids[2]][1] != tuple(self.ids[3:])
        ):
            raise ValueError("The optimized graph changed. Review its layout.")
        self.bound = int(self.nodes[self.ids[3]][0].split()[1])
        if self.shift != [1, 16] or self.bound != 65536 or len(self.lines) != 6:
            raise ValueError(
                "Expected the six-line, 16-bit fractional clamp from scene.my"
            )
        self.asm = generate(p, a, optimize=1).splitlines()
        reference = generate(p, a, optimize=0).splitlines()
        self.instructions = [
            sum(line.startswith("    ") for line in asm)
            for asm in (reference, self.asm)
        ]
        pos = self.asm.index(f"    mov rax, {self.bound}")
        self.excerpt = [line.strip() for line in self.asm[pos - 2 : pos + 7]]
        if not self.excerpt[-1].startswith("jz "):
            raise ValueError(
                "The branch instruction changed. Review the assembly shot."
            )

    def follow(self, x):
        """Evaluate the two comparisons from the optimized IR for the highlighted route."""
        current = 0
        path = []
        while True:
            path.append(self.ids.index(current))
            op = self.operations[current]
            root = op.roots[0]
            if op.opcode == "return":
                folded = op.folded.get(id(root.source))
                return path, x if folded is None else folded.value
            rhs = op.folded[id(root.operands[1].source)].value
            yes, no = self.nodes[current][1]
            condition = (
                x < rhs if root.source.operator is ast.BinaryOperator.LESS else x > rhs
            )
            current = yes if condition else no
