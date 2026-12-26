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

from pipeline.bed import known
from pipeline.towns import LEVELS
from research.headwaters import basin
from research.trial import HOURS, TOWNS, YEARS, score, table

MAIN = {"86510000": 0, "86720000": 2, "86879300": 2, "87170000": 1, "87270000": 1, "87160000": 0}  # the gauge upstream that says most, for the exam without it
NAMES = ("+ physical", "+ river", "river + trees", "river alone", "together")
MOMENTS = ((4, 12), (6, 12), (8, 12), (8, 6), (10, 6), (12, 6))  # hours of 2023-09-04 and how far ahead


class Filling:
    """What a silent gauge would say, from everything else known at that hour. The usual value would mean a calm river."""

    def __init__(self, x: np.ndarray, train: np.ndarray, gauges: list[list[int]], usual: np.ndarray) -> None:
        self.usual, self.lines = usual, []
        gone = np.isnan(x)
        full = np.where(gone, usual, x)
        self.middle, self.spread, some = full[train].mean(0), full[train].std(0) + 1e-6, np.flatnonzero(train)[::3]
        for _ in range(2):  # twice, so that two silent gauges do not read each other as calm
            for mine in gauges:
                heard = some[~gone[np.ix_(some, mine)].any(1)]
                if len(heard) < 1000:
                    continue
                rest = np.setdiff1d(np.arange(x.shape[1]), mine)
                line = Ridge(100).fit((full[np.ix_(heard, rest)] - self.middle[rest]) / self.spread[rest], full[np.ix_(heard, mine)])
                self.lines.append((mine, rest, line))
                self.tell(full, gone, *self.lines[-1])

    def tell(self, full: np.ndarray, gone: np.ndarray, mine: list[int], rest: np.ndarray, line: Ridge) -> None:
        silent = gone[:, mine].any(1)
        if silent.any():
            told = line.predict((full[np.ix_(silent, rest)] - self.middle[rest]) / self.spread[rest])
            full[np.ix_(silent, mine)] = np.where(gone[np.ix_(silent, mine)], told, full[np.ix_(silent, mine)])

    def __call__(self, x: np.ndarray) -> np.ndarray:
        gone = np.isnan(x)
        full = np.where(gone, self.usual, x)
        for line in self.lines:
            self.tell(full, gone, *line)
        return full


class Model:
    """The rise learned from the hours of training: a line that goes on beyond the record, and trees that correct it."""

    def __init__(self, x: np.ndarray, change: np.ndarray, train: np.ndarray, weight: np.ndarray, gauges: list[list[int]],
                 groups: list[list[int]] | None = None, dice: np.random.Generator | None = None) -> None:
        dice = dice or np.random.default_rng(0)
        self.fill = Filling(x, train, groups or gauges, np.nan_to_num(np.nanmedian(x[train], axis=0)))
        self.line = make_pipeline(StandardScaler(), Ridge(300)).fit(self.fill(x[train]), change[train], ridge__sample_weight=weight[train])
        # Gauges die in the worst floods: one hour in three is seen again with some of them switched off.
        again = np.flatnonzero(train)[dice.random(train.sum()) < 0.35]
        off = x[again].copy()
        for mine in gauges:
            off[np.ix_(dice.random(len(off)) < 0.5, mine)] = np.nan
        seen, rise, heavy = np.vstack([x[train], off]), np.append(change[train], change[again]), np.append(weight[train], weight[again])
        options = {"max_iter": 150, "learning_rate": 0.07, "min_samples_leaf": 30, "l2_regularization": 5, "random_state": 0}
        self.trees = HistGradientBoostingRegressor(**options).fit(seen, rise, sample_weight=heavy)
        self.high = HistGradientBoostingRegressor(loss="quantile", quantile=0.9, **options).fit(seen, rise, sample_weight=heavy)

    def __call__(self, x: np.ndarray, base: np.ndarray) -> np.ndarray:
        """The middle and the high side of the level."""
        straight = self.line.predict(self.fill(x))
        middle = base + (straight + self.trees.predict(x)) / 2
        return np.stack([middle, np.maximum(middle, base + np.maximum(straight, self.high.predict(x)))])


def learn(x: np.ndarray, base: np.ndarray, truth: np.ndarray, year: np.ndarray, test_year: int, flood: int, gauges: list[list[int]]) -> Model:
    """Learns the rise from `base` in the years before the test."""
    change = truth - base
    # Quiet hours teach nothing about floods: keep the busiest half and every rise.
    busy = np.nan_to_num(x).max(1)
    train = ~np.isnan(base) & ~np.isnan(truth) & (year < test_year)
    train &= (busy > np.quantile(busy[year < test_year], 0.5)) | (change > 50)
    return Model(x, change, train, 1 + 4 * (truth > flood - 300) + 4 * (np.nan_to_num(change) > 300), gauges)


def fit(job: tuple) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Returns the hours tested, the middle and the high side."""
    x, base, truth, year, test_year, flood, gauges, dead = job
    test = ~np.isnan(base) & (year == test_year)
    model = learn(x, base, truth, year, test_year, flood, gauges)
    asked = x[test].copy()
    if dead:  # exam with a broken gauge: it is there to learn from and silent in the test
        asked[:, dead] = np.nan
    return test, *model(asked, base[test])


class Town:
    """Everything known about one town, hour by hour."""

    def __init__(self, code: str, river: dict | None = None, before: dict | None = None, bed: int | None = None) -> None:
        self.code, self.line = code, LEVELS[code][2]
        data, groups = table(code, bed)
        self.data, water = basin(data, code)
        self.columns = [c for g in ("river", "upstream", "rain", "speeding up", "dams", "dams speeding up") for c in groups.get(g, [])] + water
        self.x = self.data.select(self.columns).to_numpy().astype(float)
        self.gauges = [[i for i, name in enumerate(self.columns) if gauge in name] for gauge in TOWNS[code][1]]
        self.now, self.level = self.x[:, 0], self.data["truth"].to_numpy().astype(float)
        self.year = self.data["at"].dt.year().to_numpy()
        self.before = np.load(f"data/physical-{code}.npz") if before is None else before
        self.river = np.load(f"data/river-{code}.npz") if river is None else river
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
                bed = known(code, year)
                town = Town(code, bed=bed) if bed else towns[code]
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
