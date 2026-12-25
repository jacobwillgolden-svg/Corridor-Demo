"""Makes frontend/src/moneyglobe/countries.json: the outlines of the countries the desk sends from and to.

    python tools/countries.py ne_10m_admin_0_countries_usa.geojson

The input is Natural Earth's 10m file (public domain), in its American reading of the borders:
https://github.com/nvkelso/natural-earth-vector/tree/master/geojson

The page draws each country once into a picture (frontend/src/moneyglobe/place.ts), so its outline is kept on a grid of an
eighth of a pixel there: `unit` is that in thousandths of a degree. `from` is the first point, and every ring is a text of
numbers: how far each point is east and north of the one before. frontend/src/numbers.ts says how a number is written.
"""

import json
import math
import sys
from pathlib import Path

from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = json.loads((ROOT / "frontend/src/moneyglobe/destinations.json").read_text(encoding="utf-8"))
COUNTRIES = {"USA": "United States", **{target["iso"]: name for name, target in DESTINATIONS.items()}}
FAR = {"IND": 12}  # Degrees: how far from the mainland a part still belongs on the map.
PICTURE = 1024  # Pixels to a side, as in place.ts.


def polygons(geometry):
    parts = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    return [Polygon(rings[0], rings[1:]) for rings in parts]


def bounds(parts):
    west, south, east, north = zip(*(p.bounds for p in parts))
    return min(west), min(south), max(east), max(north)


def beside(ring, middle):
    """Longitudes past 180 carry on, so Alaska stays in one piece."""
    return [((lon - middle + 540) % 360 - 180 + middle, lat) for lon, lat, *_ in ring]


def outline(iso, parts):
    main = max(parts, key=lambda p: p.area)
    middle = main.centroid.x
    parts = [Polygon(beside(p.exterior.coords, middle), [beside(h.coords, middle) for h in p.interiors]) for p in parts]
    main = max(parts, key=lambda p: p.area)
    at = main.representative_point() if not main.contains(main.centroid) else main.centroid
    limit = FAR.get(iso, 180)
    parts = [p for p in parts if math.hypot(p.centroid.x - at.x, p.centroid.y - at.y) < limit]
    narrow = math.cos(math.radians(at.y))
    west, south, east, north = bounds(parts)
    size = max((east - west) * narrow, north - south)
    fine = min(0.07, max(0.0015, size / 480))
    small = (size / 220) ** 2
    rings = []
    for part in sorted(parts, key=lambda p: -p.area):
        if part is not parts[0] and part.area < small and part.area < main.area / 3:
            continue
        drawn = part.simplify(fine, preserve_topology=True)
        holes = [h for h in drawn.interiors if Polygon(h).area > small]
        rings.append([[int(round(v * 1000)) for lon, lat in ring.coords[:-1] for v in (lon, lat)]
                      for ring in [drawn.exterior, *holes]])
    return {"at": [round(float(at.x), 3), round(float(at.y), 3)], **steps(rings)}


def as_text(number):
    """As frontend/src/numbers.ts has it."""
    value = 2 * number if number >= 0 else -2 * number - 1
    text = ""
    while value >= 62:
        value, rest = divmod(value - 62, 30)
        text += chr(35 + 62 + rest)
    return text + chr(35 + value)


def steps(polys):
    """The rings, in thousandths of a degree, as steps from one point to the next."""
    lons, lats = ([v for rings in polys for v in rings[0][k::2]] for k in (0, 1))
    unit = max(1, int(min(max(lons) - min(lons), max(lats) - min(lats)) / PICTURE / 8))
    whole = [[[math.floor(v / unit + 0.5) for v in ring] for ring in rings] for rings in polys]
    x, y = start = whole[0][0][:2]
    out = []
    for rings in whole:
        out.append([])
        for ring in rings:
            text = ""
            for lon, lat in zip(ring[::2], ring[1::2]):
                text += as_text(lon - x) + as_text(lat - y)
                x, y = lon, lat
            out[-1].append(text)
    return {"unit": unit, "from": start, "polys": out}


def main():
    world = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    shapes = {f["properties"]["ADM0_A3"]: polygons(f["geometry"]) for f in world["features"]}
    out = {"credit": "Natural Earth, public domain", "countries": {}}
    for iso in COUNTRIES:
        out["countries"][iso] = outline(iso, shapes[iso])
    path = ROOT / "frontend/src/moneyglobe/countries.json"
    path.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    numbers = sum(ord(one) < 35 + 62 for c in out["countries"].values() for p in c["polys"] for r in p for one in r)
    print(f"{len(out['countries'])} countries, {numbers // 2} points, {path.stat().st_size // 1024} KB")
    for iso, c in out["countries"].items():
        print(COUNTRIES[iso], c["at"], c["unit"], len(c["polys"]))


if __name__ == "__main__":
    main()
