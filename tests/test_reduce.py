"""Exercise all hosted 1.0 language additions across compilation units."""

from pathlib import Path
import subprocess

import pytest

from compiler.driver import DriverError, build, check_units


SOURCE = Path(__file__).resolve().parents[1] / "examples" / "reduce"


@pytest.mark.parametrize("level", [0, 1])
def test_native_reduce(tmp_path, level):
    units = check_units([SOURCE / "main.my", SOURCE / "fold.my"], library=False)
    exe = tmp_path / "reduce.exe"
    build(units, exe, [], [], optimize=level)
    assert subprocess.run([exe], timeout=10).returncode == 42


@pytest.mark.parametrize(
    ("before", "after"),
    [("slice<const i64>", "slice<i64>"), ("fnptr(i64, i64)", "fnptr(i64, u64)")],
)
def test_incompatible_fold(tmp_path, before, after):
    other = tmp_path / "other.my"
    other.write_text(
        (SOURCE / "fold.my")
        .read_text()
        .replace(before, after)
        .replace("result, values[i]", "result, 0")
    )
    with pytest.raises(DriverError, match="incompatible declarations"):
        check_units([SOURCE / "main.my", other], library=False)
