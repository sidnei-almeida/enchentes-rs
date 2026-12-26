"""The three levels of warning of each town, in the same exam.

Watch: a storm is forecast somewhere near; if most of it fell on this basin, the river would pass its flood level.
Attention: the high side of the forecast passes the flood level. Alarm: the middle of the forecast passes it.
Each level includes the ones above it. Watch is not a forecast of flood, and must be told that way.
Run: python -m research.ladder   (writes data/watch-<gauge>.npz)
"""
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from pipeline.bed import known, moved
from pipeline.next_rain import day_before
from pipeline.river import AHEAD, Curve, River
from pipeline.towns import LEVELS
from research.counting import floods, leads, wrong
from research.physical import load
from research.trial import HOURS, TOWNS

SHARE = 0.7  # of the rain at the wettest point of the region; a whole basin never gets the worst of a storm
FAR = 48  # hours of warning that a watch can be credited with


def storm_here(river: River, curve: Curve, fits: np.ndarray, seen: np.ndarray, near: np.ndarray, asked: np.ndarray) -> np.ndarray:
    """Highest level of the next 24 hours if most of the worst storm forecast nearby fell on this basin."""
    total, longer = np.vstack([np.zeros(near.shape[1]), np.cumsum(near, 0)]), np.vstack([near, np.zeros((AHEAD, near.shape[1]))])
    wettest = (total[np.minimum(asked + 1 + AHEAD, len(near))] - total[asked + 1]).argmax(1)
    rain = SHARE * longer[asked[:, None] + 1 + np.arange(AHEAD), wettest[:, None]]
    return np.mean([curve.to_level(river.run(p, seen, asked, rain)[1]).max(1) for p in np.atleast_2d(fits)], 0)


def watch(code: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Highest level of the next 24 hours if the storm forecast nearby fell here, for the years of test."""
    data, land = load(code)
    level, year = data["truth"].to_numpy().astype(float), data["at"].dt.year().to_numpy()
    now, near = data[f"now{code}"].to_numpy().astype(float), day_before(data["at"])
    river, top = River(land.gauges, land.area, land.distance), np.full(len(level), np.nan)
    with np.load(f"data/river-{code}.npz") as fits:
        for test_year in sorted({int(k.split("|")[1]) for k in fits}):
            bed = known(code, test_year)
            asked, curve = np.flatnonzero(year == test_year), Curve(code, range(2018, test_year), float(land.area.sum()), moved(code, bed))
            seen = np.where(np.isfinite(now), curve.to_flow(np.nan_to_num(now)), 0)
            top[asked] = storm_here(river, curve, fits[f"past|{test_year}|p"], seen, near, asked)
    top[np.isnan(now)] = np.nan
    np.savez(f"data/watch-{code}.npz", top=top.astype(np.float32))
    return level, year, top


def main() -> None:
    whole: dict[str, list] = {}
    with ProcessPoolExecutor(5) as pool:
        for code, (level, year, top) in zip(TOWNS, pool.map(watch, TOWNS), strict=True):
            line = LEVELS[code][2]
            with np.load(f"data/hybrid-{code}-past.npz") as said:
                alarm, attention = (np.logical_or.reduce([np.nan_to_num(said[f"together|{h}"][side], nan=-1e9) >= line for h in HOURS]) for side in (0, 1))
            tested = np.isin(year, np.unique(year[np.isfinite(top)]))
            seen, years = np.where(tested, level, np.nan), len(np.unique(year[tested]))
            hits, _ = floods(seen, line)
            print(f"== {TOWNS[code][0]}, {len(hits)} floods in {years} years")
            attention |= alarm
            for name, flags in (("watch", (np.nan_to_num(top, nan=-1e9) >= line) | attention), ("attention", attention), ("alarm", alarm)):
                hours, false = leads(flags & tested, hits, FAR), wrong(seen, flags & tested, line, 100)[0]
                whole.setdefault(name, []).append((hours, false, years))
                print(f"   {name:10} {sum(h >= 3 for h in hours):2} caught, median {np.median(hours):4.1f} h, shortest {min(hours)} h, {false / years:.1f} false a year   {hours}")
    print("== all")
    for name, rows in whole.items():
        hours = np.concatenate([r[0] for r in rows])
        print(f"   {name:10} {(hours >= 3).sum()}/{len(hours)} caught, median {np.median(hours):.1f} h, 12 h or more in {(hours >= 12).mean():.0%}, {sum(r[1] for r in rows) / sum(r[2] for r in rows):.2f} false per town a year")


if __name__ == "__main__":
    main()
