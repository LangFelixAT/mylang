"""Native frame regressions without Pillow, FFmpeg or a graphics driver."""

import hashlib
from pathlib import Path
import struct
import subprocess

import pytest

from compiler.driver import build, check_units

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "examples" / "raytracer"


@pytest.fixture(scope="module", params=[0, 1])
def renderer(tmp_path_factory, request):
    path = tmp_path_factory.mktemp("afterglow") / "raytracer.exe"
    units = check_units(sorted(SCENE.glob("*.my")), library=False)
    build(
        units, path, [ROOT / "stdlib/windows/kernel32.def"], [], optimize=request.param
    )
    return path


def run(renderer, *values):
    return subprocess.run(
        [renderer],
        input=struct.pack("<" + "I" * len(values), *values),
        capture_output=True,
        timeout=15,
    )


@pytest.mark.parametrize(
    "frame,samples,digest",
    [
        (0, 1, "db6b61f2231717ea7442121fd5e8965536680cdedbaff9bf56ee20f254fe7ce9"),
        (48, 2, "adec50e1cbe5599a5fadf39546647e68ec3f83a99308efe5c686f6a04c7be61d"),
        (96, 3, "23e671978d180496b77893900bfc1884b182b9ea30f07d98c904f6c467ce96c6"),
        (144, 1, "4993ec2691e77d1e90516de745edceee6fcb041eb29140ffaad8cfd412a96794"),
    ],
)
def test_quarter_turns(renderer, frame, samples, digest):
    result = run(renderer, 64, frame, 192, samples)
    assert result.returncode == 0
    assert len(result.stdout) == 64 * 64 * 3
    assert hashlib.sha256(result.stdout).hexdigest() == digest


def test_sampling_grid(renderer):
    # A two-by-two grid must equal averaging the corresponding four
    # subpixels before channel saturation. Compare non-clipped regions.
    small = run(renderer, 32, 1, 4, 2).stdout
    large = run(renderer, 64, 1, 4, 1).stdout
    checked = 0
    for i, value in enumerate(small):
        y, x = divmod(i // 3, 32)
        offset = (2 * y * 64 + 2 * x) * 3 + i % 3
        samples = [large[offset + j] for j in (0, 3, 192, 195)]
        if min(samples) > 0 and max(samples) < 255:
            assert value == sum(samples) // 4
            checked += 1
    assert checked > 2500


@pytest.mark.parametrize(
    "args",
    [
        (),
        (64, 2),
        (0, 0, 192, 1),
        (1921, 0, 192, 1),
        (64, 0, 0, 1),
        (64, 0, 4097, 1),
        (64, 192, 192, 1),
        (64, 0, 192, 0),
        (64, 0, 192, 4),
    ],
)
def test_bad_request_produces_no_pixels(renderer, args):
    result = run(renderer, *args)
    assert result.returncode == (1 if len(args) < 4 else 2)
    assert not result.stdout
