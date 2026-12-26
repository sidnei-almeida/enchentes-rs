"""Rain over the land of each place of pipeline/state.py, and which gauges stand above it. 

Writes data/state-rain.parquet, data/state-above.json, data/state-told.npz and data/state-shares.json. Run: python -m research.state_data
"""
import json
from pathlib import Path

import numpy as np
import polars as pl

from pipeline.basins import build, drainage, weights
from pipeline.state import BANDS, PLACES

LAST = np.datetime64("2026-12-25T20")


def announced(here: dict[str, tuple[float, float]]) -> None:
    """Rain announced one and two days before over each basin: every piece of it hears the nearest point of the Japanese model."""
    west = pl.concat([pl.read_parquet(p) for p in sorted(Path("data/west-rain").glob("*.parquet"))]).sort("lat", "lon", "at")
    east = pl.read_parquet("data/older-jma.parquet").rename({"mm": "day1"}).sort("lat", "lon", "at")
    at = np.arange(np.datetime64("2018-06-01T00", "h"), LAST + np.timedelta64(49, "h"))
    series: list = [{}, {}]
    for frame, names in ((west, ("day1", "day2")), (east, ("day1",))):
        for (lat, lon), rows in frame.group_by(["lat", "lon"], maintain_order=True):
            where = (rows["at"].to_numpy().astype("datetime64[h]") - at[0]).astype(int)
            ok = (where >= 0) & (where < len(at))
            for i, name in enumerate(names):
                out = np.full(len(at), np.nan, np.float32)
                out[where[ok]] = rows[name].fill_null(np.nan).to_numpy()[ok]
                series[i][lat, lon] = out
    first = np.load("data/satellite/2018-06.npz")
    land, shares, kept = weights(first["lat"], first["lon"], here, BANDS), {}, {}
    for code, bands in land.items():
        cells = np.sum(list(bands.values()), 0)
        for i, points in enumerate(series, 1):
            spots = np.array(list(points))
            near = np.hypot(first["lat"][:, None] - spots[:, 0], (first["lon"][:, None] - spots[:, 1]) * 0.87).argmin(1)
            share = np.bincount(near, cells, len(spots)) / cells.sum()
            shares[f"{code}|{i}"] = [(float(spots[k][0]), float(spots[k][1]), round(float(share[k]), 4)) for k in np.flatnonzero(share > 0.005)]
            used = [(points[a, b], s) for a, b, s in shares[f"{code}|{i}"]]
            there = np.sum([np.isfinite(v) * s for v, s in used], 0)
            kept[f"{code}|{i}"] = np.where(there > 0.5, np.sum([np.nan_to_num(v) * s for v, s in used], 0) / np.maximum(there, 1e-9), np.nan).astype(np.float32)
    Path("data/state-shares.json").write_text(json.dumps(shares))
    np.savez_compressed("data/state-told.npz", at=at, **kept)


def main() -> None:
    stations = {row["code"]: row for row in pl.read_parquet("data/stations.parquet").iter_rows(named=True)}
    here = {code: place.drains or (stations[code]["lon"], stations[code]["lat"]) for code, place in PLACES.items()}
    alive = pl.scan_parquet("data/hourly.parquet").group_by("code").agg(pl.col("truth").count().alias("n")).collect().filter(pl.col("n") > 8000)["code"].to_list()
    every = {code: (stations[code]["lon"], stations[code]["lat"]) for code in alive if code in stations} | here
    basins, home, above = drainage(every)
    down = {code: basins[home[code]][1] for code in home}
    out = {}
    for code in PLACES:
        inside = [c for c in home if c != code and home[c] in above[code]]
        out[code] = {c: round(down[c] - down[code]) for c in inside}
        # The first gauges downstream: a big river holds back the water of a small one.
        below, at = [], home[code]
        while at in basins and len(below) < 400:
            at = basins[at][0]
            below.append(at)
        near = sorted((round(down[code] - down[c]), c) for c in home if c != code and home[c] in below and 0 < down[code] - down[c] < 150)
        out[code] |= {c: -far for far, c in near[:3]}
        print(PLACES[code].name, len(inside), "above;", [stations[c]["name"] for _, c in near[:3]], "below", flush=True)
    Path("data/state-above.json").write_text(json.dumps(out))
    build(here, Path("data/state-rain.parquet"), BANDS)
    announced(here)


if __name__ == "__main__":
    main()
