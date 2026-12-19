"""Guard the examples, emitted snippets and case-sensitive paths in the guides."""

import posixpath
import re
from pathlib import Path

from compiler.codegen import generate
from compiler.ir import emit_ir
from compiler.lexer import tokenize
from compiler.parser import parse

ROOT = Path(__file__).resolve().parents[1]


def test_documentation_paths():
    # The release verifier runs in a snapshot with no .git directory.
    paths = {p.name for p in ROOT.iterdir() if p.is_file()}
    for folder in (
        "docs",
        "examples",
        "compiler",
        "tests",
        "stdlib",
        "tools",
        "benchmarks",
        ".github",
    ):
        paths.add(folder)
        paths.update(p.relative_to(ROOT).as_posix() for p in (ROOT / folder).rglob("*"))
    missing = []
    for name in sorted(paths):
        if not name.endswith(".md"):
            continue
        text = (ROOT / name).read_text(encoding="utf-8")
        links = re.findall(r"\]\(([^)#]+)\)", text)
        links.extend(re.findall(r'(?:href|src)="([^"]+)"', text))
        for link in links:
            if ":" in link or link.startswith("#"):
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), link))
            if target not in paths:
                missing.append((name, link))
    assert not missing


def test_readme_program_matches_source():
    source = (ROOT / "examples/fibonacci.my").read_text(encoding="utf-8")
    assert source in (ROOT / "README.md").read_text(encoding="utf-8")


def test_walkthrough_matches_compiler():
    source = (ROOT / "examples/return_42.my").read_text(encoding="utf-8")
    example = parse(tokenize(source))
    guide = (ROOT / "docs/architecture.md").read_text(encoding="utf-8")
    for level in (0, 1):
        assert emit_ir(example, optimize=level).strip() in guide
    assembly = generate(example, optimize=1)
    assert assembly[assembly.index("main:") :].strip() in guide
