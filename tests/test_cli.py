from __future__ import annotations

import subprocess
import sys


def test_module_entry_point_displays_help() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "compiler", "--help"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert "Compile MyLang source code." in result.stdout


def test_module_entry_point_displays_version() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "compiler", "--version"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert result.stdout.strip() == "mylangc 0.1.0"
