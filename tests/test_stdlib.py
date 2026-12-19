"""Native acceptance for the MyLang core, Win64 I/O and streaming report."""

from bisect import bisect_left
from pathlib import Path
import random
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "stdlib" / "core"
WIN = ROOT / "stdlib" / "windows"
EXAMPLE = ROOT / "examples" / "stdlib"
IO = [WIN / "io.my", "--def", WIN / "kernel32.def"]


def build(folder, *units):
    executable = folder / "test.exe"
    subprocess.run(
        [sys.executable, "-m", "compiler", "build", *units, "-o", executable],
        cwd=ROOT,
        timeout=60,
        check=True,
    )
    return executable


def native(folder, source, *units, data=b""):
    path = folder / "test.my"
    path.write_text(source, encoding="utf-8")
    program = build(folder, path, *units)
    result = subprocess.run(
        [program],
        cwd=folder,
        input=data,
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 0, (result.returncode, result.stderr)
    return result.stdout


def test_core_memory_and_bytes(tmp_path):
    source = r"""
    extern "mylang" bool mem_copy(*u8 d, u64 cap, *const u8 s, u64 n);
    extern "mylang" bool mem_fill(*u8 d, u64 cap, u8 value, u64 n);
    extern "mylang" i64 mem_compare(*const u8 a, *const u8 b, u64 n);
    extern "mylang" u64 bytes_find(*const u8 data, u64 size, u8 byte);
    extern "mylang" u64 cstr_length(*const u8 data, u64 size);
    extern "mylang" bool bytes_equal(*const u8 a, u64 n, *const u8 b, u64 m);
    extern "mylang" bool bytes_starts_with(*const u8 a, u64 n, *const u8 b, u64 m);
    extern "mylang" bool bytes_ends_with(*const u8 a, u64 n, *const u8 b, u64 m);
    extern "mylang" u64 bytes_search(*const u8 a, u64 n, *const u8 b, u64 m);
    extern "mylang" bool ascii_space(u8 byte);
    extern "mylang" u8 ascii_lower(u8 byte);
    i64 main() {
        [_]u8 data = "abcdef";
        *u8 p = &data[0];
        if (!mem_copy(p + 1, 5, p, 5) || mem_compare(p, &"aabcde"[0], 6) != 0) { return 1; }
        if (!mem_copy(p, 6, p + 1, 5) || mem_compare(p, &"abcdee"[0], 6) != 0) { return 2; }
        if (mem_copy(p, 3, p + 1, 4) || mem_fill(p, 3, 0, 4)) { return 3; }
        if (!mem_copy(p, 6, p, 6) || !bytes_equal(p, 6, &"abcdee"[0], 6)) { return 4; }
        *u8 nil = from_address<*u8>(0);
        if (!mem_copy(nil, 0, nil, 0) || !mem_fill(nil, 0, 0, 0)) { return 5; }
        if (!mem_fill(p + 1, 5, 0, 2) || !bytes_equal(p, 6, &"a\0\0dee"[0], 6)) { return 6; }
        if (mem_compare(&b"\xff"[0], p, 1) != 1 || mem_compare(p, &"b"[0], 1) != -1) { return 7; }
        if (bytes_find(p, 6, b'e') != 4 || bytes_find(p, 6, b'f') != 6) { return 8; }
        if (cstr_length(p, 6) != 1 || cstr_length(p + 3, 3) != 3) { return 9; }
        if (bytes_equal(p, 1, p, 2) || !bytes_equal(nil, 0, nil, 0)) { return 10; }
        if (!bytes_starts_with(p, 6, &"a\0"[0], 2) || !bytes_ends_with(p, 6, &"dee"[0], 3)) { return 11; }
        if (bytes_starts_with(p, 0, p, 1) || bytes_ends_with(p, 1, p, 2)) { return 12; }
        if (bytes_search(p, 6, &"ee"[0], 2) != 4 || bytes_search(p, 6, nil, 0) != 0) { return 13; }
        if (bytes_search(p, 6, &"aab"[0], 3) != 6 || bytes_search(p, 1, p, 2) != 1) { return 14; }
        if (!ascii_space(11) || ascii_space(160) || ascii_lower(b'Z') != b'z' || ascii_lower(255) != 255) { return 15; }
        return 0;
    }
    """
    native(tmp_path, source, CORE / "memory.my", CORE / "bytes.my")


@pytest.mark.parametrize("kind", ["i64", "u64"])
def test_integer_boundaries_roundtrip_and_failure_atomicity(tmp_path, kind):
    low, high = (-(2**63), 2**63 - 1) if kind == "i64" else (0, 2**64 - 1)
    rng = random.Random(421)
    values = [low, high, 0, 1, 9, 10, 100, 999, 1000] + [
        rng.randint(low, high) for _ in range(25)
    ]
    invalid = ["-", "+1", " 1", "1a", "1 ", str(low - 1), str(high + 1)]
    source = f"""
    extern "mylang" bool parse_{kind}(*const u8 p, u64 n, *{kind} result);
    extern "mylang" u64 format_{kind}(*u8 p, u64 cap, {kind} value);
    extern "mylang" i64 mem_compare(*const u8 a, *const u8 b, u64 n);
    bool roundtrip({kind} value, *const u8 expected, u64 n) {{
        [21]u8 output = [88; 21];
        if (format_{kind}(&output[0], n - 1, value) != 0) {{ return false; }}
        for (u64 j = 0; j < len(output); j = j + 1) {{
            if (output[j] != 88) {{ return false; }}
        }}
        if (format_{kind}(&output[0], n, value) != n || output[n] != 88) {{ return false; }}
        if (mem_compare(&output[0], expected, n) != 0) {{ return false; }}
        {kind} decoded = 0;
        return parse_{kind}(&output[0], n, &decoded) && decoded == value;
    }}
    i64 main() {{
        {kind} result = 42;
        if (parse_{kind}(&"x"[0], 0, &result)) {{ return 1; }}
    """
    for index, value in enumerate(values, 2):
        source += f'if (!roundtrip({value}, &"{value}"[0], {len(str(value))})) {{ return {index}; }}\n'
    for token in invalid:
        source += f'if (parse_{kind}(&"{token}"[0], {len(token)}, &result)) {{ return 50; }}\n'
    source += "if (result != 42) { return 51; } return 0; }"
    native(tmp_path, source, CORE / "integer.my", CORE / "memory.my")


def test_sort_and_lower_bound(tmp_path):
    rng = random.Random(44)
    data = [-(2**63), 2**63 - 1] + [rng.randint(-10, 10) for _ in range(100)]
    ordered = sorted(data)
    source = f"""
    extern "mylang" *i64 sort_i64(*i64 data, u64 count);
    extern "mylang" u64 lower_bound_i64(*const i64 data, u64 count, i64 key);
    [_]i64 values = {data};
    const [_]i64 expected = {ordered};
    i64 main() {{
        *i64 nil = from_address<*i64>(0);
        if (sort_i64(nil, 0) != nil || lower_bound_i64(nil, 0, 5) != 0) {{ return 1; }}
        if (sort_i64(&values[0], len(values)) != &values[0]) {{ return 2; }}
        for (u64 i = 0; i < len(values); i = i + 1) {{
            if (values[i] != expected[i]) {{ return 3; }}
        }}
        if (lower_bound_i64(&values[0], 1, 0) != 1) {{ return 4; }}
    """
    for key in [-(2**63), -11, -7, 0, 2, 10, 11, 2**63 - 1]:
        index = bisect_left(ordered, key)
        source += f"if (lower_bound_i64(&values[0], len(values), {key}) != {index}) {{ return 5; }}\n"
    native(tmp_path, source + "return 0; }", CORE / "algorithm.my")


def test_console_binary_roundtrip(tmp_path):
    source = """
    extern "mylang" u64 io_stdin();
    extern "mylang" u64 io_stdout();
    extern "mylang" i64 io_read(u64 h, *u8 dst, u64 capacity);
    extern "mylang" bool io_write_all(u64 h, *const u8 data, u64 size);
    [140000]u8 bytes = [0; 140000];
    i64 main() {
        *u8 p = &bytes[0];
        if (io_read(0, p, 0) != 0 || !io_write_all(0, p, 0)) { return 1; }
        if (io_read(0, p, 1) != -1 || io_write_all(0, p, 1)) { return 2; }
        u64 total = 0;
        while (total < len(bytes)) {
            i64 n = io_read(io_stdin(), p + total, len(bytes) - total);
            if (n < 0 || n > 65536) { return 3; }
            if (n == 0) { break; }
            total = total + bitcast<u64>(n);
        }
        if (!io_write_all(io_stdout(), p, total)) { return 4; }
        return 0;
    }
    """
    data = bytes(range(256)) * 530
    assert native(tmp_path, source, *IO, data=data) == data


def test_file_paths_and_exclusive_creation(tmp_path):
    source = r"""
    extern "mylang" u64 file_create_new(*const u8 name, u64 n);
    extern "mylang" u64 file_open_read(*const u8 name, u64 n);
    extern "mylang" bool file_close(u64 h);
    extern "mylang" i64 io_read(u64 h, *u8 dst, u64 capacity);
    extern "mylang" bool io_write_all(u64 h, *const u8 data, u64 size);
    const [_]u8 name = "Messgerät-Δ.bin";
    i64 main() {
        if (file_open_read(&name[0], len(name)) != 0) { return 1; }
        if (file_create_new(&"x"[0], 0) != 0) { return 2; }
        if (file_create_new(&"x\0y"[0], 3) != 0) { return 3; }
        if (file_create_new(&b"bad\xff"[0], 4) != 0) { return 4; }
        [512]u8 too_long = [b'z'; 512];
        if (file_create_new(&too_long[0], len(too_long)) != 0) { return 5; }
        u64 out = file_create_new(&name[0], len(name));
        if (out == 0 || !io_write_all(out, &b"a\0\xff"[0], 3) || !file_close(out)) { return 6; }
        if (file_create_new(&name[0], len(name)) != 0) { return 7; }
        u64 input = file_open_read(&name[0], len(name));
        [4]u8 buf = [0; 4];
        if (input == 0 || io_read(input, &buf[0], 4) != 3 || buf[2] != 255) { return 8; }
        if (io_read(input, &buf[0], 4) != 0 || !file_close(input)) { return 9; }
        return 0;
    }
    """
    native(tmp_path, source, *IO)
    assert (tmp_path / "Messgerät-Δ.bin").read_bytes() == b"a\0\xff"
    assert not (tmp_path / "x").exists()


@pytest.fixture(scope="module")
def summary(tmp_path_factory):
    return build(
        tmp_path_factory.mktemp("summary"),
        EXAMPLE / "main.my",
        EXAMPLE / "summary.my",
        CORE / "memory.my",
        CORE / "bytes.my",
        CORE / "integer.my",
        *IO,
    )


def run_summary(exe, folder):
    return subprocess.run([exe], cwd=folder, capture_output=True, timeout=10)


@pytest.mark.parametrize(
    "data",
    [
        (EXAMPLE / "readings.txt").read_bytes(),
        b"0",
        b"  -00012\t016\r\n-0\v9\f",
        b" " * 4095 + b"-9223372036854775808 9223372036854775807",
        b"1 -2 17 42\n" * 10000,
    ],
    ids=["example", "single", "whitespace", "boundary", "long"],
)
def test_summary(summary, tmp_path, data):
    (tmp_path / "readings.txt").write_bytes(data)
    run = run_summary(summary, tmp_path)
    assert run.returncode == 0, run.stderr
    numbers = list(map(int, data.split()))
    expected = f"count,min,max\n{len(numbers)},{min(numbers)},{max(numbers)}\n".encode()
    assert run.stdout == expected
    assert (tmp_path / "summary.csv").read_bytes() == expected
    assert run.stderr == b""


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b" \n",
        b"-",
        b"+4",
        b"1 0\x00",
        b"1 -9223372036854775809",
        b"1 9223372036854775808",
        b"0" * 21,
        b"1 2 bad 3 4",
    ],
)
def test_bad_input_creates_no_report(summary, tmp_path, data):
    (tmp_path / "readings.txt").write_bytes(data)
    run = run_summary(summary, tmp_path)
    assert run.returncode == 3
    assert run.stderr == b"Expected signed decimal readings\n"
    assert not run.stdout
    assert not (tmp_path / "summary.csv").exists()


def test_missing_input_and_existing_output(summary, tmp_path):
    run = run_summary(summary, tmp_path)
    assert run.returncode == 1
    assert b"readings.txt" in run.stderr
    (tmp_path / "readings.txt").write_bytes(b"42")
    report = tmp_path / "summary.csv"
    report.write_bytes(b"previous")
    run = run_summary(summary, tmp_path)
    assert run.returncode == 4
    assert b"summary.csv" in run.stderr
    assert report.read_bytes() == b"previous"
