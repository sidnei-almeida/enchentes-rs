"""The model of each town: trees over the readings and over what the physical model says.

Two kinds of trees speak together. "+ river" forecasts the rise with the physical model of pipeline/river.py
among its inputs; "river + trees" starts from that model and only corrects it, so it can go beyond any flood
in the record. "+ physical" uses the first physical model and never hears the rain forecast, which saves the day
when the forecast puts the storm in the wrong place (2024-04-30). "together" is the one to use: the mean of the
two kinds, or "+ physical" when that one sees more danger.
A gauge upstream that goes silent is estimated from the others, never read as a calm river.
Run: python -m research.hybrid <processes> [broken]   (writes data/hybrid-<gauge>-past.npz; broken only prints,
with the main gauge upstream of each town switched off in the years of test)
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from pipeline.towns import LEVELS
from research.headwaters import basin
from research.trial import HOURS, TOWNS, YEARS, score, table

MAIN = {"86510000": 0, "86720000": 2, "86879300": 2, "87170000": 1, "87270000": 1}  # the gauge upstream that says most, for the exam without it
NAMES = ("+ physical", "+ river", "river + trees", "river alone", "together")
MOMENTS = ((4, 12), (6, 12), (8, 12), (8, 6), (10, 6), (12, 6))  # hours of 2023-09-04 and how far ahead


def complete(x: np.ndarray, train: np.ndarray, gauges: list[list[int]], usual: np.ndarray) -> np.ndarray:
    """Fills what a silent gauge would say from everything else known at that hour. The usual value would mean a calm river."""
    gone = np.isnan(x)
    full = np.where(gone, usual, x)
    middle, spread, some = full[train].mean(0), full[train].std(0) + 1e-6, np.flatnonzero(train)[::3]
    for _ in range(2):  # twice, so that two silent gauges do not read each other as calm
        for mine in gauges:
            silent = gone[:, mine].any(1)
            heard = some[~silent[some]]
            if not silent.any() or len(heard) < 1000:
                continue
            rest = np.setdiff1d(np.arange(x.shape[1]), mine)
            line = Ridge(100).fit((full[np.ix_(heard, rest)] - middle[rest]) / spread[rest], full[np.ix_(heard, mine)])
            told = line.predict((full[np.ix_(silent, rest)] - middle[rest]) / spread[rest])
            full[np.ix_(silent, mine)] = np.where(gone[np.ix_(silent, mine)], told, full[np.ix_(silent, mine)])
    return full


def fit(job: tuple) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Learns the rise from `base` in the years before the test. Returns the hours tested, the middle and the high side."""
    x, base, truth, year, test_year, flood, gauges, dead = job
    known, change = ~np.isnan(base), truth - base
    # Quiet hours teach nothing about floods: keep the busiest half and every rise.
    busy = np.nan_to_num(x).max(1)
    train = known & ~np.isnan(truth) & (year < test_year)
    train &= (busy > np.quantile(busy[year < test_year], 0.5)) | (change > 50)
    test = known & (year == test_year)
    if dead:  # exam with a broken gauge: it is there to learn from and silent in the test
        x = x.copy()
        x[np.ix_(test, dead)] = np.nan
    weight = 1 + 4 * (truth > flood - 300) + 4 * (np.nan_to_num(change) > 300)
    full = complete(x, train, gauges, np.nan_to_num(np.nanmedian(x[train], axis=0)))
    line = make_pipeline(StandardScaler(), Ridge(300)).fit(full[train], change[train], ridge__sample_weight=weight[train])
    # Gauges die in the worst floods: one hour in three is seen again with some of them switched off.
    dice = np.random.default_rng(0)
    again = np.flatnonzero(train)[dice.random(train.sum()) < 0.35]
    off = x[again].copy()
    for mine in gauges:
        off[np.ix_(dice.random(len(off)) < 0.5, mine)] = np.nan
    seen, rise, heavy = np.vstack([x[train], off]), np.append(change[train], change[again]), np.append(weight[train], weight[again])
    options = {"max_iter": 150, "learning_rate": 0.07, "min_samples_leaf": 30, "l2_regularization": 5, "random_state": 0}
    trees = HistGradientBoostingRegressor(**options).fit(seen, rise, sample_weight=heavy)
    high = HistGradientBoostingRegressor(loss="quantile", quantile=0.9, **options).fit(seen, rise, sample_weight=heavy)
    # The line goes on beyond the record; the trees correct what it leaves.
    straight = line.predict(full[test])
    middle = base[test] + (straight + trees.predict(x[test])) / 2
    return test, middle, np.maximum(middle, base[test] + np.maximum(straight, high.predict(x[test])))


class Town:
    """Everything known about one town, hour by hour."""

    def __init__(self, code: str) -> None:
        self.code, self.line = code, LEVELS[code][2]
        data, groups = table(code)
        self.data, water = basin(data, code)
        self.columns = [c for g in ("river", "upstream", "rain", "speeding up", "dams", "dams speeding up") for c in groups.get(g, [])] + water
        self.x = self.data.select(self.columns).to_numpy().astype(float)
        self.gauges = [[i for i, name in enumerate(self.columns) if gauge in name] for gauge in TOWNS[code][1]]
        self.now, self.level = self.x[:, 0], self.data["truth"].to_numpy().astype(float)
        self.year = self.data["at"].dt.year().to_numpy()
        self.before = np.load(f"data/physical-{code}.npz")
        self.river = np.load(f"data/river-{code}.npz")
        self.years = [y for y in YEARS if f"past|{y}|now" in self.river]
        with np.load("data/network.npz") as saved:
            coming = saved["coming"][:, list(saved["codes"]).index(code)].astype(float)
        fall = np.append(0, np.cumsum(coming))
        here = np.arange(1, len(coming) + 1)
        self.coming = np.column_stack([fall[np.minimum(here + n, len(coming))] - fall[here] for n in (6, 12, 24)])

    def physical(self, year: int, hours: int) -> np.ndarray:
        """What the first physical model said, with no more rain."""
        now, top, ahead = (self.before[f"past|{year}|{k}"].astype(float) for k in ("now", "top", f"h{hours}"))
        return np.column_stack([ahead - self.now, ahead - now, now - self.now, top - self.now, top])

    def flood(self, year: int, hours: int) -> tuple[np.ndarray, np.ndarray]:
        """What the new physical model said, for each guess of the rain to come, and its likely level."""
        said = {k: self.river[f"past|{year}|{k}"].astype(float) for k in ["now", *[f"{w}{e}" for w in (f"h{hours}", "top") for e in ("", "f", "m", "k")]]}
        # Where the river is now is known: only the rise is taken from the model.
        parts = [said["now"] - self.now] + [v - self.now for k, v in said.items() if k != "now"] + [said["topm"], said["topk"]]
        return np.column_stack(parts), said[f"h{hours}m"]


def main() -> None:
    towns, jobs, broken = {code: Town(code) for code in TOWNS}, {}, "broken" in sys.argv
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 5) as pool:
        for code, town in towns.items():
            for year in town.years:
                for hours in HOURS:
                    truth = town.data["truth"].shift(-hours).to_numpy().astype(float)
                    rises, likely = town.flood(year, hours)
                    more = np.hstack([town.x, rises, town.coming])
                    start = np.where(np.isnan(town.now), np.nan, likely)
                    for name, x, base in (("+ physical", np.hstack([town.x, town.physical(year, hours)]), town.now),
                                          ("+ river", more, town.now), ("river + trees", more, start)):
                        jobs[name, code, year, hours] = pool.submit(fit, (x, base, truth, town.year, year, town.line, town.gauges, town.gauges[MAIN[code]] if broken else None))
        answers = {key: job.result() for key, job in jobs.items()}
    for code, town in towns.items():
        print(f"== {TOWNS[code][0]}")
        said = {name: {h: np.full((2, len(town.now)), np.nan) for h in HOURS} for name in NAMES}
        for (name, place, year, hours), (test, middle, top) in answers.items():
            if place == code:
                said[name][hours][:, test] = middle, top
                here = (town.year == year) & ~np.isnan(town.now)
                said["river alone"][hours][:, here] = [town.river[f"past|{year}|h{hours}{end}"][here] for end in "mk"]
        said["together"] = {h: np.fmax((said["+ river"][h] + said["river + trees"][h]) / 2, said["+ physical"][h]) for h in HOURS}
        if not broken:
            np.savez(f"data/hybrid-{code}-past.npz", **{f"{name}|{h}": pair for name, pairs in said.items() for h, pair in pairs.items()})
        start = town.data["at"].to_list().index(datetime(2023, 9, 4))
        for name, pairs in said.items():
            print(f"{'past':12} {name:15} {score(town.data, [tuple(pairs[h]) for h in HOURS], town.line, YEARS[0])}")
            told = [f"{t}>{t + h}h {pairs[h][0][start + t] / 100:.1f} to {pairs[h][1][start + t] / 100:.1f} ({town.level[start + t + h] / 100:.1f})" for t, h in MOMENTS]
            print("      04/09", " | ".join(told))


if __name__ == "__main__":
    main()
