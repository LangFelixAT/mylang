"""Present source locations without changing the compiler passes' error API."""

import re
import unicodedata
from pathlib import Path


def _display(text: str) -> tuple[str, int]:
    """Expand tabs and escape terminal controls while tracking display cells."""
    parts = []
    width = 0
    for char in text:
        if char == "\t":
            char = " " * (4 - width % 4)
        elif not char.isprintable():
            char = ascii(char)[1:-1]
        parts.append(char)
        if len(char) > 1:
            width += len(char)
        elif not unicodedata.combining(char):
            width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return "".join(parts), width


def format_diagnostic(source: Path, text: str, message: str) -> str:
    """Append context only for a valid one-based lexer location."""
    header = f"{source}:{message}"
    location = re.match(r"([1-9][0-9]*):([1-9][0-9]*):", message)
    if not location:
        return header
    line, column = map(int, location.groups())
    # Split exactly as the lexer does. A trailing newline starts an empty EOF line.
    lines = text.split("\n")
    if line > len(lines) or column > len(lines[line - 1]) + 1:
        return header
    raw = lines[line - 1]
    excerpt, _ = _display(raw)
    _, offset = _display(raw[: column - 1])
    return f"{header}\n{line} | {excerpt}\n{' ' * len(str(line))} | {' ' * offset}^"
