"""Compile independent units and stage a hosted x64 PE with LLVM."""

from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from compiler.ast import Program
from compiler.codegen import generate
from compiler.diagnostics import format_diagnostic
from compiler.interfaces import Interfaces
from compiler.lexer import LexerError, tokenize
from compiler.parser import ParserError, parse
from compiler.semantic import Analysis, SemanticError, analyze


class DriverError(Exception):
    """A user-facing source, toolchain or output error."""


@dataclass(frozen=True)
class Unit:
    source: Path
    program: Program
    analysis: Analysis


def check_units(
    sources: list[Path], *, library: bool, context: bool = True
) -> list[Unit]:
    units = []
    interfaces = Interfaces()
    for source in sources:
        try:
            text = source.read_text(encoding="utf-8-sig")
            program = parse(tokenize(text))
            analysis = analyze(program, require_main=not library and len(sources) == 1)
            interfaces.add(source, program, analysis)
        except FileNotFoundError:
            raise DriverError(f"{source}: file not found") from None
        except UnicodeDecodeError:
            raise DriverError(f"{source}: expected UTF-8 source") from None
        except (LexerError, ParserError, SemanticError) as error:
            message = (
                format_diagnostic(source, text, str(error))
                if context
                else f"{source}:{error}"
            )
            raise DriverError(message) from None

        units.append(Unit(source, program, analysis))
    if not library and not interfaces.has_main:
        raise DriverError(f"{sources[0]}:program must define a 'main' function")
    return units


def prepare_output(output: Path, inputs: list[Path]) -> None:
    if output.is_symlink() or (output.exists() and not output.is_file()):
        raise DriverError(f"{output}: expected a regular output file")
    for path in inputs:
        if output.exists() and path.samefile(output):
            raise DriverError(f"{output}: refusing to overwrite input {path}")
    output.parent.mkdir(parents=True, exist_ok=True)


def emit_assembly(
    unit: Unit, output: Path, *, optimize: int = 0, ir: bool = False
) -> None:
    from compiler.ir import emit_ir

    render = emit_ir if ir else generate
    prepare_output(output, [unit.source])
    with TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / "unit.s"
        staged.write_text(
            render(unit.program, unit.analysis, optimize=optimize), encoding="utf-8"
        )
        staged.replace(output)


def run_tool(name: str, *args: str | Path) -> None:
    tool = shutil.which(name)
    if tool is None:
        raise DriverError(
            f"{name} not found. Install LLVM and add its bin directory to PATH."
        )
    result = subprocess.run(
        [tool, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode:
        raise DriverError(
            f"{name} failed ({result.returncode}): {result.stdout.strip()}"
        )
    if result.stdout:
        print(result.stdout.strip(), file=sys.stderr)


def build(
    units: list[Unit],
    output: Path,
    definitions: list[Path],
    links: list[Path],
    *,
    optimize: int = 0,
) -> None:
    """Use one temporary directory per build, including the final link step."""
    if output.suffix.lower() != ".exe":
        raise DriverError(f"{output}: expected an .exe output")
    for paths, extensions in [
        (definitions, (".def",)),
        (links, (".s", ".obj", ".o", ".lib")),
    ]:
        for path in paths:
            if path.suffix.lower() not in extensions:
                raise DriverError(f"{path}: expected one of {', '.join(extensions)}")
            if not path.is_file():
                raise DriverError(f"{path}: file not found")
    prepare_output(output, [u.source for u in units] + definitions + links)
    with TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp)
        objects = []

        def assemble(source: Path) -> None:
            obj = root / f"part{len(objects)}.obj"
            run_tool(
                "clang",
                "--target=x86_64-pc-windows-msvc",
                "-x",
                "assembler",
                "-c",
                source.resolve(),
                "-o",
                obj,
            )
            objects.append(obj)

        for i, unit in enumerate(units):
            assembly = root / f"unit{i}.s"
            assembly.write_text(
                generate(unit.program, unit.analysis, optimize=optimize),
                encoding="utf-8",
            )
            assemble(assembly)
        for link in links:
            if link.suffix.lower() == ".s":
                assemble(link)
            else:
                objects.append(link.resolve())
        for i, definition in enumerate(definitions):
            lib = root / f"import{i}.lib"
            run_tool(
                "llvm-dlltool",
                "-m",
                "i386:x86-64",
                "-d",
                definition.resolve(),
                "-l",
                lib,
            )
            objects.append(lib)
        staged = root / "program.exe"
        run_tool(
            "lld-link",
            "/machine:x64",
            "/entry:main",
            "/subsystem:console",
            "/nodefaultlib",
            f"/out:{staged}",
            *objects,
        )
        staged.replace(output)
