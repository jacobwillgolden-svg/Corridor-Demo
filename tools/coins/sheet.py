"""The coins in both shapes on one picture, on the page's dark ground: large, then at the sizes the page shows them.

Reads .local/coins/<coin>-<shape>.png and <coin>-<shape>-small.png (coins.py) and writes .local/coins/all-five.png.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parents[2] / ".local" / "coins"
COINS = {"usd": "$250", "usdt": "120 USDT", "usdc": "300 USDC", "btc": "0.0042 BTC", "eth": "0.15 ETH"}
GROUND, TEXT, MUTED = "#050b16", "#dceeff", "#9dbbd8"
LARGE, GAP, EDGE, LEFT = 260, 20, 40, 110


def font(size, bold=False):
    return ImageFont.truetype("seguisb.ttf" if bold else "segoeui.ttf", size)


def picture(kind, size):
    path = HERE / f"{kind}{'-small' if size <= 48 else ''}.png"
    return Image.open(path).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)


tall = 470
sheet = Image.new("RGBA", (EDGE + LEFT + 5 * (LARGE + GAP) + EDGE, tall * 2 + 20), GROUND)
draw = ImageDraw.Draw(sheet)
for row, (letter, shape, words) in enumerate((("A", "round", "Round"), ("B", "hex", "Hexagons,\nround dollar"))):
    top = 24 + row * tall
    draw.text((EDGE, top + 90), letter, font=font(44, True), fill=TEXT)
    draw.text((EDGE, top + 148), words, font=font(15), fill=MUTED)
    for k, name in enumerate(COINS):
        kind = f"{name}-{'round' if name == 'usd' else shape}"
        sheet.alpha_composite(picture(kind, LARGE), (EDGE + LEFT + k * (LARGE + GAP), top))
    y = top + LARGE + 22
    for size in (18, 24, 36):
        draw.text((EDGE, y + size / 2), f"{size} px", font=font(15), fill=MUTED, anchor="lm")
        x = EDGE + LEFT
        for name, held in COINS.items():
            kind = f"{name}-{'round' if name == 'usd' else shape}"
            sheet.alpha_composite(picture(kind, size), (x, y))
            draw.text((x + size + 7, y + size / 2), held, font=font(15, True), fill=TEXT, anchor="lm")
            x += size + 7 + int(draw.textlength(held, font=font(15, True))) + 24
        y += size + 20
sheet.convert("RGB").save(HERE / "all-five.png")
print(HERE / "all-five.png", sheet.size)
