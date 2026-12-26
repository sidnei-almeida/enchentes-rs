"""The physical model on every river of the network, so the network starts from the balance of water.

Each river is fitted on 2018 to 2020 only: no year of the exam is seen. Rivers with little
history in those years take the usual numbers of the others. Adds data/network-physical.npz
with the flow now and 6 and 12 hours ahead, against the largest flows of those years.
"""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import polars as pl

from pipeline.basins import BANDS, build
from pipeline.watershed import LONGEST, Watershed
from research.trial import TOWNS

SATELLITE = Path("data/network-satellite.parquet")
DISTANCE = np.array([30.0, 95.0, 170.0, 280.0])
UNTIL = np.datetime64("2021-01-01")
ENOUGH = 8000  # hours with level


def steady() -> np.ndarray:
    """What to multiply the satellite by, hour by hour, so that it agrees with the gauges of the year before.

    Its product changed in 2022: over these basins it went from a third too much rain to a fifth too little,
    and a model fitted on the first years would find every later storm small.
    """
    with np.load("data/network.npz") as d:
        towns = [list(d["codes"]).index(c) for c in TOWNS]
        at, share = d["at"], d["area"][towns] / d["area"][towns].sum(1, keepdims=True)
        gauges = d["rain"][:, towns]
    grid = pl.DataFrame({"at": at.astype("datetime64[us]")})
    table = pl.read_parquet(SATELLITE)
    seen = np.stack([grid.join(table.filter(code=c).unique("at"), on="at", how="left").sort("at").select(list(BANDS)).to_numpy() for c in TOWNS], 1).astype(float)
    both = np.isfinite(seen) & np.isfinite(gauges)
    total = [np.cumsum((np.where(both, np.nan_to_num(x), 0) * share).sum((1, 2))) for x in (gauges, seen)]
    year, late = 24 * 365, 24
    mine, theirs = (np.concatenate([np.zeros(late), t[:-late] - np.concatenate([np.zeros(year), t[:-year - late]])]) for t in total)
    # The first ninety days only teach, and take what those days say.
    ratio = np.where(theirs > 0, mine / np.maximum(theirs, 1e-9), np.nan)
    ratio[:24 * 90] = ratio[24 * 90]
    return np.clip(ratio, 0.5, 2)


def land(i: int) -> tuple[Watershed, np.ndarray, np.ndarray]:
    """The watershed of a river, its level, and the hours that may be used to fit it."""
    with np.load("data/network.npz") as d:
        code, at, area = str(d["codes"][i]), d["at"], d["area"][i].astype(float)
        gauges, level, coming = d["rain"][:, i].astype(float), d["truth"][:, i].astype(float), d["coming"][:, i].astype(float)
    grid = pl.DataFrame({"at": at.astype("datetime64[us]")})
    seen = grid.join(pl.scan_parquet(SATELLITE).filter(pl.col("code") == code).collect().unique("at"), on="at", how="left").sort("at")
    satellite = seen.select(list(BANDS)).to_numpy().astype(float) * steady()[:, None]
    # Each source fills the holes of the other, and an hour that nobody measured counts as dry.
    late = np.nan_to_num(np.where(np.isnan(satellite), gauges, satellite))
    live = np.nan_to_num(np.where(np.isnan(gauges), np.nanmean(np.where(np.isnan(gauges), np.nan, gauges), 1, keepdims=True), gauges))
    has = area > 0
    if np.isnan(satellite).all():
        raise SystemExit(f"{code} has no satellite rain: delete {SATELLITE} and run again")
    return Watershed(late[:, has], live[:, has], area[has], DISTANCE[has], coming), level, at


def fit(i: int) -> np.ndarray | None:
    whole, level, at = land(i)
    end = int((at < UNTIL).sum())
    use = np.arange(end) > LONGEST
    if (np.isfinite(level[:end]) & use).sum() < ENOUGH:
        return None
    early = Watershed(whole.rain[:end], whole.gauges[:end], whole.area, whole.distance)
    return early.fit(level[:end], use)[0]


def say(job: tuple[int, np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    i, p = job
    whole, _, at = land(i)
    now = whole.flow(p, 0, live=True)
    ahead = [whole.flow(p, h, live=True, forecast=f) for h in (6, 12) for f in (False, True)]
    satellite = np.zeros((len(at), len(BANDS)), np.float32)
    with np.load("data/network.npz") as d:
        satellite[:, d["area"][i] > 0] = whole.rain
    return np.column_stack([now, *ahead]) / np.quantile(now[at < UNTIL], 0.995), satellite


def main() -> None:
    with np.load("data/network.npz") as d:
        codes = list(d["codes"])
        lon_lat = pl.read_parquet("data/stations.parquet").unique("code").filter(pl.col("code").is_in([str(c) for c in codes]))
    if not SATELLITE.exists():
        build({c: (x, y) for c, x, y in lon_lat.select("code", "lon", "lat").iter_rows()}, SATELLITE)
    # Fresh processes: a copy of one where polars already works in threads can hang.
    with ProcessPoolExecutor(8, mp_context=get_context("spawn")) as pool:
        numbers = list(pool.map(fit, range(len(codes))))
        fitted = [p for p in numbers if p is not None]
        usual = np.median(fitted, 0)
        flows, rains = zip(*pool.map(say, [(i, usual if p is None else p) for i, p in enumerate(numbers)]), strict=True)
    np.savez("data/network-physical.npz", flow=np.stack(flows, 1).astype(np.float32), late=np.stack(rains, 1), numbers=np.array([usual if p is None else p for p in numbers]))
    print(f"{len(fitted)} rivers fitted, {len(codes) - len(fitted)} with the usual numbers", np.round(usual, 2))


if __name__ == "__main__":
    main()
