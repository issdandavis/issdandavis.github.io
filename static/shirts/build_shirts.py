"""Build the two shirt graphics. Words are drawn with a font, not an image model."""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SRC = HERE / "glassblower-source.jpg"
NAVY = (8, 18, 42)
GOLD = (255, 214, 120)
CREAM = (244, 236, 214)
FONT = Path(r"C:\Windows\Fonts\impact.ttf")


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT), size)


def center_text(draw: ImageDraw.ImageDraw, text: str, y: int, face: ImageFont.FreeTypeFont, fill, width: int) -> int:
    box = draw.textbbox((0, 0), text, font=face)
    w = box[2] - box[0]
    h = box[3] - box[1]
    x = (width - w) // 2 - box[0]
    draw.text((x, y - box[1]), text, font=face, fill=fill)
    return y + h


def math_shirt(width: int = 2400) -> Path:
    art = Image.open(SRC).convert("RGB")
    art.thumbnail((int(width * 0.94), int(width * 0.94)), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (width, art.height + int(width * 0.40)), NAVY)
    top = int(width * 0.03)
    canvas.paste(art, ((width - art.width) // 2, top))
    draw = ImageDraw.Draw(canvas)
    y = top + art.height + int(width * 0.02)
    face = font(int(width * 0.09))
    y = center_text(draw, "DO MATH", y, face, CREAM, width) + int(width * 0.012)
    bottom = center_text(draw, "NOT METH", y, face, GOLD, width)
    canvas = canvas.crop((0, 0, width, bottom + int(width * 0.04)))
    out = HERE / "do-math-not-meth.png"
    canvas.save(out, "PNG", optimize=True)
    return out


def eye(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, depth: int) -> None:
    if r < 3.2 or depth < 0:
        return
    draw.ellipse((cx - r, cy - r * 0.62, cx + r, cy + r * 0.62), fill=(232, 226, 210))
    iris = r * 0.46
    draw.ellipse((cx - iris, cy - iris, cx + iris, cy + iris), fill=(214, 148, 36))
    for scale, color in ((0.78, (168, 92, 22)), (0.58, (92, 42, 14)), (0.40, (28, 18, 12))):
        rr = iris * scale
        draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=color)
    pupil = iris * 0.34
    draw.ellipse((cx - pupil, cy - pupil, cx + pupil, cy + pupil), fill=(6, 8, 18))
    hl = pupil * 0.28
    draw.ellipse((cx - pupil * 0.35, cy - pupil * 0.55, cx - pupil * 0.35 + hl, cy - pupil * 0.55 + hl), fill=(255, 248, 230))
    eye(draw, cx, cy, pupil * 1.15, depth - 1)
    if depth >= 3:
        for i in range(6):
            ang = math.radians(i * 60 - 90)
            eye(
                draw,
                cx + math.cos(ang) * r * 0.62,
                cy + math.sin(ang) * r * 0.40,
                r * 0.20,
                depth - 2,
            )


def eye_fractal(side: int = 2400) -> Path:
    canvas = Image.new("RGB", (side, side), NAVY)
    draw = ImageDraw.Draw(canvas)
    eye(draw, side / 2, side / 2, side * 0.46, 7)
    out = HERE / "eye-fractal.png"
    canvas.save(out, "PNG", optimize=True)
    return out


def main() -> None:
    if not SRC.is_file():
        raise SystemExit(f"missing source art: {SRC}")
    for path in (math_shirt(), eye_fractal()):
        print(f"{path.name} {path.stat().st_size}")


if __name__ == "__main__":
    main()
