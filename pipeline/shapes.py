"""Draws what the map of the dashboard needs, small enough for a phone: web/public/map/.

valleys.json has rivers and municipal borders, beds.json the rivers in their real width; <slug>/streets.json the streets of a place;
<slug>/<level>.json the flooded land at each level where the Geological Survey drew it, with its shore apart from the line where the study
ends; and <slug>/2024.json what the satellites saw in May 2024. Run: python -m pipeline.shapes [valleys | beds | a town ...]
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import mapping, shape

from pipeline.risk import ROOT, TOWNS, flooded
from pipeline.store import PLACES
from pipeline.streets import MAIN, lines

OUT, VIEW = Path("web/public/map"), (-54.0, -30.7, -49.0, -27.8)
GREAT = ("Rio Taquari", "Rio das Antas", "Rio Caí")
LARGE = ("Rio Guaporé", "Rio Forqueta", "Rio Carreiro", "Rio da Prata", "Rio Cadeia", "Rio Tainhas", "Rio Turvo", "Rio Lajeado Grande")
NAMED = {"Rio Taquari": (-51.96, -29.70), "Rio das Antas": (-51.20, -28.86), "Rio Caí": (-51.43, -29.80), "Rio Guaporé": (-51.95, -28.95), "Rio Forqueta": (-52.14, -29.28), "Rio Carreiro": (-51.78, -28.93), "Rio da Prata": (-51.50, -28.88), "Rio Cadeia": (-50.90, -29.40)}
FINE, LEAST = 0.00003, 2e-9  # three metres, and about twenty square metres
METRE, CUT = 1 / 104_000, 300  # a degree is about that long here; no shore runs straight for this many metres
BEDS = [ROOT / "agua" / name for name in ("leitos.json", "agua.json", "nova.json")]
ASIDE = 0.1  # a wide screen shows more land at the sides than the box of a town


def write(path: Path, features: list[tuple[object, dict]], digits: int = 5) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    grid = 10.0**-digits
    rows = [{"type": "Feature", "properties": facts, "geometry": mapping(small)} for one, facts in features if not (small := shapely.set_precision(one, grid)).is_empty]
    text = json.dumps({"type": "FeatureCollection", "features": rows}, separators=(",", ":"), ensure_ascii=False)
    path.write_text(json.dumps(json.loads(text, parse_float=lambda x: round(float(x), digits)), separators=(",", ":"), ensure_ascii=False))


def land(path: Path) -> object:
    """Rings from the largest to the smallest: the outer ones add land, the holes take it, and an island in a hole comes back."""
    rings = sorted(((shapely.make_valid(shapely.Polygon(r)), shapely.is_ccw(shapely.LinearRing(r))) for r in json.loads(path.read_text())), key=lambda pair: -pair[0].area)
    whole, group, hole = shapely.Polygon(), [], False
    for ring, is_hole in [*rings, (None, None)]:
        if ring is None or (is_hole != hole and group):
            whole = shapely.difference(whole, shapely.union_all(group)) if hole else shapely.union(whole, shapely.union_all(group))
            group = []
        hole = is_hole
        group.append(ring)
    return whole


def tidy(one: object) -> object:
    parts = [p for p in shapely.get_parts(shapely.make_valid(shapely.simplify(one, FINE))) if p.geom_type == "Polygon" and p.area > LEAST]
    return shapely.MultiPolygon([shapely.Polygon(p.exterior, [h for h in p.interiors if shapely.Polygon(h).area > LEAST]) for p in parts])


def cuts(one: object) -> object:
    """The long straight sides: there the study ended, the water did not."""
    ends = [np.stack([ring[:-1], ring[1:]], axis=1) for p in shapely.get_parts(shapely.simplify(one, 1.5 * METRE)) if p.geom_type == "Polygon" for ring in (shapely.get_coordinates(r) for r in (p.exterior, *p.interiors))]
    sides = np.concatenate(ends)
    return shapely.union_all(shapely.linestrings(sides[np.hypot(*(sides[:, 1] - sides[:, 0]).T) > CUT * METRE]))


def smooth(one: object, by: float = 25 * METRE) -> object:
    """Takes the steps of the satellite's squares away, and the crumbs."""
    round_ = shapely.buffer(shapely.buffer(shapely.buffer(one, by), -2 * by), by)
    parts = [p for p in shapely.get_parts(round_) if p.area > 3e-6]
    return shapely.simplify(shapely.union_all([shapely.Polygon(p.exterior, [h for h in p.interiors if shapely.Polygon(h).area > 1e-6]) for p in parts]), FINE)


def place(name: str) -> str:
    _, _, box, _, _, folder, _ = TOWNS[name]
    slug = next(s for s, (n, *_) in PLACES.items() if n == name)
    box = (box[0] - ASIDE, box[1] - 0.02, box[2] + ASIDE, box[3] + 0.02)
    frame = shapely.box(*box)
    ways = {}
    for way in lines(box).iter_rows(named=True):
        ways.setdefault((way["name"] or "", "main" if way["kind"] in MAIN else "mid" if way["kind"] == "tertiary" else "small", way["bridge"]), []).append(way["shape"])
    write(OUT / slug / "streets.json", [(shapely.line_merge(shapely.union_all(shapely.simplify(shapes, FINE))), {"n": n, "k": k} | ({"b": 1} if b else {})) for (n, k, b), shapes in ways.items()])
    write(OUT / slug / "2024.json", [(smooth(shapely.intersection(shapely.union_all(flooded(box)), frame)), {})])
    if folder:
        below, levels = shapely.Polygon(), {}
        for path in sorted((ROOT / "manchas" / folder).glob("*.json"), key=lambda p: int(p.stem)):
            levels[path.stem] = below = shapely.union(below, land(path))
        end = shapely.buffer(shapely.union_all([cuts(one) for one in levels.values()]), 6 * METRE)
        for level, one in levels.items():
            small = tidy(one)
            line = shapely.boundary(small)
            write(OUT / slug / f"{level}.json", [(small, {}), (shapely.line_merge(shapely.difference(line, end)), {"l": "shore"}), (shapely.line_merge(shapely.intersection(line, end)), {"l": "end"})])
    return f"{slug}: " + ", ".join(f"{p.stem} {p.stat().st_size // 1000}" for p in sorted((OUT / slug).glob("*.json"))) + " kB"


def beds() -> str:
    """The great rivers as wide as they are, and the streets of Nova Palmira, which no study covers."""
    found = [e for path in BEDS for e in json.loads(path.read_text())["elements"]]
    spots = lambda line: [(p["lon"], p["lat"]) for p in line]
    whole = []
    for e in found:
        tags = e.get("tags", {})
        if "highway" in tags or not (tags.get("water") == "river" or tags.get("name", "").startswith("Rio ")):
            continue
        if e["type"] == "way" and len(e["geometry"]) > 3:
            whole.append(shapely.make_valid(shapely.Polygon(spots(e["geometry"]))))
        elif e["type"] == "relation" and "members" in e:
            sides = {role: shapely.union_all(shapely.polygonize([shapely.LineString(spots(m["geometry"])) for m in e["members"] if m.get("role") == role and "geometry" in m]).geoms) for role in ("outer", "inner")}
            whole.append(shapely.difference(sides["outer"], sides["inner"]))
    write(OUT / "beds.json", [(tidy(shapely.union_all(whole)), {})])
    ways = {}
    for e in found:
        if (kind := e.get("tags", {}).get("highway")) and e["type"] == "way":
            ways.setdefault((e["tags"].get("name", ""), "main" if kind in MAIN else "mid" if kind == "tertiary" else "small"), []).append(shapely.LineString(spots(e["geometry"])))
    write(OUT / "nova-palmira/streets.json", [(shapely.line_merge(shapely.union_all(shapely.simplify(shapes, FINE))), {"n": n, "k": k}) for (n, k), shapes in ways.items()])
    return f"beds: {(OUT / 'beds.json').stat().st_size // 1000} kB, streets of Nova Palmira {(OUT / 'nova-palmira/streets.json').stat().st_size // 1000} kB"


def valleys(borders: Path) -> str:
    frame, rivers = shapely.box(*VIEW), {}
    for way in json.loads((ROOT / "rios/rios.json").read_text())["elements"]:
        rivers.setdefault(way["tags"].get("name", ""), []).append(shapely.LineString([(p["lon"], p["lat"]) for p in way["geometry"]]))
    drawn = []
    for name, shapes in rivers.items():
        size = 1 if name in GREAT else 2 if name in LARGE else 3
        line = shapely.simplify(shapely.line_merge(shapely.union_all(shapes)), 0.00015 if size < 3 else 0.0006)
        if size < 3 or line.length > 0.12:
            drawn.append((line, {"t": "river", "n": name, "s": size}))
        if name in NAMED:
            drawn.append((shapely.Point(NAMED[name][:2]), {"t": "name", "n": name, "s": size}))
    towns = [(shape(f["geometry"]), f["properties"]) for f in json.loads(borders.read_text())["features"]]
    near = [(g, p) for g, p in towns if g.intersects(frame)]
    light = shapely.coverage_simplify([shapely.make_valid(g) for g, _ in near], 0.002)  # neighbours keep the same line between them
    edge = [(shapely.set_precision(g, 0.001), {"t": "town", "id": str(p["codarea"])}) for g, (_, p) in zip(light, near, strict=True)]
    write(OUT / "valleys.json", [*edge, *drawn], 4)
    return f"valleys: {len(edge)} towns, {len(drawn)} rivers, {(OUT / 'valleys.json').stat().st_size // 1000} kB"


def main(only: list[str]) -> None:
    jobs = {"valleys": (valleys, Path("data/places/borders-mid.geojson")), "beds": (beds,)} | {name: (place, name) for name in TOWNS}
    with ProcessPoolExecutor(6, mp_context=get_context("spawn")) as pool:
        for one in [pool.submit(*jobs[name]) for name in only or jobs]:
            print(one.result(), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
