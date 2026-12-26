"""The coins' marks as outlines Blender can read: tools/coins/marks.json.

    python tools/coins/marks.py <folder with btc.svg, usdc.svg and usdt.svg>

The shapes come from cryptocurrency-icons 0.18.1 (svg/white), which is in the public domain (CC0 1.0):
https://github.com/spothq/cryptocurrency-icons. They only name the coin; no partnership is meant. Each file is a white
disc with the mark cut out of it, 32 across, so the disc is left out here. The dollar is the one inside USDC's arcs.
Ether's diamond is drawn in coins.py, from the corners of the same set's eth.svg, because its sides are real slopes.
"""
import json
import re
import sys
from pathlib import Path

from fontTools.pens.recordingPen import RecordingPen
from fontTools.svgLib.path import parse_path
from shapely.geometry import Polygon


SOFT = 0.1  # corners are rounded by this much, of 32: it also takes out the set's tiny steps back and forth
FINE = 0.008  # how far a straight piece may stray from the curve


def rings(path):
    """Each closed line of an svg path, its curves cut into short straight pieces."""
    pen = RecordingPen()
    parse_path(path, pen)
    found = []
    for step, points in pen.value:
        if step == "moveTo":
            found.append([points[0]])
        elif step == "lineTo":
            found[-1].append(points[0])
        elif step == "curveTo":
            a, (b, c, d) = found[-1][-1], points
            for k in range(1, 25):
                t = k / 24
                found[-1].append(tuple((1 - t) ** 3 * p + 3 * (1 - t) ** 2 * t * q + 3 * (1 - t) * t**2 * r + t**3 * s
                                       for p, q, r, s in zip(a, b, c, d)))
        elif step not in ("closePath", "endPath"):
            raise SystemExit(f"Not ready for {step}")
    return [line for line in found if len(line) > 2]


def clean(lines):
    """The lines as one shape, holes cut out, with every corner a little round."""
    shape = Polygon()
    for line in lines:
        shape = shape.symmetric_difference(Polygon(line).buffer(0))
    shape = shape.buffer(SOFT, quad_segs=4).buffer(-2 * SOFT, quad_segs=4).buffer(SOFT, quad_segs=4).simplify(FINE)
    parts = shape.geoms if hasattr(shape, "geoms") else [shape]
    return [[[round(c, 3) for c in point] for point in ring.coords[:-1]] for part in parts for ring in (part.exterior, *part.interiors)]


folder = Path(sys.argv[1])
marks = {}
for name in ("btc", "usdc", "usdt"):
    lines = rings(re.search(r' d="([^"]+)"', (folder / f"{name}.svg").read_text())[1])[1:]  # without the disc
    marks[name] = clean(lines)
    if name == "usdc":
        marks["usd"] = clean(lines[2:])  # without the arcs
out = Path(__file__).with_name("marks.json")
out.write_text(json.dumps(marks, separators=(",", ":")) + "\n", newline="\n")
print(out.name, out.stat().st_size, "bytes", {name: [len(line) for line in lines] for name, lines in marks.items()})
