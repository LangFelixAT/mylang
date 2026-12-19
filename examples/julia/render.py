"""Build and check the native renderer. Run from the repository root on Windows."""
import hashlib
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BUILD = Path("build/julia")
SIDE = 768
FRAMES = 180
DIGEST = "3edbd001d4e31b0be5cfe5c66bdbfffafd8a3a231045f7e7178176f5529cd3f1"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def build():
    BUILD.mkdir(parents=True, exist_ok=True)
    assembly = BUILD / "julia.s"
    library = BUILD / "kernel32.lib"
    exe = BUILD / "julia.exe"
    run(sys.executable, "-m", "compiler", HERE / "julia.my", "-o", assembly)
    run("llvm-dlltool", "-m", "i386:x86-64", "-d", HERE / "kernel32.def", "-l", library)
    run("clang", "-fuse-ld=lld", "-nostdlib", "-Wl,/entry:main",
        "-Wl,/subsystem:console", assembly, library, "-o", exe)
    with (BUILD / "raw.bin").open("wb") as stream:
        run(exe, stdout=stream)


def reference(i, j, frame):
    unit = 1 << 24

    def axis(p):
        numerator = (2 * p + 1 - SIDE) * 7 * unit
        magnitude = abs(numerator) // (4 * SIDE)
        return -magnitude if numerator < 0 else magnitude

    x, y = axis(i), axis(j)
    for n in range(96):
        if x*x + y*y > 4 * unit * unit:
            return n
        x, y = (((x*x - y*y) >> 24) - (4*unit // 5),
                ((2*x*y) >> 24) + (20 + frame)*unit // 1000)
    return 96


def check():
    raw = BUILD / "raw.bin"
    with raw.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != DIGEST:
            raise ValueError(f"Unexpected output digest {digest}")
        for frame in range(FRAMES):
            for j in range(0, SIDE, 79):
                for i in range(0, SIDE, 77):
                    stream.seek((frame * SIDE + j) * SIDE + i)
                    if stream.read(1)[0] != reference(i, j, frame):
                        raise ValueError(f"Mismatch at frame {frame}, ({i}, {j})")
    print(f"Verified {raw.stat().st_size:,} bytes and 100 pixels per frame.")


def palette():
    stops = [(0, "080d1a"), (2, "101b39"), (4, "224da3"), (7, "32d6ef"),
             (10, "fff6cc"), (14, "ff9862"), (19, "cc445c"), (25, "54266b"),
             (34, "7273f7"), (46, "7cfcff"), (61, "ffcb72"), (80, "f64e54"),
             (95, "fef3d8"), (96, "080d1a")]
    colors = []
    for (a, c), (b, d) in zip(stops, stops[1:]):
        for n in range(a, b):
            for low, high in zip(bytes.fromhex(c), bytes.fromhex(d)):
                colors.append(round(low + (high - low)*(n - a)/(b - a)))
    return colors + list(bytes.fromhex(stops[-1][1]))


def image(frame):
    from PIL import Image

    with (BUILD / "raw.bin").open("rb") as stream:
        stream.seek(frame * SIDE * SIDE)
        pixels = Image.frombytes("P", (SIDE, SIDE), stream.read(SIDE * SIDE))
    pixels.putpalette(palette())
    return pixels


if __name__ == "__main__":
    build()
    check()
    image(136).save(BUILD / "julia.png")
    images = [image(n).resize((384, 384)) for n in range(0, FRAMES, 3)]
    images[0].save(BUILD / "julia.gif", save_all=True, append_images=images[1:],
                   duration=90, loop=0, optimize=False)
    print(f"Open {BUILD / 'julia.gif'} to watch the sweep.")
