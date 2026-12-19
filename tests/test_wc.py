"""Acceptance tests for the two-unit streaming word counter on Windows."""

from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "wc"


@pytest.fixture(scope="module")
def wc(tmp_path_factory: pytest.TempPathFactory) -> Path:
    executable = tmp_path_factory.mktemp("word-counter") / "wc.exe"
    subprocess.run(
        [
            sys.executable, "-m", "compiler", "build",
            EXAMPLE / "main.my", EXAMPLE / "core.my",
            "--def", EXAMPLE / "kernel32.def", "-o", executable,
        ],
        cwd=ROOT, timeout=60, check=True,
    )
    return executable


def expected(data: bytes) -> bytes:
    lines = data.count(b"\n")
    return f"{lines} {len(data.split())} {len(data)}\n".encode("ascii")


@pytest.mark.parametrize("data", [
    b"",
    b" \t\r\n\v\f ",
    b"no trailing newline",
    b"one\r\ntwo\n\nthree\r",
    b"foo\0bar \xff\x80\x1c\x1d\x1e\x1f",
    "Grüße\u00a0Wien 👋\n".encode(),
    bytes(range(256)) * 32,
    b"x" * 4095 + b"\r\ny",
    b" " * 4095 + b"a" * 4098 + b" b",
    b"a" * 4096 + b" " + b"b" * 4095,
    b"q" * 150_000,
    b"a b c d\n" * 25_000,
], ids=[
    "empty", "all-whitespace", "unfinished-line", "crlf", "binary", "utf8",
    "all-bytes", "split-crlf", "word-across-three-buffers",
    "separator-on-boundary", "long-word", "many-lines",
])
def test_pipe_counts(wc: Path, data: bytes) -> None:
    result = subprocess.run(
        [wc], input=data, capture_output=True, timeout=10, check=True,
    )
    assert result.stdout == expected(data)
    assert result.stderr == b""


def test_regular_file_eof(wc: Path, tmp_path: Path) -> None:
    data = b"abc def\n" * 512
    path = tmp_path / "input.bin"
    path.write_bytes(data)
    with path.open("rb") as stream:
        result = subprocess.run(
            [wc], stdin=stream, capture_output=True, timeout=10, check=True,
        )
    assert result.stdout == expected(data) == b"512 1024 4096\n"


def test_read_failure(wc: Path, tmp_path: Path) -> None:
    with (tmp_path / "write-only").open("wb") as stream:
        result = subprocess.run([wc], stdin=stream, capture_output=True, timeout=10)
    assert result.returncode == 1
    assert result.stdout == b""


def test_write_failure(wc: Path) -> None:
    with (EXAMPLE / "core.my").open("rb") as stream:
        result = subprocess.run([wc], input=b"hello", stdout=stream, timeout=10)
    assert result.returncode == 2
