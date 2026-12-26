"""At which level of the river each street, and the way to each bridge, starts to go under water.

Streets from OpenStreetMap (ODbL), as gathered by UFRGS. Each is walked in steps of 25 m: it is reached when three steps in a row are wet.
The deck of a bridge is higher than any map says, so what is given is when the road at its ends is reached.
Only towns with outlines are written: from the terrain alone a street of Lajeado is missed by 2.3 m, and to call a wet street dry is
the dangerous mistake. Writes data/streets.csv. Run: python -m pipeline.streets [exam]
"""
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

import numpy as np
import polars as pl
import shapely

from pipeline.risk import ROOT, TOWNS, inside, level_at

STEP, RUN, NEVER = 0.00025, 3, 99999  # degrees, steps
MAIN = ("motorway", "trunk", "primary", "secondary")
STREETS = (*MAIN, "tertiary", "residential", "unclassified", "living_street")


def lines(box: tuple) -> pl.DataFrame:
    base, rows = sqlite3.connect(f"file:{ROOT}/zenodo/vias.gpkg?mode=ro", uri=True), []
    asked = f"""select v.geom, fclass, name, ref, bridge from rhguaiba_vias_openstreetmaps v join rtree_rhguaiba_vias_openstreetmaps_geom r on r.id = v.fid
        where r.maxx > {box[0]} and r.minx < {box[2]} and r.maxy > {box[1]} and r.miny < {box[3]}"""
    for blob, kind, name, ref, bridge in base.execute(asked):
        if kind.removesuffix("_link") in STREETS:
            shape = shapely.from_wkb(blob[8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(blob[3] >> 1) & 7]:])
            for part in shapely.get_parts(shape):
                rows.append({"kind": kind.removesuffix("_link"), "name": name or ref, "ref": ref, "bridge": bridge == "T", "shape": part})
    return pl.DataFrame(rows, schema_overrides={"shape": pl.Object}, infer_schema_length=None)


def outline_levels(name: str, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    points, out = shapely.points(lon, lat), np.full(len(lon), NEVER)
    for path in sorted((ROOT / "manchas" / TOWNS[name][5]).glob("*.json"), key=lambda p: -int(p.stem)):
        out[inside(points, path)] = int(path.stem)
    return out


def walk(name: str, terrain: bool = False) -> pl.DataFrame:
    """One row per stretch of street or bridge: the level that reaches it."""
    ways, rows = lines(TOWNS[name][2]), []
    ground, bridges = ways.filter(~pl.col("bridge")), ways.filter(pl.col("bridge"))
    steps = [shapely.line_interpolate_point(shape, np.arange(0, max(shape.length, STEP), STEP)) for shape in ground["shape"]]
    owner, every = np.repeat(np.arange(len(steps)), [len(s) for s in steps]), np.concatenate(steps)
    lon, lat = shapely.get_x(every), shapely.get_y(every)
    level = level_at(name, lon, lat) if terrain else outline_levels(name, lon, lat).astype(float)
    for i, way in enumerate(ground.iter_rows(named=True)):
        mine = level[owner == i]
        run = min(RUN, len(mine))
        reached = np.lib.stride_tricks.sliding_window_view(mine, run).max(1).min()
        rows.append({"street": way["name"], "kind": way["kind"], "ref": way["ref"], "bridge": False, "level": reached, "metres": shapely.length(way["shape"]) * 105000})
    tree = shapely.STRtree(every)
    for way in bridges.filter(pl.col("shape").map_elements(lambda s: s.length * 105000 > 30, return_dtype=pl.Boolean)).iter_rows(named=True):
        ends = [tree.query(shapely.get_point(way["shape"], k), predicate="dwithin", distance=0.0008) for k in (0, -1)]
        near = [np.sort(level[e])[min(RUN, len(e)) - 1] for e in ends if len(e)]
        if near:
            rows.append({"street": way["name"], "kind": way["kind"], "ref": way["ref"], "bridge": True, "level": min(near), "metres": way["shape"].length * 105000})
    return pl.DataFrame(rows, infer_schema_length=None).with_columns(town=pl.lit(name))


def by_street(table: pl.DataFrame) -> pl.DataFrame:
    return table.filter(pl.col("street").is_not_null()).group_by("town", "street", "bridge").agg(pl.col("kind").first(), pl.col("ref").drop_nulls().first(), ((pl.col("level").min() / 10).round() * 10).alias("level"), pl.col("metres").sum().round(0)).sort("town", "level", "street")


def main() -> None:
    exam = sys.argv[1:] == ["exam"]
    names = [n for n, town in TOWNS.items() if town[5]]
    with ProcessPoolExecutor(3, mp_context=get_context("spawn")) as pool:
        found = list(pool.map(walk, names))
        again = list(pool.map(walk, names, [True] * len(names))) if exam else []
    if exam:
        for name, real, guess in zip(names, found, again, strict=True):
            flood, peak = TOWNS[name][3:5]
            both = by_street(real).join(by_street(guess), on=["street", "bridge"], suffix="_guess").filter((pl.col("level") < NEVER) & (pl.col("level") >= flood) & (pl.col("level") <= peak))
            miss = (both["level_guess"] - both["level"]) / 100
            print(f"{name}: {len(both)} streets; terrain minus outline, metres: middle {miss.median():+.1f}, half within {miss.abs().median():.1f}, nine in ten within {miss.abs().quantile(0.9):.1f}")
        return
    table = by_street(pl.concat(found)).filter(pl.col("level") < 5000)
    table.write_csv("data/streets.csv")
    for name in names:
        flood, peak = TOWNS[name][3:5]
        q = table.filter((pl.col("town") == name) & (pl.col("level") <= peak))
        print(f"\n{name}: {q.height} streets reached up to {peak} cm\n  first:", q.filter(~pl.col("bridge"))["street", "level"].head(6).rows())
        print("  main roads:", q.filter(pl.col("kind").is_in(MAIN) & ~pl.col("bridge"))["street", "level"].head(5).rows(), "\n  bridges:", q.filter(pl.col("bridge"))["street", "level"].head(6).rows())


if __name__ == "__main__":
    main()
