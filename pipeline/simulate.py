"""Draws what each level of the river reaches, for the simulation of the dashboard: web/public/map/<slug>/.

<level>.json is the water at a level where the Survey drew none: the land the satellites saw under water in May 2024, filled from the lowest
ground up by the terrain. It is an estimate and carries the property `g`, so that the screen can say so. built.json has the buildings (seen
from the air, no address in them) and services.json the schools, hospitals and stations, each with the first level that touches it.
web/src/lib/drawn.json tells the screen which levels exist, and web/public/map/films.json has the great floods hour by hour.
Run: python -m pipeline.simulate [films | keep | a town ...]; `keep` leaves the water as it is drawn and redoes the rest.
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import polars as pl
import shapely
from rasterio import features
from scipy.ndimage import gaussian_filter, label, minimum_filter, zoom
from shapely.geometry import shape

from pipeline.risk import REACH, ROOT, RURAL, TOWNS, at, flooded, ground, level_at
from pipeline.shapes import METRE, OUT, smooth, tidy, write
from pipeline.store import PLACES

DRAWN = Path("web/src/lib/drawn.json")
SLUG = {name: slug for slug, (name, *_) in PLACES.items()}
BESIDE = {"Estrela": "Lajeado"}  # one gauge, one river, and a study of one bank only: both towns are shown the same water
LARGE = 400 / 104_000**2  # square metres
FINER, NEAR = 3, 200  # how many times finer than the terrain the shore is drawn; metres around the highest water where dry buildings are kept
SERVICES = {"school": "school", "kindergarten": "school", "college": "school", "university": "school", "hospital": "health", "clinic": "health", "doctors": "health", "fire_station": "fire", "police": "police"}


def reached(name: str) -> tuple[np.ndarray, object, np.ndarray, int, int]:
    """The level of the gauge at which each piece of ground gets wet, and where water was really seen."""
    if name == RURAL[0]:
        _, _, box, (east, north), flood, peak, usual = RURAL
        grid, frame = ground(box)
        beside = minimum_filter(grid, 31)
        rows, cols = np.indices(grid.shape)
        lon, lat = frame.c + (cols + 0.5) * frame.a, frame.f + (rows + 0.5) * frame.e
        level = np.where(beside < at(beside, frame, np.array([east]), np.array([north]))[0] + 8, (grid - beside) * 100 + usual, 1e5)
        return level, frame, np.hypot((lon - east) * 97.1, (lat - north) * 111.3) < REACH, flood, peak
    _, _, box, flood, peak, *_ = TOWNS[name]
    grid, frame = ground(box)
    rows, cols = np.indices(grid.shape)
    level = level_at(name, (frame.c + (cols + 0.5) * frame.a).ravel(), (frame.f + (rows + 0.5) * frame.e).ravel()).reshape(grid.shape)
    seen = features.rasterize(flooded(box), out_shape=grid.shape, transform=frame) > 0
    return np.nan_to_num(level, posinf=1e5, nan=1e5), frame, seen, flood, peak


def outlines(name: str) -> dict[int, object]:
    """From the terrain, inside what the satellites saw: a higher level never dries what a lower one wets."""
    level, frame, seen, flood, peak = reached(name)
    land = zoom(gaussian_filter(np.clip(level, -2000, 9000), 0.8), FINER, order=1)
    inside = zoom(gaussian_filter(seen.astype("float32"), 0.8), FINER, order=1) > 0.5
    small = frame * frame.scale(1 / FINER)
    beds = shapely.union_all([shape(f["geometry"]) for f in json.loads((OUT / "beds.json").read_text())["features"]])
    below, out = shapely.Polygon(), {}
    for cm in range(flood, peak + 100, 50):
        wet = inside & (land <= cm) if cm < peak or name == RURAL[0] else inside | (land <= cm)
        # Low ground that the river cannot get to stays dry.
        spots, _ = label(wet, structure=np.ones((3, 3)))
        sizes = np.bincount(spots.ravel())
        wet &= sizes[spots] > 60
        found = shapely.make_valid(shapely.union_all([shape(g) for g, v in features.shapes(wet.astype("uint8"), mask=wet, transform=small) if v]))
        parts = shapely.get_parts(shapely.union(smooth(found, 14 * METRE), below))
        near = shapely.buffer(shapely.intersection(beds, shapely.envelope(found)), 120 * METRE)
        out[cm] = below = tidy(shapely.union_all([p for p in parts if p.geom_type == "Polygon" and (p.area > 1.5e-5 or p.intersects(near))]))
    return out


def beside(name: str) -> object:
    """The land of a town, where the estimate stands in for the side that has no study."""
    code = TOWNS[name][1]
    return shapely.make_valid(next(shape(f["geometry"]) for f in json.loads(Path("data/places/borders-mid.geojson").read_text())["features"] if f["properties"]["codarea"] == code))


def polygons(path: Path) -> object:
    return shapely.make_valid(shapely.union_all([shapely.make_valid(shape(f["geometry"])) for f in json.loads(path.read_text())["features"] if f["geometry"]["type"].endswith("Polygon")]))


def town(name: str, again: bool = True) -> tuple[str, dict]:
    slug, shared = SLUG[name], next((other for other, one in BESIDE.items() if one == name), None)
    folder, box = OUT / slug, RURAL[2] if name == RURAL[0] else TOWNS[name][2]
    guess = name == RURAL[0] or TOWNS[name][5] is None
    if not again:
        shapes = {int(p.stem): polygons(p) for p in folder.glob("*.json") if p.stem.isdigit() and p.stem != "2024"}
    elif guess:
        shapes = outlines(name)
        for cm, one in shapes.items():
            write(folder / f"{cm}.json", [(one, {"g": 1}), (shapely.boundary(one), {"l": "guess"})])
    else:
        shapes = {int(p.stem): polygons(p) for p in folder.glob("*.json") if p.stem.isdigit() and p.stem != "2024"}
        if shared:
            bank, levels = beside(shared), outlines(shared)
            for cm in shapes:
                more = shapely.difference(shapely.intersection(levels[min(levels, key=lambda k: (k < cm, abs(k - cm)))], bank), shapely.buffer(shapes[cm], 5 * METRE))
                more = tidy(shapely.make_valid(more))
                rows = [(shape(f["geometry"]), f["properties"]) for f in json.loads((folder / f"{cm}.json").read_text())["features"] if "g" not in f["properties"] and f["properties"].get("l") != "guess"]
                # Where the estimate goes on from the study there is no end of the water to draw.
                joined, edge = shapely.buffer(more, 60 * METRE), shapely.difference(shapely.boundary(more), shapely.buffer(shapes[cm], 30 * METRE))
                rows = [(shapely.difference(g, joined) if facts.get("l") == "end" else g, facts) for g, facts in rows]
                write(folder / f"{cm}.json", [*rows, (more, {"g": 1}), (edge, {"l": "guess"})])
                shapes[cm] = shapely.union_all([shapes[cm], more])
    levels = sorted(shapes)
    trees = {cm: shapely.STRtree(shapely.get_parts(shapes[cm])) for cm in levels}
    near = shapely.buffer(shapes[levels[-1]], NEAR * METRE)
    shapely.prepare(near)

    def first(things: np.ndarray) -> np.ndarray:
        """The first level whose water touches each thing; 0 for those that stay dry."""
        out = np.zeros(len(things), int)
        for cm in reversed(levels):
            out[np.unique(trees[cm].query(things, predicate="intersects")[0])] = cm
        return out

    built = [shape(json.loads(line)["geometry"]) for line in (ROOT / "casas/perto.jsonl").open()]
    built = np.array([b for b in built if b.geom_type == "Polygon" and b.area > 2.5e-9])  # under 25 square metres it is a shed
    built = built[shapely.intersects(near, shapely.centroid(built))]
    # A long roof that the water only touches at a corner is not under water: the large ones wait until it gets to their middle.
    level = first(np.where(shapely.area(built) > LARGE, shapely.centroid(built), built))
    # Buildings of one level travel together: the file is a third of the size.
    corners = lambda b: [[[round(x, 6), round(y, 6)] for x, y in b.exterior.coords]]
    groups = [{"type": "Feature", "properties": {"l": int(cm)}, "geometry": {"type": "MultiPolygon", "coordinates": [corners(b) for b in built[level == cm]]}} for cm in np.unique(level)]
    (folder / "built.json").write_text(json.dumps({"type": "FeatureCollection", "features": groups}, separators=(",", ":")))
    spots = []
    for e in json.loads((ROOT / "lugares/lugares.json").read_text())["elements"]:
        lon, lat = (e["lon"], e["lat"]) if "lon" in e else (e["center"]["lon"], e["center"]["lat"])
        if box[0] < lon < box[2] and box[1] < lat < box[3] and e["tags"].get("name"):
            spots.append((shapely.Point(lon, lat), {"n": e["tags"]["name"], "k": SERVICES[e["tags"]["amenity"]]}))
    marks = first(shapely.buffer([s for s, _ in spots], 15 * METRE)) if spots else []
    write(folder / "services.json", [(s, facts | {"l": int(cm)}) for (s, facts), cm in zip(spots, marks) if cm or shapely.intersects(near, s)])
    size = sum(p.stat().st_size for p in folder.glob("*.json")) // 1000
    wet = shapely.area(shapes[levels[-1]]) * 97.1 * 111.3
    print(f"{slug}: {len(levels)} levels, {len(built)} buildings of which {(level > 0).sum()} get wet, {len(spots)} services of which {sum(m > 0 for m in marks)}, {wet:.1f} km2 at the top, {size} kB", flush=True)
    return slug, {"from": slug, "levels": levels, "guess": guess}


def films() -> None:
    """Every flood of the exam, hour by hour, with what had been said twelve hours before."""
    table = pl.read_csv("reports/metrics/films.csv", try_parse_dates=True).sort("town", "flood", "at")
    rows = []
    for (name, start), one in table.group_by(["town", "flood"], maintain_order=True):
        last = max(i for i, r in enumerate(one.iter_rows(named=True)) if r["came_cm"] is not None or r["high_12h_before_cm"] is not None)
        one = one.head(last + 1)
        came, middle, high = ([None if v is None else round(v) for v in one[column].fill_nan(None)] for column in ("came_cm", "middle_12h_before_cm", "high_12h_before_cm"))
        rows.append({"slug": SLUG[name], "flood": str(start), "from": f"{one['at'][0].isoformat()}-03:00", "came": came, "middle": middle, "high": high})
    (OUT / "films.json").write_text(json.dumps(rows, separators=(",", ":")))
    print(f"{len(rows)} films, {(OUT / 'films.json').stat().st_size // 1000} kB")


def main(only: list[str]) -> None:
    if not only or "films" in only:
        films()
    names = [n for n in (*TOWNS, RURAL[0]) if n not in BESIDE and (SLUG[n] in only or not set(only) - {"keep"})]
    if not names:
        return
    with ProcessPoolExecutor(6, mp_context=get_context("spawn")) as pool:
        found = dict(pool.map(town, names, [("keep" not in only)] * len(names)))
    found |= {SLUG[name]: found[SLUG[other]] | {"guess": True} for one, other in BESIDE.items() if SLUG[other] in found for name in (one, other)}
    known = json.loads(DRAWN.read_text()) if DRAWN.exists() else {}
    DRAWN.write_text(json.dumps(known | found, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
