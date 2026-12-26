"""Fits the physical model of pipeline/river.py on the years before each test and keeps what it said.

For every hour: the level 6 and 12 hours ahead and the highest of the next 24, with no more rain (no ending),
with the rain forecast issued (f), with the most likely rain given the forecast and what is falling (m), with
as much rain as falls in one storm of seven (k), and with the rain that really fell (t), which only serves to
tell apart the error of the model from the error of the rain. Writes data/river-<gauge>.npz.
Run: python -m research.river <gauge> [processes]
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.linear_model import QuantileRegressor

from pipeline.river import AHEAD, NAMES, Curve, River
from research.physical import load
from research.trial import HOURS, TOWNS, YEARS

FITS = 3


def next_hours(rain: np.ndarray, asked: np.ndarray) -> np.ndarray:
    """The rain of each of the 24 hours after the ones asked."""
    longer = np.append(np.nan_to_num(rain), np.zeros(AHEAD))
    return longer[asked[:, None] + 1 + np.arange(AHEAD)]


def around(at: pl.Series) -> np.ndarray:
    """Rain forecast at each of the 20 points of the region, hour by hour: issued the day before, or the archive before 2024."""
    grid, columns = pl.DataFrame({"at": at}), []
    issued = pl.read_parquet("data/issued-rain.parquet")
    issued = issued.with_columns(mm=pl.mean_horizontal(pl.exclude("lat", "lon", "at")))
    archive = pl.read_parquet("data/ecmwf.parquet")
    for lat, lon in archive.select("lat", "lon").unique().sort("lat", "lon").iter_rows():
        one, other = (grid.join(f.filter(lat=lat, lon=lon).unique("at"), on="at", how="left").sort("at")["mm"].to_numpy() for f in (issued, archive))
        columns.append(np.where(np.isnan(one.astype(float)), other.astype(float), one.astype(float)))
    return np.nan_to_num(np.stack(columns, 1))


def likely(rain: np.ndarray, coming: np.ndarray, near: np.ndarray, learn: np.ndarray, asked: np.ndarray, quantile: float | None) -> np.ndarray:
    """Rain of each of the next 24 hours, from the forecast issued and from what fell in the last hours.

    In heavy storms the forecast of the day before says far too little over the basin. The rain now falling says
    more, and so does the wettest point of the region: the storm is often forecast, but in the wrong place. On
    2024-05-01 the models had 80 to 128 mm some 100 km to the southwest and 4 mm where 140 fell.
    """
    fell, told = (np.append(0, np.cumsum(np.nan_to_num(v))) for v in (rain, coming))
    points = np.vstack([np.zeros(near.shape[1]), np.cumsum(near, 0)])
    count, here = len(rain), np.arange(48, len(rain) - AHEAD)
    here = here[learn[here] & learn[here + AHEAD]]

    def seen(i: np.ndarray, n: int) -> np.ndarray:
        ahead = told[np.minimum(i + 1 + n, count)] - told[i + 1]
        # What was issued the day before reaches 24 hours ahead and no more.
        wettest = [(points[np.minimum(i + 1 + min(n + late, AHEAD), count)] - points[i + 1]).max(1) for late in (0, 12)]
        return np.column_stack([ahead, *wettest, *[fell[i + 1] - fell[np.maximum(i + 1 - k, 0)] for k in (3, 6, 12)], told[i + 1] - told[np.maximum(i - 5, 0)]])

    wet = (fell[here + 1] - fell[here - 23] > 15) | (told[here + 1 + 12] - told[here + 1] > 8)
    here, total, before = here[wet][::3], np.zeros((len(asked), AHEAD)), np.zeros(len(asked))
    stormy = (fell[asked + 1] - fell[np.maximum(asked - 23, 0)] > 15) | (told[np.minimum(asked + 13, count)] - told[asked + 1] > 8)
    start = 0
    for n in (3, 6, 12, 24):
        x, y = seen(here, n), fell[here + 1 + n] - fell[here + 1]
        if quantile is None:
            weights = np.linalg.lstsq(np.c_[x, np.ones(len(x))], y, rcond=None)[0]
        else:
            line = QuantileRegressor(quantile=quantile, alpha=0, solver="highs").fit(x, y)
            weights = np.append(line.coef_, line.intercept_)
        now = seen(asked, n)
        by = np.where(stormy, np.maximum(np.c_[now, np.ones(len(now))] @ weights, before), now[:, 0])
        by = np.maximum(by, before)
        total[:, start:n] = ((by - before) / (n - start))[:, None]
        before, start = by, n
    return total


def one(job: tuple[str, int]) -> tuple[int, dict[str, np.ndarray], float]:
    code, test_year = job
    data, land = load(code)
    level, year = data["truth"].to_numpy().astype(float), data["at"].dt.year().to_numpy()
    now = data[f"now{code}"].to_numpy().astype(float)  # what the gauge said at once, up to two hours old
    river, curve = River(land.gauges, land.area, land.distance), Curve(code, range(2018, test_year), float(land.area.sum()))
    kept, p, miss = Path(f"data/river-{code}.npz"), None, np.nan
    if kept.exists():
        with np.load(kept) as saved:
            p = saved.get(f"past|{test_year}|p")
    if p is None:  # very different numbers explain the past equally well, so several fits speak together
        found = [river.fit(level, year < test_year, curve, seed, tries=30) for seed in range(FITS)]
        p, miss = np.stack([f[0] for f in found]), np.mean([f[1] for f in found])
    p = np.atleast_2d(p)
    asked = np.flatnonzero(year <= test_year)  # the years before are what the trees learn from
    seen = np.where(np.isfinite(now), curve.to_flow(np.nan_to_num(now)), 0)
    fallen, out = np.nan_to_num(land.gauges) @ land.area / land.area.sum(), {"p": p}
    rains = {"": np.zeros((len(asked), AHEAD)), "f": next_hours(land.coming, asked), "t": None}
    near = around(data["at"])
    rains |= {end: likely(fallen, land.coming, near, year < test_year, asked, q) for end, q in (("m", None), ("k", 0.85))}
    for end, after in rains.items():
        runs = [river.run(one, seen, asked, after) for one in p]
        said = np.mean([curve.to_level(ahead) for _, ahead in runs], 0)
        out |= {f"h{h}{end}": said[:, h - 1] for h in HOURS} | {f"top{end}": said.max(1)}
    out["now"] = np.mean([curve.to_level(alone[asked]) for alone, _ in runs], 0)
    full = {k: np.full(len(level), np.nan, np.float32) for k in out if k != "p"}
    for k, values in full.items():
        values[asked] = out[k]
    return test_year, full | {"p": p}, miss


def main() -> None:
    code = sys.argv[1]
    years = [y for y in YEARS if y >= 2022 or code != "86879300"]
    with ProcessPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 6) as pool:
        found = list(pool.map(one, [(code, y) for y in years]))
    np.savez_compressed(f"data/river-{code}.npz", **{f"past|{y}|{k}": v for y, part, _ in found for k, v in part.items()})
    for y, part, miss in found:
        print(TOWNS[code][0], y, f"miss {miss:.0f} cm", " ".join(f"{n} {v:.2f}" for n, v in zip(NAMES, part["p"].mean(0), strict=True)))


if __name__ == "__main__":
    main()
