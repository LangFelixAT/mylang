"""Check public names shared between MyLang source units."""

from dataclasses import dataclass
from pathlib import Path

from compiler.ast import (
    ExternalFunctionDeclaration,
    ExternalGlobalDeclaration,
    Function,
    Program,
)
from compiler.semantic import Analysis, SemanticError
from compiler.types import (
    ArrayType,
    ConstType,
    FunctionType,
    PointerType,
    StructLayout,
    StructType,
    Type,
)


@dataclass(frozen=True)
class Signature:
    abi: str
    result: Type
    # None denotes a data object. An empty tuple denotes a zero-argument function.
    parameters: tuple[Type, ...] | None
    layouts: dict[str, StructLayout]


def signature(
    analysis: Analysis, abi: str, result: Type, parameters: tuple[Type, ...] | None
) -> Signature:
    """Compare transitive layouts too, following cyclic pointer graphs only once."""
    layouts = {}

    def visit(t: Type) -> None:
        if isinstance(t, ConstType):
            visit(t.inner)
        elif isinstance(t, FunctionType):
            visit(t.result)
            for argument in t.parameters:
                visit(argument)
        elif isinstance(t, PointerType):
            visit(t.pointee)
        elif isinstance(t, ArrayType):
            visit(t.element_type)
        elif isinstance(t, StructType) and t.name not in layouts:
            layout = analysis.layout_of(t)
            layouts[t.name] = layout
            for field in layout.fields:
                visit(field.type)

    visit(result)
    for param in parameters or ():
        visit(param)
    return Signature(abi, result, parameters, layouts)


class Interfaces:
    def __init__(self) -> None:
        self.declarations: dict[str, tuple[Path, Signature]] = {}
        self.definitions: dict[str, Path] = {}
        self.has_main = False

    def add(self, path: Path, program: Program, analysis: Analysis) -> None:
        for item in (*program.functions, *program.globals):
            imported = isinstance(
                item, (ExternalFunctionDeclaration, ExternalGlobalDeclaration)
            )
            if not imported:
                if item.export_abi is None and not (
                    isinstance(item, Function) and item.name == "main"
                ):
                    continue
                if item.name in self.definitions:
                    raise SemanticError(
                        f"duplicate definition of {item.name!r}, already defined in {self.definitions[item.name]}"
                    )
                self.definitions[item.name] = path
                if isinstance(item, Function) and item.name == "main":
                    self.has_main = True

            if isinstance(item, (Function, ExternalFunctionDeclaration)):
                sig = signature(
                    analysis,
                    analysis.function_abi(item.name),
                    analysis.resolve(item.return_type_syntax),
                    tuple(analysis.resolve(p.type_syntax) for p in item.parameters),
                )
            else:
                sig = signature(
                    analysis, "mylang", analysis.resolve(item.type_syntax), None
                )
            original, expected = self.declarations.setdefault(item.name, (path, sig))
            if sig != expected:
                loc = item.location
                raise SemanticError(
                    f"{loc.line}:{loc.column}: incompatible declarations for {item.name!r} in this unit and {original}"
                )
