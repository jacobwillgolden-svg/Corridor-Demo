"""The page's own font at one weight, as a file Blender can read: .local/coins/mark.ttf, only the coins' five marks."""
from pathlib import Path

from fontTools.subset import Subsetter
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".local" / "coins"
MARKS = "$TU\u20bf\u039e"

font = TTFont(ROOT / "frontend" / "public" / "fonts" / "InterVariable.woff2")
missing = [mark for mark in MARKS if ord(mark) not in font.getBestCmap()]
if missing:
    raise SystemExit(f"The font has no {missing}")
wanted = Subsetter()
wanted.populate(text=MARKS)
wanted.subset(font)
font = instantiateVariableFont(font, {axis.axisTag: {"wght": 760}.get(axis.axisTag, axis.maxValue) for axis in font["fvar"].axes})
font.flavor = None
OUT.mkdir(parents=True, exist_ok=True)
font.save(OUT / "mark.ttf")
print("mark.ttf", (OUT / "mark.ttf").stat().st_size, "bytes")
