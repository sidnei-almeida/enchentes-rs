"""Is the lower error real, or did the choices fit the towns they were made on?

The same recipe runs on the five towns used all along and on seven with an official flood level
that no choice looked at. For each step it compares the error on the years it learned from with
the error on the year ahead, and counts in how many floods it improved. Run: python -m research.unseen
"""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from pipeline.towns import LEVELS

USED = ("86510000", "86720000", "86879300", "87170000", "87270000")
STEPS = ("river", "+ live rain", "+ physical", "+ forecast")
HOURS, YEARS = 12, range(2021, 2027)


def starts(flags: np.ndarray, gap: int) -> list[int]:
    hits = np.flatnonzero(flags)
    return [int(h) for i, h in enumerate(hits) if i == 0 or h - hits[i - 1] > gap]


def one(code: str) -> tuple[str, dict]:
    with np.load("data/network.npz") as d:
        i = [str(c) for c in d["codes"]].index(code)
        size, middle = float(d["size"][i]), float(d["middle"][i])
        level = d["level"] * d["size"] + d["middle"]
        truth, up = d["truth"][:, i] * size + middle, [u for u in d["up"][i] if u >= 0]
        share = d["area"][i] / d["area"][i].sum()
        rain, coming = d["rain"][:, i], d["coming"][:, i]
        year = d["at"].astype("datetime64[Y]").astype(int) + 1970
    with np.load("data/network-physical.npz") as d:
        flow = np.sqrt(np.maximum(d["flow"][:, i], 0))

    def back(x: np.ndarray, n: int) -> np.ndarray:
        return np.concatenate([np.full(n, np.nan), x[:-n]])

    def total(x: np.ndarray, n: int) -> np.ndarray:
        whole = np.append(0, np.cumsum(np.nan_to_num(x)))
        here = np.arange(1, len(x) + 1)
        return whole[here] - whole[np.maximum(here - n, 0)]

    now = level[:, i]
    parts = {"river": [now] + [now - back(now, n) for n in (1, 3, 6, 12)]}
    for u in up:
        parts["river"] += [level[:, u]] + [level[:, u] - back(level[:, u], n) for n in (1, 3, 6)]
    whole = np.nansum(np.nan_to_num(rain) * share, 1)
    parts["+ live rain"] = [total(whole, n) for n in (3, 6, 12, 24, 48, 240)] + [total(rain[:, b], n) for b in range(4) if share[b] > 0 for n in (6, 12, 24)]
    parts["+ physical"] = [flow[:, 0], flow[:, 1], flow[:, 3], flow[:, 3] - flow[:, 0]]
    ahead = np.append(np.cumsum(coming), np.full(24, coming.sum()))
    parts["+ forecast"] = [ahead[np.arange(len(coming)) + n] - ahead[: len(coming)] for n in (6, 12, 24)] + [flow[:, 4], flow[:, 4] - flow[:, 0]]
    then = np.append(truth[HOURS:], np.full(HOURS, np.nan))
    change, flood = then - now, LEVELS[code][2]
    known = np.isfinite(now) & np.isfinite(change)
    rising = known & (then - now >= 0.12 * (flood - middle)) & (then > middle + 0.6 * (flood - middle))
    x, out = np.empty((len(now), 0)), {}
    for step in STEPS:
        x = np.column_stack([x, *parts[step]])
        said, learned = np.full(len(now), np.nan), []
        for test in YEARS:
            train = known & (year < test) & ((change > 0.03 * size) | (total(whole, 24) > 3))
            if (rising & train).sum() < 60:
                continue
            fill = np.nan_to_num(np.nanmedian(x[train], 0))
            ready = np.where(np.isnan(x), fill, x)
            weight = 1 + 4 * (then[train] > middle + 0.7 * (flood - middle))
            line = make_pipeline(StandardScaler(), Ridge(300)).fit(ready[train], change[train], ridge__sample_weight=weight)
            trees = HistGradientBoostingRegressor(max_iter=120, learning_rate=0.08, min_samples_leaf=40, l2_regularization=5, random_state=0).fit(x[train], change[train], sample_weight=weight)
            here = known & (year == test)
            said[here] = (line.predict(ready[here]) + trees.predict(x[here])) / 2
            old = train & rising
            learned.append(np.abs((line.predict(ready[old]) + trees.predict(x[old])) / 2 - change[old]).mean())
        miss = np.where(rising, np.abs(said - change), np.nan)
        judged = np.isfinite(miss)
        floods = []
        for hour in starts(np.nan_to_num(truth, nan=-1e9) >= flood, 72):
            part = miss[max(0, hour - 36):hour + 24]
            if np.isfinite(part).sum() >= 3:
                floods.append(float(np.nanmean(part)))
        out[step] = float(np.mean(learned)) if learned else np.nan, float(miss[judged].mean()) if judged.any() else np.nan, floods
    return code, out | {"size": flood - middle}


def main() -> None:
    with ProcessPoolExecutor(10, mp_context=get_context("spawn")) as pool:
        found = dict(pool.map(one, LEVELS))
    dice = np.random.default_rng(0)
    for title, codes in (("used in the choices", [c for c in LEVELS if c in USED]), ("never looked at", [c for c in LEVELS if c not in USED])):
        print(f"== {len(codes)} towns {title}. Error 12 h ahead while rising, % of the way from the usual level to the flood level")
        for step in STEPS:
            old, new = (np.array([found[c][step][k] / found[c]["size"] * 100 for c in codes]) for k in (0, 1))
            print(f"{step:12} years it learned from {np.nanmean(old):5.1f} | year ahead {np.nanmean(new):5.1f} | by town", np.round(new, 1))
        for before, after in zip(STEPS, STEPS[1:], strict=False):
            gain = np.concatenate([(np.array(found[c][before][2]) - np.array(found[c][after][2])) / found[c]["size"] * 100 for c in codes])
            many = np.array([dice.choice(gain, len(gain)).mean() for _ in range(4000)])
            print(f"   {after:12} better in {(gain > 0).sum()} of {len(gain)} floods, gain {gain.mean():+.1f} (90% between {np.quantile(many, .05):+.1f} and {np.quantile(many, .95):+.1f}), without its best flood {np.sort(gain)[:-1].mean():+.1f}")


if __name__ == "__main__":
    main()
