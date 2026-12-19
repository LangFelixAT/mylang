"""Exercise the hosted build driver using isolated output directories."""

import subprocess
from pathlib import Path

import pytest

from compiler.__main__ import main


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def invoke(*args):
    return main([str(a) for a in args])


def test_check_without_llvm(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PATH", "")
    library = EXAMPLES / "separate_library.my"
    assert invoke("check", "--library", library) == 0
    assert invoke("check", library, EXAMPLES / "separate_main.my") == 0
    assert invoke("check", library) == 1
    assert "must define" in capsys.readouterr().err
    assert invoke("build", EXAMPLES / "return_42.my", "-o", tmp_path / "a.exe") == 1
    assert "clang not found" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "files",
    [
        ["return_42.my"],
        ["separate_main.my", "separate_library.my"],
        ["separate_library.my", "separate_main.my"],
        ["external_win64.my", "--link", "external_win64.s"],
    ],
)
def test_native_executable(tmp_path, files):
    out = tmp_path / "with spaces" / "test.exe"
    args = [EXAMPLES / f if not f.startswith("--") else f for f in files]
    assert invoke("build", *args, "-o", out) == 0
    assert list(out.parent.iterdir()) == [out]
    assert subprocess.run([out], timeout=10).returncode == 42


def test_import_library(tmp_path):
    out = tmp_path / "win.exe"
    source = tmp_path / "win.my"
    source.write_text(
        'extern "win64" u32 GetCurrentProcessId(); i64 main() { if (GetCurrentProcessId() != 0) { return 42; } return 0; }'
    )
    definition = tmp_path / "kernel32.def"
    definition.write_text("LIBRARY KERNEL32.dll\nEXPORTS\n GetCurrentProcessId\n")
    assert invoke("build", source, "--def", definition, "-o", out) == 0
    assert subprocess.run([out], timeout=10).returncode == 42


def test_failed_build_preserves_existing_output(tmp_path, capsys):
    out = tmp_path / "existing.exe"
    out.write_bytes(b"keep")
    assert invoke("build", EXAMPLES / "external_win64.my", "-o", out) == 1
    assert "win64_sum_six" in capsys.readouterr().err
    assert out.read_bytes() == b"keep"
    assert list(tmp_path.iterdir()) == [out]


def test_aliased_input_and_bad_paths(tmp_path, capsys):
    source = tmp_path / "main.my"
    original = "i64 main() { return 42; }"
    source.write_text(original)
    assert invoke(source, "-o", source) == 1
    alias = tmp_path / "main.exe"
    alias.hardlink_to(source)
    assert invoke("build", source, "-o", alias) == 1
    assert "refusing to overwrite" in capsys.readouterr().err
    assert source.read_text() == original
    assert invoke("build", source, "-o", tmp_path / "main.bin") == 1
    assert (
        invoke(
            "build",
            source,
            "--link",
            tmp_path / "missing.obj",
            "-o",
            tmp_path / "out.exe",
        )
        == 1
    )
    assert invoke(source, "-o", tmp_path) == 1
    source.write_bytes(b"\xff")
    assert invoke("check", source) == 1
    assert "UTF-8" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("a", "b", "message"),
    [
        ("i64 main() {return 1;}", "i64 main() {return 2;}", "duplicate definition"),
        ('export "mylang" u64 v = 1;', 'extern "mylang" i64 v;', "incompatible"),
        (
            'extern "win64" i64 f();',
            'export "mylang" i64 f() {return 1;}',
            "incompatible",
        ),
        (
            'extern "mylang" i64 f(i64 x);',
            'export "mylang" i64 f() {return 1;}',
            "incompatible",
        ),
        (
            'struct S { *S next; u32 x; } extern "mylang" *S f();',
            'struct S { *S next; u64 x; } extern "mylang" *S f();',
            "incompatible",
        ),
    ],
)
def test_inconsistent_units(tmp_path, capsys, a, b, message):
    first, second = tmp_path / "a.my", tmp_path / "b.my"
    first.write_text(a)
    second.write_text(b)
    assert invoke("check", "--library", first, second) == 1
    error = capsys.readouterr().err
    assert message in error
    assert str(first) in error and str(second) in error


def test_object_link_and_library_assembly(tmp_path):
    assembly = tmp_path / "lib.s"
    obj = tmp_path / "lib.obj"
    exe = tmp_path / "answer.exe"
    assert invoke(EXAMPLES / "separate_library.my", "--library", "-o", assembly) == 0
    subprocess.run(["clang", "-c", assembly, "-o", obj], check=True)
    assert invoke("build", "--link", obj, EXAMPLES / "separate_main.my", "-o", exe) == 0
    assert subprocess.run([exe], timeout=10).returncode == 42


def test_source_error_in_second_unit_stops_before_link(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("PATH", "")
    broken = tmp_path / "broken.my"
    broken.write_text("i64 broken() { return nope; }")
    out = tmp_path / "old.exe"
    out.write_bytes(b"retain")
    assert invoke("build", EXAMPLES / "return_42.my", "-o", out, broken) == 1
    assert f"{broken}:1:23: unknown variable 'nope'" in capsys.readouterr().err
    assert out.read_bytes() == b"retain"
