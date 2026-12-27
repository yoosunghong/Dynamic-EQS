"""Point letters (A-E) for the floor effect, and portrait cut-outs from the UE captures.

    python textures.py letters          -> Saved/Spectator/T_PointLetters.png
    python textures.py portraits        -> Saved/Spectator/T_Portrait_<Role>_<Team>.png
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

OUT = Path(__file__).resolve().parents[2] / "Saved/Spectator"
FONT = Path("E:/UE/UE_5.6/Engine/Content/Slate/Fonts/Roboto-Bold.ttf")


def letters():
    cell = 256
    atlas = Image.new("L", (cell * 5, cell), 0)
    draw = ImageDraw.Draw(atlas)
    font = ImageFont.truetype(str(FONT), 230)
    for i, c in enumerate("ABCDE"):
        draw.text((cell * i + cell // 2, cell // 2), c, 255, font, anchor="mm")
    atlas.convert("RGB").save(OUT / "T_PointLetters.png")


def portraits():
    for colour in sorted(OUT.glob("raw_*_colour.png")):
        name = colour.stem[4:-7]
        image = Image.open(colour).convert("RGB")
        # SceneColorHDR stores inverse opacity in alpha: 0 where the body is.
        matte = ImageOps.invert(Image.open(OUT / f"raw_{name}_alpha.png").getchannel("A"))
        matte = matte.filter(ImageFilter.GaussianBlur(1))
        image.putalpha(matte)
        image.resize((256, 256), Image.LANCZOS).save(OUT / f"T_Portrait_{name}.png")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    {"letters": letters, "portraits": portraits}[sys.argv[1]]()
