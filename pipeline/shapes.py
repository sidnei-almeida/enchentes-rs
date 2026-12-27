"""Draws what the map of the dashboard needs, small enough for a phone: web/public/map/.

state.json has the state, its towns, lagoons and rivers, beds.json the rivers in their real width; <slug>/streets.json the streets of a place;
<slug>/<level>.json the flooded land at each level where the Geological Survey drew it, with its shore apart from the line where the study
ends; and <slug>/2024.json what the satellites saw in May 2024. Run: python -m pipeline.shapes [state | beds | a town ...]
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import mapping, shape

from pipeline.around import SPOTS, water_of
from pipeline.risk import ROOT, TOWNS, flooded
from pipeline.store import PLACES
from pipeline.streets import MAIN, lines

OUT = Path("web/public/map")
LEVELS = ROOT / "levels"  # the outlines from which pipeline/depth.py makes the picture of each place; the screen gets those of the picture
GREAT = ("Rio Taquari", "Rio das Antas", "Rio Caí", "Rio Uruguai", "Rio Jacuí", "Rio Ibicuí", "Rio dos Sinos", "Rio Pelotas")
SAME = {"Río Uruguay": "Rio Uruguai", "Rio Uruguai / Río Uruguay": "Rio Uruguai", "Río Uruguay / Rio Uruguai": "Rio Uruguai", "Río Cuareim / Rio Quaraí": "Rio Quaraí", "Rio Icamaquá": "Rio Icamaquã"}
FINE, LEAST = 0.00003, 2e-9  # three metres, and about twenty square metres
METRE, CUT = 1 / 104_000, 300  # a degree is about that long here; no shore runs straight for this many metres
SQUARE = 0.025
BEDS = [ROOT / "agua" / name for name in ("leitos.json", "agua.json", "nova.json")]
ASIDE, UPDOWN = 0.1, 0.07  # a wide screen shows more land around than the box of a town


def packed(one: dict, grid: float) -> list:
    """A shape as whole numbers, each point as the step from the one before: a third of the size, and web/src/lib/packed.ts opens it."""
    x = y = 0

    def pack(part: list) -> list:
        nonlocal x, y
        if part and isinstance(part[0], (int, float)):
            part = [part]
        if not isinstance(part[0][0], (int, float)):
            return [pack(p) for p in part]
        out = []
        for lon, lat in part[:-1] if one["type"].endswith("Polygon") else part:
            east, north = round(lon / grid), round(lat / grid)
            out += [east - x, north - y]
            x, y = east, north
        return out

    return pack(one["coordinates"])


def write(path: Path, features: list[tuple[object, dict]], digits: int = 5, small: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    grid = 10.0**-digits
    rows = [{"type": "Feature", "properties": facts, "geometry": mapping(snapped)} for one, facts in features if not (snapped := shapely.set_precision(one, grid)).is_empty]
    if small:
        path.write_text(json.dumps({"grid": digits, "packed": [[row["properties"], row["geometry"]["type"], packed(row["geometry"], grid)] for row in rows]}, separators=(",", ":"), ensure_ascii=False))
        return
    text = json.dumps({"type": "FeatureCollection", "features": rows}, separators=(",", ":"), ensure_ascii=False)
    path.write_text(json.dumps(json.loads(text, parse_float=lambda x: round(float(x), digits)), separators=(",", ":"), ensure_ascii=False))


def houses(path: Path, built: np.ndarray, level: np.ndarray) -> None:
    """Buildings of one level travel together. A roof has few corners seen from here: a metre more or less is not visible."""
    built = [shapely.Polygon(b.exterior) for b in shapely.simplify(built, 0.000008)]
    rows = [[{"l": int(cm)}, "MultiPolygon", packed(shapely.geometry.mapping(shapely.MultiPolygon([b for b, one in zip(built, level) if one == cm])), 1e-5)] for cm in np.unique(level)]
    path.write_text(json.dumps({"grid": 5, "packed": rows}, separators=(",", ":")))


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
    box = (box[0] - ASIDE, box[1] - UPDOWN, box[2] + ASIDE, box[3] + UPDOWN)
    frame = shapely.box(*box)
    ways = {}
    for way in lines(box).iter_rows(named=True):
        ways.setdefault((way["name"] or "", "main" if way["kind"] in MAIN else "mid" if way["kind"] == "tertiary" else "small", way["bridge"]), []).append(way["shape"])
    write(OUT / slug / "streets.json", [(shapely.line_merge(shapely.union_all(shapely.simplify(shapes, FINE))), {"n": n, "k": k} | ({"b": 1} if b else {})) for (n, k, b), shapes in ways.items()], small=True)
    seen = smooth(shapely.intersection(shapely.union_all(flooded(box)), frame))
    write(OUT / slug / "2024.json", [(seen, {}), (shapely.boundary(seen), {"l": "shore"})], small=True)
    if folder:
        below, levels = shapely.Polygon(), {}
        for path in sorted((ROOT / "manchas" / folder).glob("*.json"), key=lambda p: int(p.stem)):
            levels[path.stem] = below = shapely.union(below, land(path))
        end = shapely.buffer(shapely.union_all([cuts(one) for one in levels.values()]), 6 * METRE)
        for level, one in levels.items():
            small = tidy(one)
            line = shapely.boundary(small)
            write(LEVELS / slug / f"{level}.json", [(small, {}), (shapely.line_merge(shapely.difference(line, end)), {"l": "shore"}), (shapely.line_merge(shapely.intersection(line, end)), {"l": "end"})])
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
    for slug in SPOTS:
        lines_, areas = water_of(slug)
        whole += [a for a in areas if any(a.intersects(one) for one in lines_)]
    # In small squares: a polygon of a hundred kilometres is cut wrong by the engine of the map now and then, and water crosses the land.
    water = tidy(shapely.union_all(whole))
    west, south, east, north = water.bounds
    squares = [shapely.box(x, y, x + SQUARE, y + SQUARE) for x in np.arange(west, east, SQUARE) for y in np.arange(south, north, SQUARE)]
    parts = [p for one in shapely.intersection(water, squares) for p in shapely.get_parts(one) if p.geom_type == "Polygon"]
    write(OUT / "beds.json", [(p, {}) for p in parts])
    ways = {}
    for e in found:
        if (kind := e.get("tags", {}).get("highway")) and e["type"] == "way":
            ways.setdefault((e["tags"].get("name", ""), "main" if kind in MAIN else "mid" if kind == "tertiary" else "small"), []).append(shapely.LineString(spots(e["geometry"])))
    write(OUT / "nova-palmira/streets.json", [(shapely.line_merge(shapely.union_all(shapely.simplify(shapes, FINE))), {"n": n, "k": k}) for (n, k), shapes in ways.items()], small=True)
    return f"beds: {(OUT / 'beds.json').stat().st_size // 1000} kB, streets of Nova Palmira {(OUT / 'nova-palmira/streets.json').stat().st_size // 1000} kB"


def state(borders: Path) -> str:
    """The state, its towns, its lagoons and every river with a name that is long enough to be seen."""
    everything = [(shapely.make_valid(shape(f["geometry"])), f["properties"]) for f in json.loads(borders.read_text())["features"]]
    light = shapely.coverage_simplify([g for g, _ in everything], 0.004)  # neighbours keep the same line between them
    whole = shapely.union_all(light)
    inside = shapely.buffer(shapely.simplify(whole, 0.02), 0.03)
    water = []
    for e in json.loads((ROOT / "estado/lagoas.json").read_text())["elements"]:
        lines_ = [m["geometry"] for m in e.get("members", []) if m.get("role") != "inner" and "geometry" in m] or ([e["geometry"]] if "geometry" in e else [])
        full = shapely.union_all(shapely.polygonize([shapely.LineString([(p["lon"], p["lat"]) for p in line]) for line in lines_]).geoms)
        water.append(shapely.simplify(shapely.difference(full, whole) if full.area > 0.4 else full, 0.0015))
    rivers: dict = {}
    for way in json.loads((ROOT / "estado/rios.json").read_text())["elements"]:
        name = SAME.get(way["tags"]["name"], way["tags"]["name"])
        rivers.setdefault(name, []).append(shapely.LineString([(p["lon"], p["lat"]) for p in way["geometry"]]))
    drawn = []
    close = shapely.union_all([shapely.box(s["lon"] - 0.14, s["lat"] - 0.11, s["lon"] + 0.14, s["lat"] + 0.11) for s in SPOTS.values()])
    for name, shapes in rivers.items():
        for line in _apart(shapely.intersection(shapely.union_all(shapes), inside)):
            size = 1 if name in GREAT and line.length > 0.5 else 2 if line.length > 0.9 and not name.startswith("Arroio") else 3
            if size < 3 or line.length > 0.22:
                full = shapely.line_merge(line)
                # Next to the towns seen street by street the line keeps its bends.
                parts = [shapely.simplify(shapely.difference(full, close), 0.0008 if size < 3 else 0.002), shapely.simplify(shapely.intersection(full, close), FINE)]
                drawn.append((shapely.line_merge(shapely.union_all(parts)), {"t": "river", "n": name, "s": size}))
    rows = [(whole, {"t": "state"}), *((g, {"t": "town"}) for g in light), *((g, {"t": "lake"}) for g in water if g.area > 1e-3), *drawn]
    write(OUT / "state.json", rows, 4)
    return f"state: {len(light)} towns, {len(water)} lakes, {len(drawn)} rivers, {(OUT / 'state.json').stat().st_size // 1000} kB"


def _apart(line: object) -> list:
    """Rivers of one name that are far from each other are not the same river."""
    parts = [p for p in shapely.get_parts(line) if p.geom_type == "LineString"]
    groups = shapely.get_parts(shapely.union_all(shapely.buffer(parts, 0.03))) if parts else []
    return [shapely.union_all([p for p in parts if g.intersects(p)]) for g in groups]


def main(only: list[str]) -> None:
    jobs = {"state": (state, Path("data/places/borders-mid.geojson")), "beds": (beds,)} | {name: (place, name) for name in TOWNS}
    with ProcessPoolExecutor(6, mp_context=get_context("spawn")) as pool:
        for one in [pool.submit(*jobs[name]) for name in only or jobs]:
            print(one.result(), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
