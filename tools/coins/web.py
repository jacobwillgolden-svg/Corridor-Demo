"""Puts the chosen coins on the page: frontend/src/coins/art/.

    python tools/coins/web.py

Takes what coins.py wrote in .local/coins and writes, for each coin, <coin>.webp (the price card's still picture),
<coin>-small.webp (for a line of text) and <coin>.glb (the model that turns).
"""
import shutil
from pathlib import Path

from PIL import Image

SHAPE = "hex"  # or "round": the crypto coins' shape. The dollar is always round.
LARGE, SMALL = 144, 60  # Pixels: three to a page pixel for 48, and for 18 (with a little over).

ROOT = Path(__file__).resolve().parents[2]
MADE, ART = ROOT / ".local" / "coins", ROOT / "frontend" / "src" / "coins" / "art"

ART.mkdir(parents=True, exist_ok=True)
for coin in ("usd", "usdt", "usdc", "btc", "eth"):
    kind = f"{coin}-{'round' if coin == 'usd' else SHAPE}"
    for source, name, size in ((kind, coin, LARGE), (f"{kind}-small", f"{coin}-small", SMALL)):
        picture = Image.open(MADE / f"{source}.png").convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
        picture.save(ART / f"{name}.webp", quality=86, method=6)
    shutil.copyfile(MADE / f"{kind}.glb", ART / f"{coin}.glb")
    print(kind, *(f"{path.name} {path.stat().st_size / 1000:.1f} kB" for path in sorted(ART.glob(f"{coin}[-.]*"))))
