"""Build the MyLang raytracer and save one RGB24 image per native invocation.

Run from the repository root. Omit options for the full orbit, or use
--preview 0 --side 480 --output build/raytracer-preview for a single PNG.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEFINITION = ROOT / "stdlib/windows/kernel32.def"


def options(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--side", type=int, default=960)
    parser.add_argument("--frames", type=int, default=192, help="frames in a full turn")
    parser.add_argument("--samples-axis", type=int, default=1)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--output", type=Path, default=ROOT / "build/raytracer")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--preview", type=int, metavar="FRAME", help="save one frame to preview.png"
    )
    mode.add_argument(
        "--no-encode", action="store_true", help="stop after the RGB frames"
    )
    mode.add_argument(
        "--encode-only", action="store_true", help="require a complete matching cache"
    )
    args = parser.parse_args(argv)
    for name, upper in (("side", 1920), ("frames", 4096), ("samples_axis", 3)):
        if not 1 <= getattr(args, name) <= upper:
            parser.error(f"--{name.replace('_', '-')} must be in 1..{upper}")
    if args.preview is not None and not 0 <= args.preview < args.frames:
        parser.error("--preview must be a zero-based frame number below --frames")
    if args.workers < 1 or args.fps < 1:
        parser.error("--workers and --fps must be positive")
    args.output = args.output.resolve()
    return args


def fingerprint(args, sources):
    """Include every input to native code generation, independent of playback."""
    files = [*sources, DEFINITION, *sorted((ROOT / "compiler").rglob("*.py"))]
    spec = {
        "protocol": "little-endian-4u32-rgb24-v1",
        "optimization": "-O1",
        "side": args.side,
        "frames": args.frames,
        "samples_axis": args.samples_axis,
        "inputs": {
            f.relative_to(ROOT).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in files
        },
    }
    return hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()


def write(path, data):
    """Never expose a partial frame or a partially written cache key."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        temp.write_bytes(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def frame_path(args, index):
    return args.output / "frames" / f"{index:04d}.rgb"


def stamp(key, index, pixels):
    return f"{key} {index} {hashlib.sha256(pixels).hexdigest()}\n".encode()


def cached(args, index, key):
    path = frame_path(args, index)
    try:
        if path.stat().st_size != args.side**2 * 3:
            return False
        return path.with_suffix(".sha256").read_bytes() == stamp(
            key, index, path.read_bytes()
        )
    except FileNotFoundError:
        return False


def render(args, exe, index, key):
    request = struct.pack("<4I", args.side, index, args.frames, args.samples_axis)
    result = subprocess.run(
        [exe], cwd=args.output, input=request, capture_output=True, timeout=600
    )
    expected = args.side**2 * 3
    if result.returncode or len(result.stdout) != expected:
        detail = result.stderr.decode(errors="replace").strip()
        raise RuntimeError(
            f"frame {index}: exit {result.returncode}, expected {expected} RGB bytes, got {len(result.stdout)}. {detail}"
        )
    path = frame_path(args, index)
    write(path, result.stdout)
    write(path.with_suffix(".sha256"), stamp(key, index, result.stdout))


def generate(args, sources, pending, key):
    # A unique executable avoids stale binaries and Windows executable locks.
    with tempfile.TemporaryDirectory(dir=args.output) as folder:
        exe = Path(folder) / "raytracer.exe"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "compiler",
                "build",
                "-O1",
                *sources,
                "--def",
                DEFINITION,
                "-o",
                exe,
            ],
            cwd=ROOT,
            check=True,
        )
        if key != fingerprint(args, sorted(HERE.glob("*.my"))):
            raise RuntimeError("Source changed during compilation. Run again.")
        start = time.monotonic()
        pool = ThreadPoolExecutor(max_workers=min(args.workers, len(pending)))
        try:
            jobs = {
                pool.submit(render, args, exe, index, key): index for index in pending
            }
            for count, job in enumerate(as_completed(jobs), 1):
                job.result()
                elapsed = time.monotonic() - start
                print(
                    f"[{count}/{len(pending)}] {jobs[job]:04d}.rgb  {elapsed:.1f}s elapsed",
                    flush=True,
                )
        finally:
            pool.shutdown(wait=True, cancel_futures=True)


def encode(args):
    import imageio_ffmpeg

    target = args.output / "orbit.mp4"
    with tempfile.TemporaryDirectory(dir=args.output) as folder:
        staged = Path(folder) / target.name
        command = [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{args.side}x{args.side}",
            "-framerate",
            str(args.fps),
            "-i",
            "pipe:0",
            "-an",
            "-vf",
            "pad=ceil(iw/2)*2:ceil(ih/2)*2,scale=out_color_matrix=bt709",
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            "15",
            "-pix_fmt",
            "yuv420p",
            "-colorspace",
            "bt709",
            "-movflags",
            "+faststart",
            str(staged),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
            with process.stdin as stream:
                for index in range(args.frames):
                    stream.write(frame_path(args, index).read_bytes())
            code = process.wait()
            if code:
                raise RuntimeError(f"FFmpeg failed with exit status {code}")
        staged.replace(target)
    print(f"Saved {target}")


def main(argv=None):
    args = options(argv)
    sources = sorted(HERE.glob("*.my"))
    if not sources:
        raise RuntimeError(f"No MyLang sources in {HERE}")
    key = fingerprint(args, sources)
    (args.output / "frames").mkdir(parents=True, exist_ok=True)
    indices = range(args.frames) if args.preview is None else [args.preview]
    pending = [i for i in indices if not cached(args, i, key)]
    print(
        f"{key[:12]}  {len(indices) - len(pending)} cached, {len(pending)} to render",
        flush=True,
    )
    if pending:
        if args.encode_only:
            raise RuntimeError(
                f"Frame {pending[0]} missing, stale or corrupt. Run without --encode-only."
            )
        generate(args, sources, pending, key)
    if args.preview is not None:
        from PIL import Image

        target = args.output / "preview.png"
        pixels = frame_path(args, args.preview).read_bytes()
        Image.frombytes("RGB", (args.side, args.side), pixels).save(target)
        print(f"Saved {target}")
    elif not args.no_encode:
        encode(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ImportError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"Render failed: {error}")
