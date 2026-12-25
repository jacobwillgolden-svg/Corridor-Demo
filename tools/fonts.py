"""Makes frontend/src/fonts/: the page's fonts, cut to the letters and weights it uses. 450 kB become about 80.

    pip install fonttools brotli
    python tools/fonts.py

The whole fonts are in design/fonts/. A letter that isn't in the small ones is still shown, in the phone's own font.
"""

from io import BytesIO
from pathlib import Path

from fontTools.subset import Options, Subsetter, parse_unicodes
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
WHOLE, SMALL = ROOT / "design/fonts", ROOT / "frontend/src/fonts"

# What the page and the clerk write: English, prices, arrows and marks. In src/first.ts too.
PLAIN = "U+0020-007E,U+00A0,U+00B7,U+00D7,U+039E,U+2013-2014,U+2018-2019,U+201C-201D,U+2022,U+2026,U+20BF,U+2190-2193,U+21C5"
# What a visitor may type besides: names from all over Europe and Latin America, and other money. Fetched only when one is there.
ACCENTS = "U+00A1-00B6,U+00B8-00D6,U+00D8-00FF,U+0100-017F,U+20A6,U+20AA,U+20AC,U+20B9,U+2122"
HEADLINE = "Send money by talking"


def cut(font: TTFont, to: str, letters: str = "", text: str = "", features: tuple[str, ...] = ("kern", "calt", "ccmp", "tnum")) -> None:
    options = Options()
    options.flavor = "woff2"
    options.hinting = False
    options.layout_features = list(features)
    options.name_IDs = [0, 1, 2, 3, 4, 5, 6, 13, 14]  # With the copyright and the license.
    small = Subsetter(options)
    small.populate(unicodes=parse_unicodes(letters) if letters else [], text=text)
    small.subset(font)
    for record in font["name"].names:
        # A changed font may not go by the name IBM keeps for its own.
        if record.nameID in (1, 3, 4, 6) and "Plex" in record.toUnicode():
            record.string = "CorridorMono" if record.nameID == 6 else "Corridor Mono"
    font.flavor = "woff2"
    SMALL.mkdir(parents=True, exist_ok=True)
    font.save(SMALL / to)
    print(f"{to}: {(SMALL / to).stat().st_size / 1000:.1f} kB, {len(font.getGlyphOrder())} letters")


def inter(**axes) -> TTFont:
    font = instantiateVariableFont(TTFont(WHOLE / "InterVariable.woff2"), axes)
    font.flavor = None
    font.save(made := BytesIO())  # Cut straight away, it loses track of the letters it dropped.
    return TTFont(made)


# The letters of the headline alone: they stand in the page itself, so the headline looks right from the first moment.
cut(inter(wght=500, opsz=32), "headline.woff2", text=HEADLINE, features=("kern",))
cut(inter(wght=(400, 700)), "text.woff2", letters=PLAIN)
cut(inter(wght=(400, 700)), "accents.woff2", letters=ACCENTS)
for weight in ("Regular", "Medium"):
    cut(TTFont(WHOLE / f"IBMPlexMono-{weight}.woff2"), f"mono-{weight.lower()}.woff2", letters=PLAIN, features=("ccmp",))
