"""Water for the places that no study covers: which land the river gets to at each level, from the terrain alone.

Each piece of ground is compared with the surface of the river beside it (bare-earth terrain ANADEM, UFRGS and ANA). Two facts hold it: the
first buildings of the town get wet at the official flood level, and from the great flood on the terrain is taken as it is. Water has to be
joined to the river. It is an estimate, and every file says so (`g`, `guess`). `exam` measures how far it is from what the satellites saw
in May 2024 and from the outlines the Geological Survey drew in three towns: reports/metrics/plain.csv.
Reads what pipeline.around gathered. Writes web/public/map/<slug>/, web/public/map/limits.json and web/src/lib/drawn.json.
Run: python -m pipeline.plain [exam | limits | a place ...]
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import polars as pl
import rasterio
import shapely
from PIL import Image
from rasterio import features
from rasterio.transform import from_bounds
from scipy.ndimage import (
    binary_dilation,
    binary_opening,
    distance_transform_edt,
    gaussian_filter,
    label,
    percentile_filter,
    zoom,
)
from shapely.geometry import shape

from pipeline import radar
from pipeline.around import BEYOND, NAMED, SPOTS, box_of, elements, water_of, wide_box_of
from pipeline.risk import ROOT, TOWNS, flooded
from pipeline.shapes import FINE, LEVELS, METRE, OUT, houses, land, smooth, tidy, write
from pipeline.store import PLACES
from pipeline.streets import MAIN, STREETS

DRAWN = Path("web/src/lib/drawn.json")
FINER, NEAR, LARGE = 3, 150, 400 / 104_000**2  # times finer than the terrain; metres around the water where dry buildings are kept; square metres
FIRST, ROOM = 10, 200  # buildings that are wet at the official flood level; cm over it from where the terrain is taken as it is
BEND = 1.5  # over the flood level the water spreads fast at first; tried against the outlines of the Survey, it errs to the side of more
CLOSE = 12  # buildings within about 200 m that make a town
DAMMED, FALL = ("bom-retiro-do-sul", "porto-mariante"), 0.15  # below the lock of Bom Retiro; metres of fall per kilometre
PAST = 250  # cm drawn over the highest flood on record: rivers break records
LOWER = (100, 50)  # cm under the flood level: the first low ground is already wet there, and the screen has to know which
STEP, MANY = 50, 12  # cm between levels, and how many levels at most before they are twice as far apart
SERVICES = {"school": "school", "kindergarten": "school", "college": "school", "university": "school", "hospital": "health", "clinic": "health", "doctors": "health", "fire_station": "fire", "police": "police"}
PEAK_2024 = {"mucum": 2600, "encantado": 2314, "lajeado": 3367, "sao-sebastiao-do-cai": 1751, "montenegro": 1002, "porto-alegre": 537}  # where our own record stops short of it
ALL = np.ones((3, 3))
AS_IS = ("porto-alegre", "taquari")  # tried with each flood left out, the pictures lost real water there and drew the rest no better
WHOLE = 0.6  # of the way to the end of what is worked out, up to where the flood is drawn as it is


def buildings(slug: str) -> np.ndarray:
    parts = [pl.read_parquet(p) for p in (*ROOT.glob(f"casas/vida/{slug}.parquet"), *ROOT.glob(f"casas/parte/{slug}-*.parquet"))]
    parts = [p.filter(pl.col("sure").fill_null(1) >= 0.7) if "sure" in p.columns else p for p in parts]
    whole = shapely.get_parts(shapely.make_valid(shapely.from_wkb(np.concatenate([p["wkb"].to_numpy() for p in parts]))))
    return whole[(shapely.get_type_id(whole) == 3) & (shapely.area(whole) > 2.5e-9)]  # under 25 square metres it is a shed


def cells(points: np.ndarray, frame: rasterio.Affine, size: tuple) -> tuple[np.ndarray, np.ndarray]:
    row, col = (shapely.get_y(points) - frame.f) / frame.e, (shapely.get_x(points) - frame.c) / frame.a
    return row.astype(int).clip(0, size[0] - 1), col.astype(int).clip(0, size[1] - 1)


def joined(wet: np.ndarray, river: np.ndarray) -> np.ndarray:
    """Low ground that the river cannot get to stays dry."""
    spots, _ = label(wet | river, structure=ALL)
    good = np.zeros(spots.max() + 1, bool)
    good[np.unique(spots[river])] = True
    good[0] = False
    return good[spots]


def last(slug: str) -> int:
    """The highest flood known there."""
    return max(PEAK_2024.get(slug, 0), round(SPOTS[slug]["top"]))


def reached(slug: str, centres: np.ndarray, without: str | None = None) -> tuple[np.ndarray, np.ndarray, rasterio.Affine, np.ndarray]:
    """The level of the gauge at which each piece of ground gets wet, the river itself, and what the terrain alone would say.
    `without` leaves out what was seen in a flood, given by one of its days, or in all of them ("all")."""
    spot = SPOTS[slug]
    with rasterio.open(ROOT / f"anadem/wide/{slug}.tif") as source:
        grid, frame = source.read(1), source.transform
    grid = np.where(np.isnan(grid), 1e4, grid)
    own, beds, others = streams(slug)
    line = features.rasterize([shapely.buffer(one, 0.0002) for one in own], out_shape=grid.shape, transform=frame, all_touched=True) > 0
    wide = [b for b in beds if any(b.intersects(one) for one in own)]
    river = line | (features.rasterize(wide, out_shape=grid.shape, transform=frame) > 0 if wide else False)
    surface = percentile_filter(grid, 10, size=9)
    row, col = distance_transform_edt(~line, return_distances=False, return_indices=True)
    base = gaussian_filter(surface[row, col], 12)
    if slug in DAMMED:
        # Above the lock the river stands on a step that a flood drowns: from the gauge up, only the fall of the river itself counts.
        here = cells(np.array([shapely.Point(spot["lon"], spot["lat"])]), frame, grid.shape)
        rows, cols = np.indices(grid.shape)
        base = np.minimum(base, base[here] + FALL * np.hypot((rows - here[0]) * 0.0309, (cols - here[1]) * 0.0269))
    raw = (grid - base) * 100 + spot["usual"]
    # In town: where buildings stand close together. There the terrain is held to the official flood level, and nowhere else.
    at, count = cells(centres, frame, grid.shape), np.zeros(grid.shape, "float32")
    np.add.at(count, at, 1)
    town = gaussian_filter(count, 5) * 2 * np.pi * 25
    flood, high = spot["flood"], max(last(slug), spot["flood"] + ROOM)
    town = town > CLOSE
    wet = np.sort(raw[at][town[at] & joined(raw <= high, river)[at]])
    first = wet[FIRST] if len(wet) > FIRST else flood
    held = raw
    if first < flood:
        held = np.where(raw <= first, raw + flood - first, np.where(raw < high, flood + ((raw - first) / (high - first)) ** BEND * (high - flood), raw))
    part = gaussian_filter(binary_dilation(town, ALL, 4).astype("float32"), 1.5)
    plain = raw + part * (held - raw)
    seen = [one for one in radar.scenes(slug) if without != "all" and slug not in AS_IS and (without is None or not near(one[0], without))]
    closing = ends(slug, river | (features.rasterize([shapely.buffer(one, 0.0002) for one in others], out_shape=grid.shape, transform=frame) > 0 if others else False), frame, levels(slug))
    level = radar.learn(plain, seen, part > 0, last(slug) if slug in EAST else None) + closing
    return level, river, frame, plain + closing


def streams(slug: str) -> tuple[list, list, list]:
    """The line of the river of the gauge, the water drawn in its width, and the other rivers, as far as the water is worked out."""
    near, beds = water_of(slug)
    frame = shapely.box(*wide_box_of(slug))
    named = NAMED.get(SPOTS[slug]["river"], (SPOTS[slug]["river"].replace("Rio ", "").lower(),))
    state = [(f["properties"].get("n", "").lower(), shape(f["geometry"])) for f in json.loads((OUT / "state.json").read_text())["features"] if f["properties"]["t"] == "river"]
    here = [(name, part) for name, one in state for part in shapely.get_parts(shapely.intersection(one, frame)) if part.length > 0]
    own = near + [one for name, one in here if any(n in name for n in named)]
    beds = beds + [b for f in json.loads((OUT / "beds.json").read_text())["features"] if (b := shape(f["geometry"])).intersects(frame)]
    others = [one for name, one in here if not any(n in name for n in named)] + [shapely.LineString([(p["lon"], p["lat"]) for p in e["geometry"]]) for e in elements(slug) if e["type"] == "way" and e.get("tags", {}).get("waterway") == "river" and len(e["geometry"]) > 1]
    return own, beds, others


def share_out(slug: str, size: tuple, frame: rasterio.Affine) -> np.ndarray:
    """How far each piece of ground is from the gauge, as a share of the way to the end of what is worked out."""
    rows, cols = np.indices(size)
    return np.hypot((frame.c + (cols + 0.5) * frame.a - SPOTS[slug]["lon"]) / (BEYOND[0] - 0.006), (frame.f + (rows + 0.5) * frame.e - SPOTS[slug]["lat"]) / (BEYOND[1] - 0.006))


def ends(slug: str, rivers: np.ndarray, frame: rasterio.Affine, cms: list[int]) -> np.ndarray:
    """How much more the river has to rise to wet a piece of ground, towards the end of what is worked out. The flood does not stop on a line:
    past the town it goes down along the terrain, the land far from the river first, until it is all inside the bed."""
    t = np.clip((share_out(slug, rivers.shape, frame) - WHOLE) / (1 - WHOLE), 0, 1)
    away = distance_transform_edt(~rivers) * 0.029
    return (cms[-1] - cms[0] + 300) * t**1.4 * (0.75 + away / 0.9)


def wetted(level: np.ndarray, plain: np.ndarray, cm: float, river: np.ndarray) -> np.ndarray:
    """The land under water at a level. The way of the water from the river is that of the terrain: a road that the radar saw dry, or a town
    where it is blind, does not cut off what is behind."""
    return joined((level <= cm) | (plain <= cm), river) & ((level <= cm) | river)


def levels(slug: str) -> list[int]:
    flood = round(SPOTS[slug]["flood"])
    top = max(last(slug), flood + ROOM) + PAST
    step = STEP if (top - flood) / STEP <= MANY else STEP * 2
    return [flood + i * step for i in range(int(np.ceil((top - flood) / step)) + 1)]


def exam(slug: str) -> list[dict]:
    """Shared land over land of either: 1 is the same water. The river itself counts in both."""
    built = shapely.centroid(buildings(slug))
    level, river, frame, plain = reached(slug, built)
    rows, size = [], level.shape
    core = share_out(slug, size, frame) <= WHOLE  # past it the flood goes back into its bed on purpose
    alike = lambda a, b: round(float((a & b & core).sum() / ((a | b) & core).sum()), 3)
    seen, peak = flooded(box_of(slug)), last(slug)
    if seen and slug in EAST:
        water = joined(features.rasterize(seen, out_shape=size, transform=frame) > 0, river)
        rows.append({"place": slug, "against": "satellites of May 2024", "level": peak, "alike": alike(wetted(level, plain, peak, river), water)})
    if (name := next((n for s, (n, *_) in PLACES.items() if s == slug), None)) and name in TOWNS and TOWNS[name][5]:
        for path in sorted((ROOT / "manchas" / TOWNS[name][5]).glob("*.json"), key=lambda p: int(p.stem)):
            drawn, cm = land(path), int(path.stem)
            if cm % 100 == 0 and cm >= SPOTS[slug]["flood"]:
                inside = features.rasterize([shapely.buffer(shapely.envelope(drawn), -0.003)], out_shape=size, transform=frame) > 0
                a, b = wetted(level, plain, cm, river) & inside, (features.rasterize([drawn], out_shape=size, transform=frame) > 0) & inside
                at = cells(built, frame, size)
                rows.append({"place": slug, "against": "outline of the Survey", "level": cm, "alike": alike(a, b), "buildings": int(a[at].sum()), "buildings_there": int(b[at].sum())})
    return rows


def near(one: str, other: str) -> bool:
    """Two days of the same flood."""
    return abs((date.fromisoformat(one) - date.fromisoformat(other)).days) <= radar.APART


def exam_radar(slug: str) -> list[dict]:
    """Each flood that was seen from above, against the water drawn without that flood: how much is the same land, how many times too large,
    and the share of the real water that is drawn."""
    built, rows = shapely.centroid(buildings(slug)), []
    _, river, frame, plain = reached(slug, built, "all")
    seen = radar.scenes(slug)
    at, count = cells(built, frame, plain.shape), np.zeros(plain.shape, "float32")
    np.add.at(count, at, 1)
    town = binary_dilation(gaussian_filter(count, 5) * 2 * np.pi * 25 > CLOSE, ALL, 4)
    spot = 0.0309 * 0.0269
    same = lambda a, b: round(float((a & b).sum() / max(1, (a | b).sum())), 3)
    for day, cm, _, water, dark in seen:
        core = share_out(slug, plain.shape, frame) <= WHOLE
        see = ~dark & ~town & ~river & core
        if see.sum() < 0.07 * core.sum() or (water & see).sum() * spot < 0.3 or all(near(day, one[0]) for one in seen):
            continue
        level = reached(slug, built, day)[0]
        old, new, real = joined(plain <= cm, river) & see, wetted(level, plain, cm, river) & see, water & see
        rows.append({"place": slug, "day": day, "level": cm, "km2_seen": round(real.sum() * spot, 1), "km2_before": round(old.sum() * spot, 1), "km2": round(new.sum() * spot, 1), "alike_before": same(old, real), "alike": same(new, real),
                     "times_before": round(float(old.sum() / max(1, real.sum())), 2), "times": round(float(new.sum() / max(1, real.sum())), 2), "got_before": round(float((old & real).sum() / real.sum()), 3), "got": round(float((new & real).sum() / real.sum()), 3), "days": len(seen)})
    return rows


def place(slug: str) -> tuple[str, dict]:
    folder = OUT / slug
    built = buildings(slug)
    level, river, frame, plain = reached(slug, shapely.centroid(built))
    finer = lambda one: zoom(gaussian_filter(np.clip(one, -3000, 9000), 0.8), FINER, order=1)
    fine, bare, small = finer(level), finer(plain), frame * frame.scale(1 / FINER)
    if (floods := radar.floods(one[0] for one in radar.scenes(slug))) >= radar.ENOUGH:
        level, way = radar.ditches(level, river, levels(slug))
        fine = np.minimum(finer(level), np.kron(way, np.ones((FINER, FINER), "float32")))
    wide = np.kron(river, np.ones((FINER, FINER), bool))
    below, shapes = shapely.Polygon(), {}
    for old in (LEVELS / slug).glob("*.json"):
        old.unlink()
    lower = [levels(slug)[0] - less for less in LOWER]
    for cm in lower + levels(slug):
        wet = wetted(fine, bare, cm, wide)
        found = shapely.make_valid(shapely.union_all([shape(g) for g, v in features.shapes(wet.astype("uint8"), mask=wet, transform=small) if v]))
        below = tidy(shapely.union(smooth(found, 14 * METRE), below))
        if cm >= levels(slug)[0]:  # the counts begin at the flood level
            shapes[cm] = below
        write(LEVELS / slug / f"{cm}.json", [(shapely.simplify(below, 6 * METRE), {"g": 1})])
    trees = {cm: shapely.STRtree(shapely.get_parts(one)) for cm, one in shapes.items()}

    def first(things: np.ndarray) -> np.ndarray:
        out = np.zeros(len(things), int)
        for cm in reversed(shapes):
            out[np.unique(trees[cm].query(things, predicate="intersects")[0])] = cm
        return out

    near = shapely.STRtree(shapely.get_parts(shapely.buffer(below, NEAR * METRE)))
    built = built[np.unique(near.query(shapely.centroid(built), predicate="intersects")[0])]
    wet = first(np.where(shapely.area(built) > LARGE, shapely.centroid(built), built))
    # A roof has few corners seen from here: half a metre more or less is not visible, and the file is a phone's to carry.
    built = shapely.simplify(built, 0.000008)
    houses(folder / "built.json", built, wet)
    ways, spots = {}, []
    for e in elements(slug):
        tags = e.get("tags", {})
        if (kind := tags.get("highway", "").removesuffix("_link")) in STREETS and e["type"] == "way":
            ways.setdefault((tags.get("name", ""), "main" if kind in MAIN else "mid" if kind == "tertiary" else "small"), []).append(shapely.LineString([(p["lon"], p["lat"]) for p in e["geometry"]]))
        elif tags.get("amenity") in SERVICES and tags.get("name"):
            b = e.get("bounds")
            spots.append((shapely.Point((b["minlon"] + b["maxlon"]) / 2, (b["minlat"] + b["maxlat"]) / 2) if b else shapely.Point(e["lon"], e["lat"]), {"n": tags["name"], "k": SERVICES[tags["amenity"]]}))
    write(folder / "streets.json", [(shapely.line_merge(shapely.union_all(shapely.simplify(lines, FINE))), {"n": n, "k": k}) for (n, k), lines in ways.items()], small=True)
    marks = first(shapely.buffer([s for s, _ in spots], 15 * METRE)) if spots else np.zeros(0, int)
    write(folder / "services.json", [(s, facts | {"l": int(cm)}) for (s, facts), cm in zip(spots, marks)])
    print(f"{slug}: {len(shapes)} levels, {int((wet > 0).sum())} buildings reached, {sum(p.stat().st_size for p in folder.glob('*.json')) // 1000} kB", flush=True)
    return slug, {"from": slug, "levels": list(shapes), "lower": lower, "guess": True, "seen": floods if floods >= radar.ENOUGH and slug not in AS_IS else 0, "may": slug in EAST}


def as_drawn(slug: str) -> list:
    """The highest water of a place as the screen draws it, from the picture of pipeline/depth.py."""
    red = np.asarray(Image.open(OUT / slug / "depth.webp").convert("RGB"))[..., 0]
    wet = binary_opening(red <= 250, structure=ALL)
    return [shapely.make_valid(shapely.simplify(shape(g), 25 * METRE)) for g, _ in features.shapes(wet.astype("uint8"), mask=wet, transform=from_bounds(*wide_box_of(slug), red.shape[1], red.shape[0]))]


def limits() -> None:
    """The municipality of each place, and the piece of the map that stays in the light with it: all of its water too.
    Run it after pipeline/depth.py.
    Where a river is the border its banks already show it, and the official line would only cut the water."""
    rows, beds = [], [shape(f["geometry"]) for f in json.loads((OUT / "beds.json").read_text())["features"]]
    for slug, spot in SPOTS.items():
        whole = shapely.make_valid(shapely.union_all([shape(f["geometry"]) for f in json.loads(Path(f"data/places/limites/{spot['town']}.json").read_text())["features"]]))
        rows.append((shapely.simplify(whole, 12 * METRE), {"s": slug}))
        frame = shapely.box(*wide_box_of(slug)).buffer(0.03)
        water = as_drawn(slug) + [shapely.intersection(b, frame) for b in beds if b.intersects(frame)]
        lit = shapely.union_all([whole] + [shapely.make_valid(w) for w in water]).buffer(0.0004)
        lit = shapely.simplify(shapely.union_all([shapely.Polygon(p.exterior) for p in shapely.get_parts(lit)]), 15 * METRE)
        rivers = [shapely.LineString([(p["lon"], p["lat"]) for p in e["geometry"]]) for e in elements(slug) if e["type"] == "way" and e.get("tags", {}).get("waterway") == "river" and len(e["geometry"]) > 1]
        shore = shapely.union_all([shapely.buffer(r, 0.0028) for r in rivers] + [shapely.buffer(shapely.make_valid(w), 0.0006) for w in water])
        write(OUT / slug / "lit.json", [(lit, {"l": "lit"}), (shapely.difference(shapely.simplify(whole, 8 * METRE).boundary, shore), {"l": "edge"})], small=True)
    write(OUT / "limits.json", rows)
    print(f"limits: {(OUT / 'limits.json').stat().st_size // 1000} kB")


EAST = ("santa-tereza", "mucum", "encantado", "lajeado", "sao-sebastiao-do-cai", "montenegro", "dona-francisca", "campo-bom", "sao-leopoldo", "gravatai", "porto-alegre", "bom-retiro-do-sul", "porto-mariante", "taquari", "costa-do-cadeia")


def main(only: list[str]) -> None:
    if not only or "limits" in only:
        limits()
    with ProcessPoolExecutor(6, mp_context=get_context("spawn")) as pool:
        if "exam" in only:
            table = pl.DataFrame([r for rows in pool.map(exam, EAST) for r in rows], infer_schema_length=None)
            table.write_csv("reports/metrics/plain.csv")
            with pl.Config(tbl_rows=60):
                print(table)
            return
        slugs = [s for s in SPOTS if s not in PLACES and (not only or s in only)]
        found = dict(pool.map(place, slugs)) if slugs else {}
    if found:
        DRAWN.write_text(json.dumps(json.loads(DRAWN.read_text()) | found, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
