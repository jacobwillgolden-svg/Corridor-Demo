"""All five coins on one picture, on the page's dark ground: large, then at the sizes the page shows them.

Reads .local/coins/<coin>.png and <coin>-small.png (coins.py) and writes .local/coins/all-five.png.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parents[2] / ".local" / "coins"
COINS = {"usd": "$250", "usdt": "120 USDT", "usdc": "300 USDC", "btc": "0.0042 BTC", "eth": "0.15 ETH"}
NAMES = {"usd": "Dollar", "usdt": "USDT", "usdc": "USDC", "btc": "BTC", "eth": "ETH"}
TODAY = {"usd": ("$", "#4ade80"), "usdt": ("T", "#4fc3a1"), "usdc": ("U", "#4d9fff"), "btc": ("\u20bf", "#e0a15a"),
         "eth": ("\u039e", "#a9b4ff")}  # the flat marks on the page now
GROUND, TEXT, MUTED, LINE = "#050b16", "#dceeff", "#9dbbd8", "#12304a"
LARGE, GAP, EDGE = 300, 24, 48

pictures = {name: Image.open(HERE / f"{name}.png").convert("RGBA") for name in COINS}
smalls = {name: Image.open(HERE / f"{name}-small.png").convert("RGBA") for name in COINS}


def font(size, bold=False):
    return ImageFont.truetype("seguisb.ttf" if bold else "segoeui.ttf", size)


def small(name, size):
    return (smalls if size <= 48 else pictures)[name].resize((size, size), Image.Resampling.LANCZOS)


wide = EDGE * 2 + LARGE * 5 + GAP * 4
sheet = Image.new("RGBA", (wide, 620), GROUND)
draw = ImageDraw.Draw(sheet)
for k, name in enumerate(COINS):
    x = EDGE + k * (LARGE + GAP)
    sheet.alpha_composite(small(name, LARGE), (x, 36))
    draw.text((x + LARGE / 2, 352), NAMES[name], font=font(20), fill=MUTED, anchor="mm")
y = 410
right = 1000
draw.text((right, y + 9), "18 px now", font=font(16), fill=MUTED, anchor="lm")
for k, (name, (mark, tint)) in enumerate(TODAY.items()):
    dot = Image.new("RGBA", (144, 144))
    pen = ImageDraw.Draw(dot)
    pen.ellipse((0, 0, 143, 143), fill=tint)
    pen.text((72, 72), mark, font=font(82, True), fill="#04101f", anchor="mm")
    x = right + 100 + k * 105
    sheet.alpha_composite(dot.resize((18, 18), Image.Resampling.LANCZOS), (x, y))
    draw.text((x + 25, y + 9), COINS[name].split()[0], font=font(15, True), fill=TEXT, anchor="lm")
for size in (18, 24, 36):
    draw.text((EDGE, y + size / 2), f"{size} px", font=font(16), fill=MUTED, anchor="lm")
    x = EDGE + 90
    for name, held in COINS.items():
        sheet.alpha_composite(small(name, size), (x, y))
        draw.text((x + size + 7, y + size / 2), held, font=font(15, True), fill=TEXT, anchor="lm")
        x += size + 7 + int(draw.textlength(held, font=font(15, True))) + 22
    y += size + 28
sheet.convert("RGB").save(HERE / "all-five.png")
print(HERE / "all-five.png", sheet.size)
