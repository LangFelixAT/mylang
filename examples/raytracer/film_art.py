"""Draw the six explanatory sequences for the compiler walkthrough."""

from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont

NAVY = "#0A1426"
PANEL = "#14243B"
IVORY = "#FFF2DF"
MUTED = "#A8BBD3"
DIM = "#526889"
LINE = "#304664"
ORANGE = "#FF9A5A"
CYAN = "#69E4D9"
SOFT = "#23384E"


def ease(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


def blend(a, b, t):
    return tuple(
        round(int(a[i : i + 2], 16) * (1 - t) + int(b[i : i + 2], 16) * t)
        for i in [1, 3, 5]
    )


@lru_cache(None)
def font(size, style="body"):
    for file in {
        "body": ("segoeui", "DejaVuSans"),
        "title": ("segoeuib", "DejaVuSans-Bold"),
        "heavy": ("segoeuiz", "DejaVuSans-Bold"),
        "code": ("consola", "DejaVuSansMono"),
        "strong": ("consolab", "DejaVuSansMono-Bold"),
    }[style]:
        try:
            return ImageFont.truetype(file + ".ttf", size)
        except OSError:
            pass
    raise OSError("Install Segoe UI and Consolas, or DejaVu Sans and DejaVu Sans Mono.")


class Canvas:
    def __init__(self, img=None):
        self.img = img if img is not None else Image.new("RGB", (1080, 1080), NAVY)
        self.d = ImageDraw.Draw(self.img)

    def text(
        self, x, y, label, size, color=IVORY, style="body", anchor="lm", limit=960
    ):
        face = font(size, style)
        width = self.d.textlength(label, font=face)
        if width > limit:
            face = font(int(size * limit / width), style)
        self.d.text((round(x), round(y)), label, font=face, anchor=anchor, fill=color)

    def line(self, x, y, u, v, color=LINE, width=3):
        self.d.line((x, y, u, v), fill=color, width=width)

    def box(self, x, y, w, h, fill=PANEL, stroke=None, r=15):
        self.d.rounded_rectangle(
            (x, y, x + w, y + h), radius=r, fill=fill, outline=stroke, width=3
        )

    def dot(self, x, y, color, r=8):
        self.d.ellipse((x - r, y - r, x + r, y + r), fill=color)

    def wire(self, x, y, u, v, t, color=CYAN):
        self.line(x, y, u, v)
        t = max(0, min(t, 1))
        if t:
            self.line(x, y, x + (u - x) * t, y + (v - y) * t, color, 4)
        if 0 < t < 1:
            self.dot(x + (u - x) * t, y + (v - y) * t, IVORY, 7)

    def brand(self, x, y):
        for j, color in enumerate([ORANGE, CYAN]):
            self.line(x + j * 18, y - 16, x + 14 + j * 18, y, color, 5)
            self.line(x + j * 18, y + 16, x + 14 + j * 18, y, color, 5)
        self.text(x + 54, y - 2, "MyLang", 34, IVORY, "heavy")

    def header(self, index, title, caption, t):
        self.brand(63, 73)
        labels = [
            "Source",
            "Parsing",
            "Optimization",
            "Control flow",
            "Assembly",
            "Linking",
        ]
        self.text(
            1015, 73, f"0{index + 1}   /   {labels[index]}", 29, CYAN, "strong", "rm"
        )
        self.line(64, 126, 1016, 126, LINE, 2)
        self.text(60, 210 + 20 * (1 - ease(t * 2.7)), title, 69, IVORY, "title")
        self.text(63, 297, caption, 35, MUTED)
        for i in range(6):
            x = 64 + 161 * i
            self.line(x, 1011, x + 146, 1011, ORANGE if i < index else LINE, 5)
            if i == index:
                self.line(
                    x,
                    1011,
                    x + 146 * min(1, t / [6, 6, 6, 7, 6, 4][index]),
                    1011,
                    ORANGE,
                    5,
                )

    def centered(self, y, s, size=37, color=IVORY, style="body"):
        self.text(540, y, s, size, color, style, "mm")


def code(t, tr):
    c = Canvas()
    c.header(
        0,
        "Limit the light.",
        "clamp keeps lighting factors between 0 and 1.",
        t,
    )
    c.box(62, 382, 956, 452)
    c.text(96, 425, "scene.my", 30, CYAN, "strong")
    c.text(979, 425, "clamp", 30, MUTED, "code", "rm")
    c.line(96, 465, 980, 465, LINE, 2)
    row = 1 if t < 2.1 else 2 if t < 3.25 else 3 if t < 4.7 else 4
    top = 509 + 55 * row
    c.box(84, top - 25, 912, 52, SOFT, r=5)
    c.line(85, top - 24, 85, top + 24, ORANGE, 4)
    size = 37
    width = font(size, "strong").getlength("0")
    for i, line in enumerate(tr.lines):
        y = 509 + i * 55
        c.text(114, y, str(i + 1), 28, MUTED if i == row else DIM, "code")
        for token in line:
            lex = token.lexeme
            color = (
                CYAN
                if lex in ("i64", "if", "return")
                else ORANGE
                if lex in ("clamp", "unit", "1", "16", "0")
                else IVORY
            )
            c.text(169 + (token.column - 1) * width, y, lex, size, color, "strong")
    c.centered(
        911,
        [
            "Fixed-point math stores one as 1 << 16.",
            "Negative inputs become zero.",
            "Inputs above one become one.",
            "Everything in between passes through.",
        ][row - 1],
        35,
    )
    return c.img


def syntax(t, tr):
    c = Canvas()
    c.header(
        1,
        "Read the expression.",
        "The lexer finds tokens. The parser builds a syntax tree.",
        t,
    )
    k = ease((t - 1.6) / 1.1)
    for i, token in enumerate(tr.shift_tokens):
        x = [220, 540, 860][i]
        y = 563 + ([-1, 1, -1][i]) * (-140) * k
        if i != 1:
            c.wire(540, 563 - 140 * k, x, y, ease((t - 2.25) * 1.5))
    for i, token in enumerate(tr.shift_tokens):
        x = [220, 540, 860][i]
        y = 563 + ([1, -1, 1][i]) * 140 * k
        col = ORANGE if i == 1 else CYAN
        arrive = ease((t - i * 0.25) * 3)
        w = 248
        c.box(
            x - w / 2,
            y - 69,
            w,
            138,
            blend(NAVY, PANEL, arrive),
            blend(LINE, col, arrive),
        )
        c.text(x, y - 20, token.lexeme, 62, blend(DIM, IVORY, arrive), "strong", "mm")
        label = token.kind.name if t < 2.55 else (tr.operator if i == 1 else "integer")
        c.text(x, y + 36, label, 26, col, "code", "mm")
        if t > 2.65:
            c.text(
                x,
                y + 103,
                tr.types[i],
                31,
                blend(NAVY, col, ease((t - 2.65) * 2)),
                "strong",
                "mm",
            )
    if t < 2.6:
        c.centered(903, "Three tokens form a left shift.", 39)
    else:
        c.centered(891, "The value is signed. The shift count is unsigned.", 34)
        c.centered(943, "The result has type i64.", 34, CYAN, "title")
    return c.img


def fold(t, tr):
    c = Canvas()
    c.header(
        2,
        "Compute it once.",
        "The compiler can fold the shift into a constant.",
        t,
    )
    c.centered(418, tr.expression, 74, IVORY, "strong")
    # Show the low seventeen bits of the fixed-point unit.
    x = 99
    shift = tr.shift[1] * ease((t - 0.35) / 2.55)
    for i in range(17):
        cx = x + i * 55
        lit = 16 - i == round(shift)
        c.box(cx - 23, 513, 46, 74, ORANGE if lit else PANEL, r=6)
        c.text(cx, 549, "1" if lit else "0", 44, NAVY if lit else MUTED, "strong", "mm")
    c.line(x, 626, x + 880, 626, LINE, 3)
    c.line(x + 880, 626, x + (16 - shift) * 55, 626, ORANGE, 4)
    c.dot(x + (16 - shift) * 55, 626, ORANGE)
    c.text(94, 669, "bit 16", 28, MUTED, "code")
    c.text(990, 669, "bit 0", 28, MUTED, "code", "rm")
    c.centered(784, f"{tr.shift[0] << round(shift):,}", 98, CYAN, "heavy")
    c.centered(
        922,
        "The compiler replaces both uses of unit with 65536."
        if t >= 2.95
        else "Move the set bit 16 places left.",
        36,
    )
    return c.img


def graph(t, tr):
    c = Canvas()
    c.header(
        3,
        "Choose a return path.",
        "The optimized IR routes each input through basic blocks.",
        t,
    )
    coords = list(zip([303, 830, 303, 830, 303], [433, 433, 650, 650, 867]))
    case = 0 if t < 2.1 else 1 if t < 4.55 else 2
    x_value = (-100, 81000, 42000)[case]
    path, result = tr.follow(x_value)
    elapsed = t - [0, 2.1, 4.55][case]
    for i, idx in enumerate(tr.ids):
        x, y = coords[i]
        for j, dest in enumerate(tr.nodes[idx][1]):
            k = tr.ids.index(dest)
            u, v = coords[k]
            selected = i in path and k in path
            progress = (
                ease((elapsed - (path.index(i) * 0.55 if selected else 0) - 0.2) * 2.1)
                if selected
                else 0
            )
            c.wire(x, y, u, v, progress, ORANGE)
            c.text(
                (x + u) / 2 + (37 if j else 0),
                (y + v) / 2 + (-26 if not j else 0),
                "yes" if not j else "no",
                25,
                ORANGE if selected else MUTED,
                "title",
                "mm",
            )
    for i, idx in enumerate(tr.ids):
        x, y = coords[i]
        active = i in path and elapsed >= path.index(i) * 0.55
        col = ORANGE if active else LINE
        c.box(x - 181, y - 66, 362, 132, PANEL, col)
        c.text(x, y - 29, f"bb{idx}", 26, col if active else MUTED, "code", "mm")
        c.text(
            x, y + 19, tr.nodes[idx][0], 39, IVORY if active else MUTED, "strong", "mm"
        )
    c.text(656, 829, f"x = {x_value}", 35, CYAN, "strong")
    if elapsed > 0.55 * (len(path) - 1):
        c.text(656, 891, f"Result   {result}", 38, IVORY, "title")
    return c.img


def assembly(t, tr):
    c = Canvas()
    c.header(
        4,
        "Emit x86-64 assembly.",
        f"The compiler emits {tr.instructions[1]} instructions for clamp, down from {tr.instructions[0]}.",
        t,
    )
    c.box(62, 379, 957, 470)
    c.text(97, 425, "clamp    /    optimized excerpt", 29, CYAN, "strong")
    c.text(979, 425, "-O1", 29, CYAN, "strong", "rm")
    c.line(97, 461, 979, 461, LINE, 2)
    row = 2 if t < 2.6 else 4 if t < 4.2 else 8
    for i, line in enumerate(tr.excerpt):
        y = 493 + 40 * i
        op, args = line.split(" ", 1)
        if i == row:
            c.box(85, y - 19, 912, 40, SOFT, r=5)
            c.line(86, y - 18, 86, y + 18, ORANGE, 4)
        c.text(120, y, op, 32, ORANGE if i == row else CYAN, "strong")
        c.text(301, y, args, 32, IVORY if i == row else MUTED, "code")
    caption = {
        2: "Load 65536 directly into the register.",
        4: "Compare x with the upper bound.",
        8: "Jump if x did not exceed the limit.",
    }
    c.centered(921, caption[row], 37)
    return c.img


def linking(t, tr):
    c = Canvas()
    c.header(
        5,
        "Link a Windows program.",
        "Clang assembles the code. LLD links the objects.",
        t,
    )
    for i, name in enumerate(["main", "math", "scene"]):
        y = 431 + i * 109
        c.text(68, y, name + ".my", 34, IVORY, "strong")
        c.wire(251, y, 364, y, ease((t - 0.25 * i) * 1.5))
        c.text(
            383,
            y,
            f"part{i}.obj",
            32,
            blend(DIM, CYAN, ease((t - 0.25 * i) * 1.5)),
            "strong",
        )
        c.wire(578, y, 720, 592, ease((t - 0.25 * i - 0.7) * 1.5), ORANGE)
    c.text(67, 758, "kernel32.def", 33, IVORY, "strong")
    c.wire(309, 758, 366, 758, ease((t - 0.7) * 1.5))
    c.text(383, 758, "import0.lib", 29, CYAN, "strong")
    c.wire(578, 758, 720, 592, ease((t - 1.6) * 1.5), ORANGE)
    speed = ease((t - 2) * 1.6)
    c.dot(720, 592, blend(LINE, ORANGE, speed), 10)
    c.text(
        746, 592, "raytracer.exe", 33, blend(MUTED, ORANGE, speed), "strong", limit=280
    )
    c.centered(896, "The executable writes one RGB frame per run.", 36)
    return c.img


def titles(image, t):
    opening = t < 5
    k = (
        ease((t - 0.25) / 0.65) * (1 - ease((t - 4.1) / 0.7))
        if opening
        else ease((t - 42) / 0.7) * (1 - ease((t - 46.5) / 0.85))
    )
    if k == 0:
        return image
    mask = Image.new("L", (1, 1080))
    mask.putdata(
        [round(242 * ease((y - (375 if opening else 570)) / 520)) for y in range(1080)]
    )
    layer = Image.new("RGB", (1080, 1080), NAVY)
    c = Canvas(Image.composite(layer, image, mask.resize((1080, 1080))))
    offset = round(34 * (1 - k))
    if opening:
        c.brand(67, 696 + offset)
        c.text(58, 809 + offset, "I wrote this ray tracer", 83, IVORY, "heavy")
        c.text(58, 914 + offset, "in my own language.", 83, CYAN, "heavy")
    else:
        c.brand(67, 848 + offset)
        c.text(64, 940 + offset, "github.com/LangFelixAT/mylang", 50, IVORY, "strong")
    return Image.blend(image, c.img, k)


SCENES = (code, syntax, fold, graph, assembly, linking)
