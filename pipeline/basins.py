"""Hourly rain over the land that drains to each town, split by how far the water has to travel.

Drainage from HydroBASINS (level 9), rain from MERGE. Writes data/basin-rain.parquet
(code, at, near .. far in mm, local time).
"""
import itertools
import sys
from pathlib import Path

import numpy as np
import polars as pl
import shapefile

SHAPES = "data/basins/hybas_sa_lev09_v1c.shp"
OUT, KEPT = Path("data/basin-rain.parquet"), Path("data/weights.npz")
MISSING = 65535
# Longitude and latitude of each gauge.
POINTS = {
    "86510000": (-51.8686, -29.1672),
    "86720000": (-51.8550, -29.2344),
    "86879300": (-51.9650, -29.4717),
    "87170000": (-51.3833, -29.5900),
    "87270000": (-51.4600, -29.6890),
    "87160000": (-51.1889, -29.3356),
}
# Kilometres along the river, from the town up.
BANDS = {"near": (0, 60), "middle": (60, 130), "upper": (130, 210), "far": (210, 1000)}


def contains(shape: shapefile.Shape, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Which points fall inside a polygon with holes (even-odd rule)."""
    points = np.array(shape.points)
    ends = [*shape.parts, len(points)]
    inside = np.zeros(len(x), bool)
    for first, last in itertools.pairwise(ends):
        ring = points[first:last]
        (x1, y1), (x2, y2) = ring[:-1].T, ring[1:].T
        crosses = (y1[None] > y[:, None]) != (y2[None] > y[:, None])
        slope = (x2 - x1) / np.where(y2 == y1, 1e-12, y2 - y1)
        inside ^= (crosses & (x[:, None] < x1 + slope * (y[:, None] - y1))).sum(1) % 2 == 1
    return inside


def drainage(points: dict[str, tuple[float, float]]) -> tuple[dict, dict[str, int], dict[str, set[int]]]:
    """The small basins of the state, the one each gauge is in, and every one that drains to it."""
    basins = {}
    for item in shapefile.Reader(SHAPES).iterShapeRecords(bbox=[-58, -34, -49, -27]):
        basins[item.record["HYBAS_ID"]] = (item.record["NEXT_DOWN"], item.record["DIST_SINK"], item.shape)
    into: dict[int, list[int]] = {}
    for basin, (down, _, _) in basins.items():
        into.setdefault(down, []).append(basin)
    home, above = {}, {}
    for code, (x, y) in points.items():
        for basin, (_, _, shape) in basins.items():
            west, south, east, north = shape.bbox
            if west <= x <= east and south <= y <= north and contains(shape, np.array([x]), np.array([y]))[0]:
                home[code] = basin
                break
        else:
            continue
        above[code], front = {home[code]}, [home[code]]
        while front:
            front = [b for f in front for b in into.get(f, [])]
            above[code].update(front)
    return basins, home, above


def weights(lat: np.ndarray, lon: np.ndarray, points: dict[str, tuple[float, float]] = POINTS, bands: dict[str, tuple[int, int]] = BANDS) -> dict[str, dict[str, np.ndarray]]:
    """Share of each rain cell in each band of each town."""
    if KEPT.exists() and points is POINTS:  # the live forecast carries the answer and not the 100 MB of drainage
        with np.load(KEPT) as kept:
            return {code: {name: kept[f"{code}|{name}"] for name in BANDS} for code in points}
    basins, home, above = drainage(points)
    # Sixteen points in each cell, so a cell cut by a watershed counts in part.
    step = np.array([-0.0375, -0.0125, 0.0125, 0.0375])
    dx, dy = (g.ravel() for g in np.meshgrid(step, step))
    px, py = (lon[:, None] + dx).ravel(), (lat[:, None] + dy).ravel()
    cells = {}
    for basin in set().union(*above.values()):
        west, south, east, north = basins[basin][2].bbox
        box = np.flatnonzero((px >= west) & (px <= east) & (py >= south) & (py <= north))
        hits = box[contains(basins[basin][2], px[box], py[box])]
        cells[basin] = np.unique(hits // len(dx), return_counts=True)
    out = {}
    for code in home:
        out[code] = {name: np.zeros(len(lat)) for name in bands}
        for basin in above[code]:
            far = basins[basin][1] - basins[home[code]][1]
            band = next(n for n, (a, b) in bands.items() if a <= max(far, 0) < b)
            which, count = cells[basin]
            out[code][band][which] += count / len(dx)
    return out


def build(points: dict[str, tuple[float, float]], out: Path, bands: dict[str, tuple[int, int]] = BANDS) -> None:
    """Satellite rain of each band of each point, hour by hour."""
    files = sorted(Path("data/satellite").glob("????-??.npz"))
    first = np.load(files[0])
    share = weights(first["lat"], first["lon"], points, bands)
    # One column for each band of each point, so that a month is a single product.
    columns = np.column_stack([w for bands in share.values() for w in bands.values()]).astype(np.float32)
    least, names = 0.5 * np.maximum(columns.sum(0), 1e-9), list(next(iter(share.values())))
    rows = []
    for path in files:
        month = np.load(path)
        rain = month["rain"].astype(np.float32) / 10
        rain[month["rain"] == MISSING] = np.nan
        total = (~np.isnan(rain)).astype(np.float32) @ columns
        mean = np.where(total > least, np.nan_to_num(rain) @ columns / np.maximum(total, 1e-9), np.nan)
        at = month["hours"].astype("datetime64[us]") - np.timedelta64(3, "h")
        for i, code in enumerate(share):
            rows.append(pl.DataFrame({"code": [code] * len(at), "at": at, **{n: mean[:, i * len(names) + j].astype(float) for j, n in enumerate(names)}}))
    table = pl.concat(rows).fill_nan(None).sort("code", "at")
    table.write_parquet(out)
    print(f"{table.height} rows, {len(files)} months", file=sys.stderr)


def main() -> None:
    build(POINTS, OUT)


if __name__ == "__main__":
    main()
