"""Command-line entry point for the MyLang compiler."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from compiler import __version__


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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the compiler command-line interface."""
    parser = create_argument_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
