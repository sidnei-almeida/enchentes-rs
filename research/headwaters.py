"""Does the rain over the whole basin show a flood before the river does?

Satellite rain reaches us five hours late, so each hour only uses what was published by then;
the last hours come from the rain gauges. The water that runs off grows with how wet the soil was.
Two ways of testing: "past" learns only from earlier years; "other years" learns from every year
but the one tested, which is how today's model would meet a new flood.
Run: python -m research.headwaters <gauge>
"""
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import polars as pl
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from pipeline.towns import LEVELS
from research.trial import HOURS, TOWNS, YEARS, score, table

LATE = 5
BANDS = ("near", "middle", "upper", "far")


def basin(data: pl.DataFrame, code: str) -> tuple[pl.DataFrame, list[str]]:
    """Adds rain by band and the runoff it makes, as known at each hour."""
    rain = pl.read_parquet("data/basin-rain.parquet").filter(code=code).drop("code").unique("at")
    bands = [b for b in BANDS if rain[b].drop_nulls().len()]
    rain = data.select("at").join(rain, on="at", how="left").sort("at")
    # Wetness before the storm: rain of the past weeks, losing 5% a day, seen from a day earlier.
    decay = 1 - 0.95 ** (1 / 24)
    wet = [(pl.col(b).fill_null(0).ewm_mean(alpha=decay, adjust=False) / decay).shift(24).alias(f"wet{b}") for b in bands]
    rain = rain.with_columns(wet)
    out = []
    for b in bands:
        storm = pl.col(b).fill_null(0).rolling_sum(48, min_samples=1)
        # Soil Conservation Service formula: the first rain is held, and wet soil holds less.
        room = (180 - pl.col(f"wet{b}")).clip(30)
        runoff = pl.when(storm > 0.2 * room).then((storm - 0.2 * room) ** 2 / (storm + 0.8 * room)).otherwise(0.0)
        out += [pl.col(b).fill_null(0).rolling_sum(n, min_samples=1).shift(LATE).alias(f"{b}_{n}") for n in (6, 12, 24, 48)]
        out += [runoff.shift(LATE).alias(f"runoff_{b}"), (runoff - runoff.shift(12)).shift(LATE).alias(f"runoff_{b}_12"),
                pl.col(f"wet{b}").shift(LATE)]
    columns = [e.meta.output_name() for e in out]
    return pl.concat([data, rain.select(out)], how="horizontal"), columns


def fit(job: tuple) -> tuple[int, int, str, np.ndarray, np.ndarray, np.ndarray]:
    x, now, truth, year, hours, test_year, mode, flood = job
    known = ~np.isnan(now)
    train = known & ~np.isnan(truth) & ((year < test_year) if mode == "past" else (year != test_year))
    # Quiet hours teach nothing about floods: keep the ones with rain, a high river or a rise.
    rainy = np.nan_to_num(x).max(1) > np.nanquantile(np.nan_to_num(x).max(1), 0.5)
    train &= rainy | (truth - now > 50)
    test = known & (year == test_year)
    change = truth - now
    weight = 1 + 4 * (truth > flood - 300) + 4 * (np.nan_to_num(change) > 300)
    fill = np.nan_to_num(np.nanmedian(x[train], axis=0))
    ready = np.where(np.isnan(x), fill, x)
    line = make_pipeline(StandardScaler(), Ridge(300)).fit(ready[train], change[train], ridge__sample_weight=weight[train])
    options = {"max_iter": 150, "learning_rate": 0.07, "min_samples_leaf": 30, "l2_regularization": 5, "random_state": 0}
    trees = HistGradientBoostingRegressor(**options).fit(x[train], change[train], sample_weight=weight[train])
    # The line goes on beyond the record; the trees correct what it leaves.
    high = HistGradientBoostingRegressor(loss="quantile", quantile=0.9, **options).fit(x[train], change[train], sample_weight=weight[train])
    straight = line.predict(ready[test])
    middle = now[test] + (straight + trees.predict(x[test])) / 2
    top = np.maximum(middle, now[test] + np.maximum(straight, high.predict(x[test])))
    return hours, test_year, mode, test, middle, top


def main() -> None:
    code = sys.argv[1]
    data, groups = table(code)
    data, water = basin(data, code)
    flood = LEVELS[code][2]
    old = [c for g in ("river", "upstream", "rain", "speeding up") for c in groups[g]]
    if "dams" in groups:
        old += groups["dams"] + groups["dams speeding up"]
    now = data[old[0]].to_numpy().astype(float)
    year = data["at"].dt.year().to_numpy()
    sets = {"without basin rain": old, "with basin rain": old + water}
    jobs, names = [], []
    for name, columns in sets.items():
        x = data.select(columns).to_numpy().astype(float)
        for hours in HOURS:
            truth = data["truth"].shift(-hours).to_numpy().astype(float)
            for mode in ("past", "other years"):
                for test_year in YEARS:
                    if mode == "past" and ((truth - now)[year < test_year] > 50).sum() < 200:
                        continue
                    jobs.append((x, now, truth, year, hours, test_year, mode, flood))
                    names.append(name)
    blank = lambda: [np.full(len(now), np.nan), np.full(len(now), np.nan)]  # noqa: E731
    found = {}
    with ProcessPoolExecutor(int(sys.argv[2]) if len(sys.argv) > 2 else 4) as pool:
        for name, (hours, _, mode, test, middle, top) in zip(names, pool.map(fit, jobs), strict=True):
            pair = found.setdefault((mode, name), {}).setdefault(hours, blank())
            pair[0][test], pair[1][test] = middle, top
    print(f"== {TOWNS[code][0]}")
    at = {t: i for i, t in enumerate(data["at"].to_list())}
    from datetime import datetime
    level = data["truth"].to_numpy().astype(float)
    for (mode, name), pairs in sorted(found.items(), reverse=True):
        print(f"{mode:12} {name:20} {score(data, [tuple(pairs[h]) for h in HOURS], flood, YEARS[0])}")
        if code == "86510000":
            for start, h in ((4, 12), (6, 12), (8, 12), (8, 6), (10, 6), (12, 6)):
                i = at[datetime(2023, 9, 4, start)]
                print(f"      04/09 {start:02}h for {start + h}h: {pairs[h][0][i] / 100:5.1f} to {pairs[h][1][i] / 100:5.1f} m, came {level[i + h] / 100:.1f}")


if __name__ == "__main__":
    main()
