"""Decode both final videos and check their timing, motion and loop seams."""

import hashlib
from pathlib import Path
import statistics

from imageio_ffmpeg import read_frames
from PIL import Image, ImageChops, ImageStat

BUILD = Path(__file__).resolve().parents[2] / "build" / "raytracer"


def difference(a, b):
    return statistics.mean(ImageStat.Stat(ImageChops.difference(a, b)).mean)


def verify(name, side, count):
    path = BUILD / name
    stream = read_frames(str(path), pix_fmt="rgb24")
    header = next(stream)
    if header["size"] != (side, side) or header["fps"] != 24:
        raise ValueError(f"{name} has unexpected dimensions or frame rate: {header}")
    first = previous = None
    motion = []
    actual = 0
    for actual, frame in enumerate(stream, 1):
        current = Image.frombytes("RGB", (side, side), frame).resize((96, 96))
        if first is None:
            first = current
        else:
            motion.append(difference(previous, current))
        previous = current
    if actual != count:
        raise ValueError(f"{name} has {actual} frames, expected {count}")
    seam = difference(previous, first)
    # The film begins and ends with the uncaptioned animation. Compare the
    # cut with its immediate neighbors, away from the title fade.
    nearby = statistics.median(motion[:4] + motion[-4:])
    if nearby < 0.1 or not 0.35 * nearby < seam < 2 * nearby:
        raise ValueError(f"Unexpected seam delta {seam} vs neighboring {nearby}")
    if name == "orbit.mp4" and (
        min(motion) < 0.05 or max(motion) > 5 * statistics.median(motion)
    ):
        raise ValueError("Check orbit for a repeated frame or a discontinuity")
    print(
        f"{name}  {actual} frames at 24 fps  {side} square  seam {seam:.2f} vs nearby {nearby:.2f}"
    )
    print(hashlib.sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    verify("orbit.mp4", 960, 192)
    verify("walkthrough.mp4", 1080, 1152)
