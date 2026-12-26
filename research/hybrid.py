"""The usual model, the physical one, and a specialist in violent rises that learns from every town.

The specialist only speaks when the rain already known, or the physical model, points to a large rise.
It measures each river against its own size, so a flood in one valley teaches the others.
Run: python -m research.hybrid <processes>
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime

import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from pipeline.towns import LEVELS
from research.headwaters import basin, fit
from research.physical import LAND
from research.trial import HOURS, TOWNS, YEARS, score, table

PLACES = tuple(TOWNS)
MODES = ("past",)  # learning from later years was never honest


class Town:
    """Everything known about one town, hour by hour."""

    def __init__(self, code: str) -> None:
        self.code, self.flood = code, LEVELS[code][2]
        data, groups = table(code)
        self.data, water = basin(data, code)
        self.columns = [c for g in ("river", "upstream", "rain", "speeding up", "dams", "dams speeding up") for c in groups.get(g, [])] + water
        self.x = self.data.select(self.columns).to_numpy().astype(float)
        self.now, self.level = self.x[:, 0], self.data["truth"].to_numpy().astype(float)
        self.year = self.data["at"].dt.year().to_numpy()
        self.saved = np.load(f"data/physical-{code}.npz")
        # The usual level comes from the years before the first test, or the specialist would know the future.
        usual = np.nanmedian(self.now[self.year < min(int(k.split("|")[1]) for k in self.saved)])
        self.size = self.flood - usual
        area = np.array([a for _, a, _ in LAND[code]], float)
        fallen = {n: self.data.select([f"{b}_{n}" for b, _, _ in LAND[code]]).to_numpy().astype(float) @ area / area.sum() for n in (6, 12, 24, 48)}
        nearest = TOWNS[code][1][-1]
        pick = self.data.select(*[f"rise{code}_{n}" for n in (1, 3, 6)], *[f"rise{nearest}_{n}" for n in (1, 3, 6)]).to_numpy().astype(float)
        rain = self.data.select("rain_1", "rain_3", "rain_6", "rain_12", "rain_24").to_numpy().astype(float)
        self.shared = np.column_stack([(self.now - usual) / self.size, pick / self.size, *fallen.values(), rain])
        with np.load("data/network.npz") as saved:
            coming = saved["coming"][:, list(saved["codes"]).index(code)].astype(float)
        fall = np.append(0, np.cumsum(coming))
        here = np.arange(1, len(coming) + 1)
        self.coming = np.column_stack([fall[np.minimum(here + n, len(coming))] - fall[here] for n in (6, 12, 24)])
        self.wet = np.maximum(np.nan_to_num(rain[:, 4]), np.nan_to_num(fallen[24]))

    def physical(self, mode: str, year: int, hours: int, forecast: bool = False) -> np.ndarray:
        """What the physical model said, with or without the rain still to fall."""
        end = "f" if forecast else ""
        said = {k: self.saved[f"{mode}|{year}|{k}"].astype(float) for k in ("now", f"top{end}", f"h{hours}{end}")}
        ahead, top = said[f"h{hours}{end}"], said[f"top{end}"]
        return np.column_stack([ahead - self.now, ahead - said["now"], said["now"] - self.now, top - self.now, top])

    def years(self, mode: str) -> list[int]:
        return [y for y in YEARS if f"{mode}|{y}|now" in self.saved]


def specialist(job: tuple) -> tuple[np.ndarray, np.ndarray]:
    """Trees and a line over the violent hours of every town; returns the rise and its high side."""
    x, y, weight, ask = job
    fill = np.nan_to_num(np.nanmedian(x, axis=0))
    x, ask = np.where(np.isnan(x), fill, x), np.where(np.isnan(ask), fill, ask)
    line = make_pipeline(StandardScaler(), Ridge(50)).fit(x, y, ridge__sample_weight=weight)
    trees = ExtraTreesRegressor(300, min_samples_leaf=8, max_features=0.5, random_state=0).fit(x, y - line.predict(x), sample_weight=weight)
    straight = line.predict(ask)
    each = np.stack([tree.predict(ask) for tree in trees.estimators_])
    left = np.quantile(y - line.predict(x) - trees.predict(x), 0.9)
    return straight + each.mean(0), straight + np.quantile(each, 0.8, axis=0) + left


def main() -> None:
    towns = {code: Town(code) for code in PLACES}
    usual, special = {}, {}
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 5) as pool:
        for code, town in towns.items():
            for mode in MODES:
                for year in town.years(mode):
                    for hours in HOURS:
                        truth = town.data["truth"].shift(-hours).to_numpy().astype(float)
                        physical = town.physical(mode, year, hours)
                        told = town.physical(mode, year, hours, forecast=True)
                        for name, x in (("+ physical", np.hstack([town.x, physical])), ("+ forecast", np.hstack([town.x, told, town.coming]))):
                            usual[mode, name, code, year, hours] = pool.submit(fit, (x, town.now, truth, town.year, hours, year, mode, town.flood))
        for mode in MODES:
            for year in YEARS:
                for hours in HOURS:
                    xs, ys, ws, asks, marks = [], [], [], [], []
                    for code, town in towns.items():
                        if year not in town.years(mode):
                            continue
                        physical = town.physical(mode, year, hours, forecast=True) / town.size
                        x = np.column_stack([town.shared, physical[:, :4], town.coming])
                        violent = ~np.isnan(town.now) & ((town.wet > 60) | (physical[:, 3] > 0.4))
                        rise = (town.data["truth"].shift(-hours).to_numpy().astype(float) - town.now) / town.size
                        learn = violent & ~np.isnan(rise) & ((town.year < year) if mode == "past" else (town.year != year))
                        ask = violent & (town.year == year)
                        xs.append(x[learn])
                        ys.append(rise[learn])
                        ws.append(1 + 5 * np.clip(rise[learn], 0, 1))
                        asks.append(x[ask])
                        marks.append((code, ask))
                    if asks and sum(map(len, asks)):
                        special[mode, year, hours] = marks, pool.submit(specialist, (np.vstack(xs), np.concatenate(ys), np.concatenate(ws), np.vstack(asks)))
        answers = {key: job.result() for key, job in usual.items()}
        violent = {key: (marks, job.result()) for key, (marks, job) in special.items()}
    for code, town in towns.items():
        print(f"== {TOWNS[code][0]}")
        for mode in MODES:
            lines = {name: {h: (np.full(len(town.now), np.nan), np.full(len(town.now), np.nan)) for h in HOURS}
                     for name in ("+ physical", "+ forecast", "+ specialist", "physical alone")}
            for year in town.years(mode):
                for hours in HOURS:
                    for name in ("+ physical", "+ forecast"):
                        *_, test, middle, top = answers[mode, name, code, year, hours]
                        lines[name][hours][0][test], lines[name][hours][1][test] = middle, top
                    here = town.year == year
                    said = town.saved[f"{mode}|{year}|h{hours}f"]
                    for side in (0, 1):
                        lines["physical alone"][hours][side][here] = said[here]
                        lines["+ specialist"][hours][side][here] = lines["+ forecast"][hours][side][here]
                    if (mode, year, hours) in violent:
                        marks, found = violent[mode, year, hours]
                        start = 0
                        for place, ask in marks:
                            stop = start + ask.sum()
                            if place == code:
                                for side in (0, 1):
                                    lines["+ specialist"][hours][side][ask] = town.now[ask] + found[side][start:stop] * town.size
                            start = stop
            at = {t: i for i, t in enumerate(town.data["at"].to_list())}
            np.savez(f"data/hybrid-{code}-{mode.split()[0]}.npz", **{f"{name}|{h}": np.stack(pair) for name, pairs in lines.items() for h, pair in pairs.items()})
            for name, pairs in lines.items():
                print(f"{mode:12} {name:15} {score(town.data, [pairs[h] for h in HOURS], town.flood, YEARS[0])}")
                if code != "86879300":
                    told = []
                    for start, h in ((4, 12), (6, 12), (8, 12), (8, 6), (10, 6), (12, 6)):
                        i = at[datetime(2023, 9, 4, start)]
                        told.append(f"{start}>{start + h}h {pairs[h][0][i] / 100:.1f} to {pairs[h][1][i] / 100:.1f} ({town.level[i + h] / 100:.1f})")
                    print("      04/09", " | ".join(told))


if __name__ == "__main__":
    main()
