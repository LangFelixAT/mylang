"""Render a 48 s, 1080-square silent walkthrough after running render.py --samples-axis 2.

    python examples/raytracer/film.py --preview 2 7 15 21 27 33 38 44
    python examples/raytracer/film.py

Preview times are seconds. Use --still path/to/preview.png only for title
layout checks before the full sequence is available. The final encode always
requires all 192 raw 960-square RGB frames. No native compiler tools are run.
"""

import argparse
from pathlib import Path
import subprocess
import tempfile

from PIL import Image, ImageDraw

import render
from film_art import SCENES, ORANGE, ease, titles
from film_trace import BUILD, HERE, Trace

FPS = 24
DURATION = 48
SIDE = 1080
PERIOD = 192
CUTS = (5, 11, 17, 23, 30, 36, 40)


def orbit(index, still):
    if still is not None:
        return still.copy()
    path = BUILD / "frames" / f"{index % PERIOD:04d}.rgb"
    pixels = path.read_bytes()
    if len(pixels) != 960 * 960 * 3:
        raise ValueError(f"{path} must be 960 by 960, RGB24")
    return Image.frombytes("RGB", (960, 960), pixels).resize(
        (SIDE, SIDE), Image.Resampling.LANCZOS
    )


def shot(index, t, trace, still):
    if index in (-1, len(SCENES)):
        return titles(orbit(round(t * FPS), still), t)
    return SCENES[index](max(0, t - CUTS[index]), trace)


def frame(number, trace, still=None):
    """The orbit uses the absolute frame clock, so 1151 → 0 is 191 → 0."""
    t = number / FPS
    index = sum(t >= cut for cut in CUTS) - 1
    for k, cut in enumerate(CUTS):
        if abs(t - cut) < 0.18:
            before = shot(k - 1, t, trace, still)
            after = shot(k, t, trace, still)
            f = ease((t - cut + 0.18) / 0.36)
            # Keep the header stationary between chapters.
            y = 0 if k in (0, len(SCENES)) else 132
            edge = round((SIDE + 208) * f) - 180
            mask = Image.new("L", before.size)
            ImageDraw.Draw(mask).polygon(
                [(0, y), (edge + 180, y), (edge, SIDE), (0, SIDE)], fill=255
            )
            result = Image.composite(after, before, mask)
            if y:
                result.paste(after.crop((0, 0, SIDE, y)), (0, 0))
            ImageDraw.Draw(result).line(
                (edge + 180, y, edge, SIDE), fill=ORANGE, width=6
            )
            return result
    return shot(index, t, trace, still)


def encode(trace):
    import imageio_ffmpeg

    config = render.options(
        ["--side", "960", "--frames", str(PERIOD), "--samples-axis", "2"]
    )
    key = render.fingerprint(config, sorted(HERE.glob("*.my")))
    for n in range(PERIOD):
        if not render.cached(config, n, key):
            raise ValueError(
                f"Frame {n} missing, stale or corrupt. Run render.py --samples-axis 2 first."
            )
    print(f"Verified {PERIOD} frames against renderer {key[:12]}.", flush=True)
    target = BUILD / "walkthrough.mp4"
    with tempfile.TemporaryDirectory(dir=BUILD) as folder:
        staged = Path(folder) / target.name
        command = [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{SIDE}x{SIDE}",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "15",
            "-movflags",
            "+faststart",
            str(staged),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
            for n in range(DURATION * FPS):
                if n % (FPS * 4) == 0:
                    print(f"Rendering {n // FPS:02d}/{DURATION}s", flush=True)
                proc.stdin.write(frame(n, trace).tobytes())
        if proc.returncode:
            raise RuntimeError(f"FFmpeg failed with status {proc.returncode}")
        staged.replace(target)
    print(target)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--preview",
        type=float,
        nargs="+",
        help="Save PNG stills at the specified seconds",
    )
    parser.add_argument(
        "--still",
        type=Path,
        help="Use a preview image for the opening and closing stills",
    )
    args = parser.parse_args()
    if args.still and not args.preview:
        parser.error("--still requires --preview")
    trace = Trace((HERE / "scene.my").read_text(encoding="utf-8-sig"))
    if args.preview:
        dest = BUILD / "stills"
        dest.mkdir(parents=True, exist_ok=True)
        still = None
        if args.still:
            with Image.open(args.still) as img:
                still = img.convert("RGB").resize(
                    (SIDE, SIDE), Image.Resampling.LANCZOS
                )
        for t in args.preview:
            if not 0 <= t < DURATION:
                parser.error("Choose preview seconds in [0,48)")
            n = min(round(t * FPS), FPS * DURATION - 1)
            path = dest / f"{n:04d}.png"
            frame(n, trace, still).save(path)
            print(path)
    else:
        encode(trace)


if __name__ == "__main__":
    main()
