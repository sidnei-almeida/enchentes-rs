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

from pipeline.bed import known, moved
from pipeline.next_rain import beside, day_before, likely
from pipeline.river import AHEAD, NAMES, Curve, River
from research.physical import load
from research.trial import HOURS, TOWNS, YEARS

FITS = 3
CENTRE = {code: (-28.9, -51.3) if code.startswith("86") else (-29.4, -51.0) for code in TOWNS}  # of the land above each town


def next_hours(rain: np.ndarray, asked: np.ndarray) -> np.ndarray:
    """The rain of each of the 24 hours after the ones asked."""
    longer = np.append(np.nan_to_num(rain), np.zeros(AHEAD))
    return longer[asked[:, None] + 1 + np.arange(AHEAD)]


def one(job: tuple[str, int], keep: dict | None = None, bed: int | None = None) -> tuple[int, dict[str, np.ndarray], float]:
    code, test_year = job
    data, land = load(code, bed)
    level, year = data["truth"].to_numpy().astype(float), data["at"].dt.year().to_numpy()
    now = data[f"now{code}"].to_numpy().astype(float)  # what the gauge said at once, up to two hours old
    river, curve = River(land.gauges, land.area, land.distance), Curve(code, range(2018, test_year), float(land.area.sum()), moved(code, bed))
    kept, p, miss = Path(f"data/river-{code}.npz"), None, np.nan
    if kept.exists() and not bed:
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
    middle = CENTRE[code]
    rains["m"], rains["k"] = likely(fallen, land.coming, day_before(data["at"]), beside(data["at"], *middle), year, test_year, asked, keep)
    for end, after in rains.items():
        runs = [river.run(one, seen, asked, after) for one in p]
        said = np.mean([curve.to_level(ahead) for _, ahead in runs], 0)
        out |= {f"h{h}{end}": said[:, h - 1] for h in HOURS} | {f"top{end}": said.max(1)}
        if end != "t":  # as if the gauge of the town had never spoken: see research/blind.py
            alone = np.mean([curve.to_level(river.run(one, np.zeros(len(level)), asked, after)[1]) for one in p], 0)
            out |= {f"blind_h{h}{end}": alone[:, h - 1] for h in HOURS} | {f"blind_top{end}": alone.max(1)}
    out["now"] = np.mean([curve.to_level(alone[asked]) for alone, _ in runs], 0)
    full = {k: np.full(len(level), np.nan, np.float32) for k in out if k != "p"}
    for k, values in full.items():
        values[asked] = out[k]
    return test_year, full | {"p": p}, miss


def main() -> None:
    code = sys.argv[1]
    years = [y for y in YEARS if y >= 2022 or code != "86879300"]
    with ProcessPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 6) as pool:
        found = list(pool.map(one, [(code, y) for y in years], [None] * len(years), [known(code, y) for y in years]))
    np.savez_compressed(f"data/river-{code}.npz", **{f"past|{y}|{k}": v for y, part, _ in found for k, v in part.items()})
    for y, part, miss in found:
        print(TOWNS[code][0], y, f"miss {miss:.0f} cm", " ".join(f"{n} {v:.2f}" for n, v in zip(NAMES, part["p"].mean(0), strict=True)))


if __name__ == "__main__":
    main()
