"""Fits the physical model for each year left out and keeps what it said at every hour.

Writes data/physical-<gauge>.npz, one entry per way of testing and year.
Run: python -m research.physical <gauge>
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import polars as pl

from pipeline.bed import known
from pipeline.watershed import Watershed, as_level
from research.headwaters import live_rain
from research.trial import HOURS, TOWNS, YEARS, table

# km2 of each band and how far it is on average, from pipeline.basins
LAND = {
    "86510000": [("near", 1115, 30), ("middle", 2738, 95), ("upper", 5543, 170), ("far", 6557, 280)],
    "86720000": [("near", 2467, 30), ("middle", 2332, 95), ("upper", 5272, 170), ("far", 9267, 290)],
    "86879300": [("near", 2866, 30), ("middle", 4394, 95), ("upper", 3373, 170), ("far", 13343, 310)],
    "87170000": [("near", 1298, 30), ("middle", 1751, 90)],
    "87160000": [("near", 1227, 20), ("middle", 808, 70)],
    "87270000": [("near", 1413, 30), ("middle", 2798, 95), ("upper", 811, 140)],
}
AHEAD = range(1, 25)


def load(code: str, bed: int | None = None) -> tuple[pl.DataFrame, Watershed]:
    data, _ = table(code, bed)
    bands = [b for b, _, _ in LAND[code]]
    rain = data.select("at").join(pl.read_parquet("data/basin-rain.parquet").filter(code=code).unique("at"), on="at", how="left")
    gauges = live_rain(data, code).select(bands).fill_null(0).to_numpy().astype(float)
    # An hour without satellite takes the gauges, never zero.
    grid = rain.sort("at").select(bands).to_numpy().astype(float)
    grid = np.where(np.isnan(grid), gauges, grid)
    area, distance = (np.array([row[i] for row in LAND[code]], float) for i in (1, 2))
    with np.load("data/network.npz") as saved:
        coming = saved["coming"][:, list(saved["codes"]).index(code)].astype(float)
    return data, Watershed(grid, gauges, area, distance, coming)


def speak(land: Watershed, p: np.ndarray, line: np.ndarray) -> dict[str, np.ndarray]:
    """What the model says at every hour with no more rain: the level now, some hours ahead and the highest of the next day."""
    said = {h: as_level(land.flow(p, h, live=True), p, line) for h in (0, *AHEAD)}
    return {"now": said[0], "top": np.max([said[h] for h in AHEAD], 0)} | {f"h{h}": said[h] for h in HOURS}


def one(job: tuple[str, str, int], bed: int | None = None) -> tuple[str, dict[str, np.ndarray]]:
    code, mode, test_year = job
    data, land = load(code, bed)
    level, year = data["truth"].to_numpy().astype(float), data["at"].dt.year().to_numpy()
    kept = Path(f"data/physical-{code}.npz")
    key = f"{mode}|{test_year}"
    if not bed and kept.exists() and f"{key}|p" in (saved := np.load(kept)):  # the fit does not depend on the gauges
        p, line = saved[f"{key}|p"].astype(float), saved[f"{key}|line"].astype(float)
    else:
        p, line = land.fit(level, year < test_year if mode == "past" else year != test_year)
    more = {h: as_level(land.flow(p, h, live=True, forecast=True), p, line) for h in AHEAD}
    out = speak(land, p, line) | {"topf": np.max([more[h] for h in AHEAD], 0), "whole": as_level(land.flow(p), p, line), "p": p, "line": line}
    out |= {f"h{h}f": more[h] for h in HOURS}
    return key, {k: v.astype(np.float32) for k, v in out.items()}


def main() -> None:
    code = sys.argv[1]
    jobs = [(code, "past", y) for y in YEARS if y >= 2022 or code != "86879300"]
    with ProcessPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 5) as pool:
        found = dict(pool.map(one, jobs, [known(code, y) for _, _, y in jobs]))
    np.savez_compressed(f"data/physical-{code}.npz", **{f"{key}|{k}": v for key, part in found.items() for k, v in part.items()})
    print(TOWNS[code][0], "done")


if __name__ == "__main__":
    main()
