# Afterglow • a CPU ray tracer in MyLang

Five mirrored spheres hang over a checkerboard at sunset. Follow the little gold
sphere in the chrome one as the camera moves. Its reflection follows the same
geometry as the original.

![Native frame zero showing a sunset reflected in five spheres](preview.png)

The three MyLang units calculate every RGB value. Python starts one Windows
process per frame, caches the bytes and feeds them to FFmpeg. For the separate
compiler walkthrough, Python also draws typography and diagrams over the footage.

## Reproduce the films

From the repository root, use 64-bit Python 3.12 or newer on Windows x64 with
Clang, LLD and llvm-dlltool available as in the [build guide](../../docs/build.md).
The walkthrough uses Segoe UI and Consolas with DejaVu fallbacks.

```powershell
python -m pip install "Pillow>=10" "imageio-ffmpeg>=0.5"
python examples/raytracer/render.py --samples-axis 2 --preview 0
python examples/raytracer/render.py --samples-axis 2
python examples/raytracer/film.py
python examples/raytracer/verify.py
```

Look in `build/raytracer/` for the PNG preview, the 8-second `orbit.mp4` loop
and the 48-second `walkthrough.mp4`. Both videos are silent H.264 at 24 fps.
The walkthrough follows the same frame clock across its closing and opening
shots. The verifier decodes both videos, checks dimensions, timing and frame
counts, then compares the end-to-start motion with adjacent frames.

The 192 raw frames take about 506 MiB. Rerun the same commands to resume after
interruption. The renderer checks each frame against a digest of its pixels,
source files, compiler and settings. For a faster draft, use a separate folder
so the full-size cache stays intact.

```powershell
python examples/raytracer/render.py --output build/draft --side 320 --frames 48 --fps 6 --workers 3
```

## From a ray to a pixel

1. [main.my](main.my) places samples at subpixel centers and averages colors
   before saturation. The final loop traces 707,788,800 primary rays at
   960 × 960 and four samples per pixel.
2. [math.my](math.my) provides integer square roots and normalization.
   Coordinates have 16 fractional bits in signed 64-bit storage. The periodic
   sine approximation drives a camera sweep, floating spheres and a moving
   directional light. The animation samples a half-open interval of one turn.
3. [scene.my](scene.my) builds the camera basis and finds the nearest sphere
   or plane for each ray. Shading combines diffuse light, specular highlights,
   approximate soft shadows and up to three reflected rays. A small normal
   offset keeps a reflected ray from immediately hitting its starting surface.
   The sun, mountains and studio panels are procedural features of the sky.
   The shading model is stylized and uses display-space RGB.

## Follow one real function

[film_trace.py](film_trace.py) extracts the six lines of `clamp` from the scene
and compiles them in isolation using this checkout. The film shows the tokens
and typed tree for `1 << 16`, its reduction to 65,536, the optimized control-flow
graph and an assembly excerpt. The illustrated input follows one branch of
the graph. Counts refer to emitted instructions in this function, not runtime
speed. Inspect the complete unit with the following commands.

```powershell
python -m compiler --library examples/raytracer/scene.my --emit-ir -O1 -o build/scene.ir
python -m compiler --library examples/raytracer/scene.my -O1 -o build/scene.s
python -m pytest tests/test_raytracer.py
```

## Native frame protocol

The executable reads four little-endian unsigned 32-bit integers from stdin
and writes one top-down RGB24 frame to stdout. Fields are side length
(1–1920), zero-based frame number, frame count (1–4096) and samples per axis
(1–3). An incomplete request exits with 1, invalid values with 2 and a failed
write with 3. Each row has exactly three bytes per pixel without padding.

The [native tests](../../tests/test_raytracer.py) check frame digests across
both optimization levels, subpixel averaging and invalid requests. They need
no media packages.
