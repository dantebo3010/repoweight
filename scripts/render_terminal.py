"""Render real ANSI terminal output to a PNG or an animated GIF (dev tool for README demos).

Usage:
  python scripts/render_terminal.py OUTPUT.(png|gif) --command "repoweight gh:vitejs/vite" < captured.ansi

Needs Pillow. The text is the captured output of actually running the command.
"""

from __future__ import annotations

import argparse
import re
import sys

from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
BG = (13, 16, 23)
FG = (220, 225, 235)
SGR = re.compile(r"\x1b\[([0-9;]*)m")
BLOCKS = {"█": 1.0, "▉": 7 / 8, "▊": 6 / 8, "▋": 5 / 8, "▌": 4 / 8, "▍": 3 / 8, "▎": 2 / 8, "▏": 1 / 8}


def xterm256(n: int) -> tuple[int, int, int]:
    base = [
        (0, 0, 0),
        (205, 49, 49),
        (13, 188, 121),
        (229, 229, 16),
        (36, 114, 200),
        (188, 63, 188),
        (17, 168, 205),
        (229, 229, 229),
        (102, 102, 102),
        (241, 76, 76),
        (35, 209, 139),
        (245, 245, 67),
        (59, 142, 234),
        (214, 112, 214),
        (41, 184, 219),
        (255, 255, 255),
    ]
    if n < 16:
        return base[n]
    if n < 232:
        n -= 16
        steps = [0, 95, 135, 175, 215, 255]
        return steps[n // 36], steps[(n // 6) % 6], steps[n % 6]
    v = 8 + (n - 232) * 10
    return v, v, v


def parse(line: str):
    """Yield (text, color, bold, dim) runs for one line."""
    color, bold, dim = FG, False, False
    pos = 0
    for m in SGR.finditer(line):
        if m.start() > pos:
            yield line[pos : m.start()], color, bold, dim
        codes = [int(c) for c in m.group(1).split(";") if c] or [0]
        i = 0
        while i < len(codes):
            c = codes[i]
            if c == 0:
                color, bold, dim = FG, False, False
            elif c == 1:
                bold = True
            elif c == 2:
                dim = True
            elif c == 38 and i + 2 < len(codes) and codes[i + 1] == 5:
                color = xterm256(codes[i + 2])
                i += 2
            i += 1
        pos = m.end()
    if pos < len(line):
        yield line[pos:], color, bold, dim


def render(lines: list[str], width_chars: int, height_lines: int, size: int = 15) -> Image.Image:
    font = ImageFont.truetype(FONT, size)
    bold_font = ImageFont.truetype(FONT_BOLD, size)
    cw = font.getlength("M")
    lh = int(size * 1.32)
    pad, bar = 22, 34
    w = int(pad * 2 + cw * width_chars)
    h = pad + bar + lh * height_lines + pad
    img = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=12, outline=(40, 46, 60), width=1)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([16 + i * 20, 12, 28 + i * 20, 24], fill=c)
    title = "repoweight"
    d.text(((w - font.getlength(title)) / 2, 10), title, font=font, fill=(130, 136, 150))
    y = bar + pad // 2
    for line in lines:
        x = pad
        for text, color, bold, dim in parse(line):
            if dim:
                color = tuple(int(c * 0.55 + BG[j] * 0.45) for j, c in enumerate(color))
            for ch in text:
                frac = BLOCKS.get(ch)
                if frac is not None:  # draw bar glyphs as solid boxes so they join up
                    d.rectangle([x, y + 2, x + cw * frac, y + lh - 3], fill=color)
                else:
                    d.text((x, y), ch, font=bold_font if bold else font, fill=color)
                x += cw
        y += lh
    return img


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("output")
    ap.add_argument("--command", required=True)
    ap.add_argument("--size", type=int, default=15)
    args = ap.parse_args()
    out_lines = sys.stdin.read().rstrip("\n").split("\n")
    prompt = "\x1b[38;5;114m❯\x1b[0m "
    visible = lambda s: len(SGR.sub("", s))  # noqa: E731
    width = max(max(visible(s) for s in out_lines), len(args.command) + 2) + 2
    height = len(out_lines) + 2
    if args.output.endswith(".png"):
        render([prompt + args.command] + out_lines, width, height, args.size).save(args.output, optimize=True)
        return
    frames, durations = [], []
    cmd = args.command
    frames.append(render([prompt], width, height, args.size))
    durations.append(600)
    for i in range(2, len(cmd) + 2, 2):
        frames.append(render([prompt + cmd[:i]], width, height, args.size))
        durations.append(45)
    durations[-1] = 500
    for i in range(1, len(out_lines) + 1, 2):
        frames.append(render([prompt + cmd] + out_lines[:i], width, height, args.size))
        durations.append(70)
    frames.append(render([prompt + cmd] + out_lines, width, height, args.size))
    durations.append(6000)
    pal = [f.convert("P", palette=Image.Palette.ADAPTIVE, colors=64) for f in frames]
    pal[0].save(
        args.output,
        save_all=True,
        append_images=pal[1:],
        duration=durations,
        loop=0,
        optimize=True,
        disposal=1,
    )


if __name__ == "__main__":
    main()
