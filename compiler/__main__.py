"""Command-line entry point for the MyLang compiler."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from compiler import __version__
from compiler.driver import DriverError, build, check_units, emit_assembly


def create_argument_parser(command: str | None = None) -> argparse.ArgumentParser:
    """Keep the original single-file assembly interface as the default."""
    parser = argparse.ArgumentParser(
        prog=f"mylangc {command}" if command else "mylangc",
        description="Compile MyLang source code.",
        epilog=(
            "Use 'mylangc check --help' to validate sources or "
            "'mylangc build --help' to create a Windows x64 executable."
            if not command
            else None
        ),
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "sources",
        type=Path,
        nargs="+" if command else 1,
        metavar="source",
        help="UTF-8 MyLang source file.",
    )
    if command is None:
        parser.add_argument(
            "--emit-ir", action="store_true", help="Write typed IR instead of assembly."
        )
    if command != "check":
        parser.add_argument(
            "-O",
            dest="optimize",
            type=int,
            choices=(0, 1),
            default=0,
            help="Use -O0 for reference code or -O1 for basic optimization.",
        )
        parser.add_argument(
            "-o",
            "--output",
            type=Path,
            required=True,
            help="Windows x64 .exe file." if command else "Assembly file to write.",
        )
    if command != "build":
        parser.add_argument(
            "--library", action="store_true", help="Allow a missing main function."
        )
    else:
        parser.add_argument(
            "--def",
            dest="definitions",
            type=Path,
            action="append",
            default=[],
            help="Create an import library from this .def file. Repeatable.",
        )
        parser.add_argument(
            "--link",
            dest="links",
            type=Path,
            action="append",
            default=[],
            help="Link an additional .s, .obj, .o or .lib file. Repeatable.",
        )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    command = args.pop(0) if args and args[0] in ("check", "build") else None
    options = create_argument_parser(command).parse_intermixed_args(args)
    try:
        units = check_units(
            options.sources,
            library=getattr(options, "library", False),
            context=command is not None,
        )
        if command == "build":
            build(
                units,
                options.output,
                options.definitions,
                options.links,
                optimize=options.optimize,
            )
        elif command == "check":
            noun = "file" if len(units) == 1 else "files"
            print(f"Checked {len(units)} source {noun}.")
        else:
            emit_assembly(
                units[0], options.output, optimize=options.optimize, ir=options.emit_ir
            )
    except (DriverError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
