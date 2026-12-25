"""Hourly rain over the land that drains to each town, split by how far the water has to travel.

Drainage from HydroBASINS (level 9), rain from MERGE. Writes data/basin-rain.parquet
(code, at, near .. far in mm, local time), and prints how much land each band has.
"""
import itertools
import sys
from pathlib import Path

import numpy as np
import polars as pl
import shapefile

SHAPES = "data/basins/hybas_sa_lev09_v1c.shp"
OUT = Path("data/basin-rain.parquet")
MISSING = 65535
# Longitude and latitude of each gauge.
POINTS = {
    "86510000": (-51.8686, -29.1672),
    "86720000": (-51.8550, -29.2344),
    "86879300": (-51.9650, -29.4717),
    "87170000": (-51.3833, -29.5900),
    "87270000": (-51.4600, -29.6890),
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


def weights(lat: np.ndarray, lon: np.ndarray) -> dict[str, dict[str, np.ndarray]]:
    """Share of each rain cell in each band of each town."""
    basins = {}
    for item in shapefile.Reader(SHAPES).iterShapeRecords(bbox=[-58, -34, -49, -27]):
        basins[item.record["HYBAS_ID"]] = (item.record["NEXT_DOWN"], item.record["DIST_SINK"], item.shape)
    # Sixteen points in each cell, so a cell cut by a watershed counts in part.
    step = np.array([-0.0375, -0.0125, 0.0125, 0.0375])
    dx, dy = (g.ravel() for g in np.meshgrid(step, step))
    px, py = (lon[:, None] + dx).ravel(), (lat[:, None] + dy).ravel()
    out = {}
    for code, (x, y) in POINTS.items():
        home = next(b for b, (_, _, shape) in basins.items() if contains(shape, np.array([x]), np.array([y]))[0])
        above, grew = {home}, True
        while grew:
            more = {b for b, (down, _, _) in basins.items() if down in above} - above
            above |= more
            grew = bool(more)
        out[code] = {name: np.zeros(len(lat)) for name in BANDS}
        for basin in above:
            _, distance, shape = basins[basin]
            band = next(n for n, (a, b) in BANDS.items() if a <= distance - basins[home][1] < b)
            west, south, east, north = shape.bbox
            box = np.flatnonzero((px >= west) & (px <= east) & (py >= south) & (py <= north))
            hits = box[contains(shape, px[box], py[box])]
            np.add.at(out[code][band], hits // len(dx), 1 / len(dx))
    return out


def main() -> None:
    files = sorted(Path("data/satellite").glob("????-??.npz"))
    first = np.load(files[0])
    share = weights(first["lat"], first["lon"])
    for code, bands in share.items():
        print(code, {name: f"{w.sum() * 0.1 * 0.1 * 111.2**2 * np.cos(np.radians(29)):.0f} km2" for name, w in bands.items()})
    rows = []
    for path in files:
        month = np.load(path)
        rain = month["rain"].astype(np.float32) / 10
        rain[month["rain"] == MISSING] = np.nan
        known = ~np.isnan(rain)
        at = month["hours"].astype("datetime64[us]") - np.timedelta64(3, "h")
        for code, bands in share.items():
            columns = {}
            for name, w in bands.items():
                total = known @ w
                columns[name] = np.where(total > 0.5 * max(w.sum(), 1e-9), np.nan_to_num(rain) @ w / np.maximum(total, 1e-9), np.nan)
            rows.append(pl.DataFrame({"code": [code] * len(at), "at": at, **columns}))
    table = pl.concat(rows).fill_nan(None).sort("code", "at")
    table.write_parquet(OUT)
    print(f"{table.height} rows, {len(files)} months", file=sys.stderr)


if __name__ == "__main__":
    main()
