"""Command-line entry point for the MyLang compiler."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from compiler import __version__
from compiler.codegen import generate
from compiler.lexer import LexerError, tokenize
from compiler.parser import ParserError, parse
from compiler.semantic import SemanticError, analyze


def create_argument_parser() -> argparse.ArgumentParser:
    """Create the command-line parser without performing compilation."""
    parser = argparse.ArgumentParser(
        prog="mylangc",
        description="Compile MyLang source code.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "source",
        type=Path,
        help="MyLang source file to compile.",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="Assembly file to write.",
    )
    parser.add_argument(
        "--library",
        action="store_true",
        help="Compile a source unit without requiring a main function.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the compiler command-line interface."""
    parser = create_argument_parser()
    arguments = parser.parse_args(argv)

    try:
        source = arguments.source.read_text(encoding="utf-8")
    except FileNotFoundError:
        print(f"{arguments.source}: file not found", file=sys.stderr)
        return 1

    try:
        program = parse(tokenize(source))
        analysis = analyze(program, require_main=not arguments.library)
    except (LexerError, ParserError, SemanticError) as error:
        print(f"{arguments.source}:{error}", file=sys.stderr)
        return 1

    assembly = generate(program, analysis)
    arguments.output.write_text(assembly, encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
