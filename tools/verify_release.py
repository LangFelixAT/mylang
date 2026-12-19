"""Exercise the hosted compiler from an isolated snapshot and installed wheel."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import tomllib
import venv
from zipfile import ZipFile
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]


class GateError(Exception):
    """A failed release gate."""


def run(*args, cwd, expected=0, stdin=None, stdout=subprocess.PIPE, timeout=120):
    command = [str(arg) for arg in args]
    print("+", subprocess.list2cmdline(command), flush=True)
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
        env.pop(key, None)
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONUTF8="1", PIP_NO_INDEX="1")
    process = subprocess.run(
        command,
        cwd=cwd,
        input=stdin,
        stdout=stdout,
        stderr=subprocess.PIPE,
        timeout=timeout,
        env=env,
    )
    if process.returncode != expected:
        output = (process.stdout or b"") + process.stderr
        raise GateError(
            f"{command[0]} returned {process.returncode}, expected {expected}\n"
            + output.decode(errors="replace").strip()
        )
    return process


def snapshot(target):
    """Include current edits, excluding ignored artifacts and deleted files."""
    names = run(
        "git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", cwd=ROOT
    ).stdout
    for name in names.decode("utf-8").split("\0"):
        if not name:
            continue
        path = ROOT / name
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            raise GateError(f"Unexpected link in source snapshot: {name}")
        if path.is_file():
            destination = target / name
            destination.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path, destination)


def build_wheel(source, work, version):
    wheelhouse = work / "wheelhouse"
    pip = (sys.executable, "-m", "pip", "--isolated", "--disable-pip-version-check")
    run(
        *pip,
        "wheel",
        "--no-deps",
        "--no-index",
        "--no-build-isolation",
        "--no-cache-dir",
        "--wheel-dir",
        wheelhouse,
        ".",
        cwd=source,
    )
    wheels = list(wheelhouse.glob("*.whl"))
    if len(wheels) != 1 or not wheels[0].name.startswith(f"mylang_compiler-{version}-"):
        raise GateError(
            f"Expected one mylang-compiler wheel at {version}, got {wheels}"
        )
    wheel = wheels[0]
    with ZipFile(wheel) as package:
        info = next(n for n in package.namelist() if n.endswith(".dist-info/METADATA"))
        if b"License-Expression: MIT" not in package.read(info):
            raise GateError("Wheel must advertise the MIT license")
        license_path = info.removesuffix("METADATA") + "licenses/LICENSE"
        if (
            package.read(license_path).splitlines()
            != (source / "LICENSE").read_bytes().splitlines()
        ):
            raise GateError("Wheel license differs from the repository")
    environment = work / "isolated"
    venv.create(environment, with_pip=False)
    scripts = environment / "Scripts"
    python = scripts / "python.exe"
    run(*pip, "--python", python, "install", "--no-index", "--no-deps", wheel, cwd=work)
    compiler = scripts / "mylangc.exe"
    expected = f"mylangc {version}"
    for command in [(compiler,), (python, "-I", "-m", "compiler")]:
        result = run(*command, "--version", cwd=work)
        if result.stdout.decode().strip() != expected:
            raise GateError(f"Expected {expected}, got {result.stdout!r}")
    return wheel, compiler


def native_smoke(source, work, compiler, version):
    examples = source / "examples"
    answer = examples / "return_42.my"
    run(compiler, "check", answer, cwd=work)
    broken = work / "bad.my"
    broken.write_text("i64 main() { return missing; }", encoding="utf-8")
    error = run(compiler, "check", broken, cwd=work, expected=1).stderr
    if (
        b"unknown variable" not in error
        or b"^" not in error
        or b"return missing;" not in error
    ):
        raise GateError(f"Missing contextual diagnostic: {error!r}")
    assembly_help = run(compiler, "--help", cwd=work).stdout
    build_help = run(compiler, "build", "--help", cwd=work).stdout
    optimized = b"-O1" in build_help
    if version == "1.0.0" and (not optimized or b"--emit-ir" not in assembly_help):
        raise GateError("MyLang 1.0 requires -O1 and --emit-ir")
    if b"--emit-ir" in assembly_help:
        ir = work / "answer.ir"
        run(compiler, "--emit-ir", answer, "-o", ir, cwd=work)
        if not ir.read_bytes().strip():
            raise GateError("IR output was empty")
    for mode in ["-O0", "-O1"] if optimized else [""]:
        flags = [mode] if mode else []
        assembly = work / f"answer{mode}.s"
        run(compiler, *flags, answer, "-o", assembly, cwd=work)
        if b"main:" not in assembly.read_bytes():
            raise GateError(f"Missing main label in {assembly}")
        fib = work / f"fib{mode}.exe"
        run(compiler, "build", *flags, examples / "fibonacci.my", "-o", fib, cwd=work)
        run(fib, cwd=work, expected=55, timeout=10)
        exe = work / f"answer{mode}.exe"
        run(
            compiler,
            "build",
            *flags,
            examples / "separate_main.my",
            examples / "separate_library.my",
            "-o",
            exe,
            cwd=work,
        )
        run(exe, cwd=work, expected=42, timeout=10)
        reducer = work / f"reduce{mode}.exe"
        run(
            compiler,
            "build",
            *flags,
            examples / "reduce" / "main.my",
            examples / "reduce" / "fold.my",
            "-o",
            reducer,
            cwd=work,
        )
        run(reducer, cwd=work, expected=42, timeout=10)
        wc = examples / "wc"
        counter = work / f"wc{mode}.exe"
        run(
            compiler,
            "build",
            *flags,
            wc / "main.my",
            wc / "core.my",
            "--def",
            wc / "kernel32.def",
            "-o",
            counter,
            cwd=work,
        )
        data = b"x" * 4095 + b"yz\r\n\xff\x00\tend"
        result = run(counter, cwd=work, stdin=data, timeout=10)
        if result.stdout != f"1 3 {len(data)}\n".encode():
            raise GateError(f"Unexpected word counts: {result.stdout!r}")
        sample = examples / "stdlib"
        lib = source / "stdlib"
        job = work / f"summary{mode}"
        job.mkdir()
        shutil.copyfile(sample / "readings.txt", job / "readings.txt")
        summary = job / "summary.exe"
        run(
            compiler,
            "build",
            *flags,
            sample / "main.my",
            sample / "summary.my",
            lib / "core/memory.my",
            lib / "core/bytes.my",
            lib / "core/integer.my",
            lib / "windows/io.my",
            "--def",
            lib / "windows/kernel32.def",
            "-o",
            summary,
            cwd=job,
        )
        csv = b"count,min,max\n8,-9,13\n"
        if (
            run(summary, cwd=job, timeout=10).stdout != csv
            or (job / "summary.csv").read_bytes() != csv
        ):
            raise GateError("Unexpected standard library summary")
    julia = examples / "julia"
    exe = work / "julia.exe"
    run(
        compiler,
        "build",
        *(["-O1"] if optimized else []),
        julia / "julia.my",
        "--def",
        julia / "kernel32.def",
        "-o",
        exe,
        cwd=work,
    )
    raw = work / "build" / "julia" / "raw.bin"
    raw.parent.mkdir(parents=True)
    with raw.open("wb") as stream:
        run(exe, cwd=work, stdout=stream, timeout=240)
    check = run(
        sys.executable,
        "-I",
        "-c",
        "import runpy,sys; runpy.run_path(sys.argv[1])['check']()",
        julia / "render.py",
        cwd=work,
    )
    print(check.stdout.decode().strip())


def verify(work, expected_version, output):
    if (
        sys.platform != "win32"
        or platform.machine().lower() not in ("amd64", "x86_64")
        or sys.maxsize < 2**32
    ):
        raise GateError("Native verification requires Windows x64 with 64-bit Python")
    for tool in ("git", "clang", "lld-link", "llvm-dlltool"):
        if not shutil.which(tool):
            raise GateError(f"{tool} missing from PATH. See docs/verification.md")
    print(sys.version)
    print(run("clang", "--version", cwd=work).stdout.decode().strip())
    source = work / "source"
    snapshot(source)
    version = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["version"]
    if expected_version and expected_version != version:
        raise GateError(f"Expected {expected_version}, found {version}")
    wheel_source = shutil.copytree(source, work / "wheel-source")
    wheel, compiler = build_wheel(wheel_source, work, version)
    native_smoke(source, work, compiler, version)
    report = work / "tests.xml"
    suite = run(
        sys.executable, "-m", "pytest", "--junitxml", report, cwd=source, timeout=900
    )
    print(suite.stdout.decode(errors="replace").strip())
    tests = ElementTree.parse(report).findall(".//testcase")
    if not tests or any(test.find("skipped") is not None for test in tests):
        raise GateError("The complete hosted suite must run without skips")
    print(
        f"PASS: {len(tests)} tests, {wheel.name}, SHA256 {hashlib.sha256(wheel.read_bytes()).hexdigest()}"
    )
    if output:
        output.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(wheel, output / wheel.name)
        print(f"Saved {output / wheel.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect-version")
    parser.add_argument(
        "--output", type=Path, help="Copy the verified wheel into this directory"
    )
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="MyLang gates ") as tmp:
            verify(Path(tmp), args.expect_version, args.output)
    except (OSError, GateError, subprocess.TimeoutExpired) as exc:
        print(f"Verification failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
