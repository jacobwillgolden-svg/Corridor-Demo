"""Makes frontend/src/moneyglobe/countries.json: the outlines of the countries the desk sends from and to.

    python tools/countries.py ne_10m_admin_0_countries_usa.geojson

The input is Natural Earth's 10m file (public domain), in its American reading of the borders:
https://github.com/nvkelso/natural-earth-vector/tree/master/geojson

Every ring is a flat list of longitudes and latitudes in thousandths of a degree.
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
    west, south, east, north = main.bounds
    return {
        "name": COUNTRIES[iso],
        "at": [round(float(at.x), 3), round(float(at.y), 3)],
        "size": round(float(max((east - west) * narrow, north - south)), 2),
        "polys": rings,
    }


def main():
    world = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    shapes = {f["properties"]["ADM0_A3"]: polygons(f["geometry"]) for f in world["features"]}
    out = {"credit": "Natural Earth, public domain", "countries": {}}
    for iso in COUNTRIES:
        out["countries"][iso] = outline(iso, shapes[iso])
    path = ROOT / "frontend/src/moneyglobe/countries.json"
    path.write_text(json.dumps(out, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    points = sum(len(r) // 2 for c in out["countries"].values() for p in c["polys"] for r in p)
    print(f"{len(out['countries'])} countries, {points} points, {path.stat().st_size // 1024} KB")
    for iso, c in out["countries"].items():
        print(iso, c["at"], c["size"], len(c["polys"]))


if __name__ == "__main__":
    main()
