"""Which data helps and which gets in the way, judged by alarms and not only by error.

Each year from 2021 is forecast by a model that only saw the years before it.
An alarm sounds when the high side of the forecast (4 in 5 chances of not being passed)
reaches the town's official flood level.
Run: python -m research.trial <gauge> [first year] [source ...]
"""
import os
import sys
from datetime import datetime

import numpy as np
import polars as pl
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from pipeline.bed import today
from pipeline.towns import LEVELS
from research.counting import floods, leads, wrong

TAQUARI_RAIN = ["86160000", "86472000", "86500000", "86510000", "86560000", "86720000", "86780000"]
CAI_RAIN = ["87150000", "87160000", "87163000", "87165001", "87168000", "87170000", "87230000"]
TOWNS = {
    "86510000": ("Muçum", ["86472000", "86472600", "86500000"], TAQUARI_RAIN, "taquari"),
    "86720000": ("Encantado", ["86472000", "86472600", "86510000"], TAQUARI_RAIN, "taquari"),
    "86879300": ("Estrela", ["86472000", "86510000", "86720000", "86780000"], TAQUARI_RAIN, "taquari"),
    "87170000": ("São Sebastião do Caí", ["87150000", "87160000", "87168000", "87230000"], CAI_RAIN, "cai"),
    "87160000": ("Nova Palmira", ["87150000", "87168000"], CAI_RAIN, "cai"),
    "87270000": ("Montenegro", ["87160000", "87170000", "87230000"], CAI_RAIN, "cai"),
}
HOURS = tuple(int(h) for h in os.environ.get("HOURS", "6 12").split())  # the official forecast speaks of 4, 6 and 10: see research/official.py
YEARS = range(2021, 2027)
LAST = datetime(2026, 12, 25)  # the last hour of the table; the live forecast moves it (pipeline/live.py)


def table(code: str, bed: int | None = None) -> tuple[pl.DataFrame, dict[str, list[str]]]:
    """One row an hour with what was known then, and the columns that each source brings.

    With `bed`, old readings are told as the gauges read today, on the bed known at the start of that year.
    """
    _, above, rain, valley = TOWNS[code]
    hourly = pl.read_parquet("data/hourly.parquet")
    grid = pl.DataFrame({"at": pl.datetime_range(pl.datetime(2018, 6, 1), LAST, "1h", eager=True)})

    def join(frame: pl.DataFrame, gauge: str, column: str) -> pl.DataFrame:
        part = today(gauge, bed, hourly.filter(code=gauge)).select("at", pl.col(column).alias(f"{column}{gauge}"))
        return frame.join(part, on="at", how="left")

    grid = join(grid, code, "truth")
    for gauge in [code, *above]:
        grid = join(grid, gauge, "level")
    for gauge in rain:
        grid = join(grid, gauge, "rain")
    columns = [f"rain{gauge}" for gauge in rain]
    grid = grid.with_columns(mean=pl.mean_horizontal(columns).fill_null(0), peak=pl.max_horizontal(columns).fill_null(0))
    groups: dict[str, list[pl.Expr]] = {}

    def level(gauge: str, steps: tuple[int, ...]) -> list[pl.Expr]:
        now = pl.col(f"level{gauge}").forward_fill(2)
        return [now.alias(f"now{gauge}")] + [(now - now.shift(n)).alias(f"rise{gauge}_{n}") for n in steps]

    groups["river"] = level(code, (1, 2, 3, 6, 12))
    groups["upstream"] = [e for gauge in above for e in level(gauge, (1, 3, 6))]
    groups["rain"] = [pl.col("mean").rolling_sum(n).alias(f"rain_{n}") for n in (1, 3, 6, 12, 24, 48)] + [
        pl.col("peak").rolling_sum(n).alias(f"peak_{n}") for n in (3, 12)]
    groups["wet soil"] = [pl.col("mean").rolling_sum(24 * n, min_samples=24).alias(f"wet_{n}") for n in (7, 15, 30)]
    day = pl.col("at").dt.ordinal_day() * 2 * np.pi / 365.25
    groups["season"] = [day.sin().alias("sin"), day.cos().alias("cos")]
    groups["silence"] = [pl.col(f"level{g}").is_null().cast(pl.Float64).rolling_sum(6).alias(f"silent{g}") for g in above]
    # A river that rises faster each hour: what the last three hours would become at the same growth.
    groups["speeding up"] = []
    for gauge in [code, *above]:
        now = pl.col(f"level{gauge}").forward_fill(2)
        last, before = now - now.shift(3), now.shift(3) - now.shift(6)
        growth = pl.when(last > 15).then((last / before.clip(10)).clip(0, 5)).when(last.is_not_null()).then(0.0)
        groups["speeding up"] += [growth.alias(f"growth{gauge}"), (growth * last).alias(f"next{gauge}")]
    if valley == "taquari":
        dams = pl.read_parquet("data/dams.parquet")
        groups["dams"] = []
        for i, dam in enumerate(sorted(dams["dam"].unique())):
            # The operator publishes about two hours late; three keeps the test on the safe side.
            part = dams.filter(dam=dam).select(pl.col("at").dt.offset_by("3h"), pl.col("out").alias(f"dam{i}"))
            grid = grid.join(part.unique("at"), on="at", how="left")
            now = pl.col(f"dam{i}").forward_fill(2)
            groups["dams"] += [now.alias(f"flow{i}"), (now - now.shift(3)).alias(f"flow{i}_3")]
            groups["dams speeding up"] = groups.get("dams speeding up", []) + [
                (now.clip(50).log() - now.shift(3).clip(50).log()).alias(f"burst{i}")]
    index = [line.split() for line in open("data/oni.txt").read().splitlines()[1:] if line.strip()]
    middle = {s: m for m, s in enumerate(["DJF", "JFM", "FMA", "MAM", "AMJ", "MJJ", "JJA", "JAS", "ASO", "SON", "OND", "NDJ"], 1)}
    # The three-month mean is known two months after its middle month.
    nino = pl.DataFrame([(int(y), middle[s], float(v)) for s, y, _, v in index], schema=["y", "m", "nino"], orient="row")
    grid = grid.with_columns(y=pl.col("at").dt.offset_by("-2mo").dt.year().cast(pl.Int64),
                             m=pl.col("at").dt.offset_by("-2mo").dt.month().cast(pl.Int64))
    grid = grid.join(nino, on=["y", "m"], how="left").sort("at")
    groups["el nino"] = [pl.col("nino").forward_fill().alias("nino_now")]
    ahead = pl.read_parquet("data/rain-forecast.parquet").filter(valley=valley).drop("valley")
    grid = grid.join(ahead.select("at", forecast=pl.mean_horizontal(pl.exclude("at"))), on="at", how="left").sort("at")
    groups["rain forecast"] = [pl.col("forecast").rolling_sum(n).shift(-n).alias(f"ahead_{n}") for n in (6, 12, 24)]
    out = grid.select("at", pl.col(f"truth{code}").alias("truth"), *[e for group in groups.values() for e in group])
    return out, {name: [e.meta.output_name() for e in group] for name, group in groups.items()}


def predict(data: pl.DataFrame, columns: list[str], hours: int, flood: float, since: int = YEARS[0],
            dead: tuple[str, ...] = ()) -> tuple[np.ndarray, np.ndarray]:
    """Middle and high side of the level some hours ahead, for every hour since a year.

    The columns in `dead` are there to learn from and gone in the test, like a gauge that breaks.
    """
    x = data.select(columns).to_numpy().astype(float)
    broken = x.copy()
    broken[:, [columns.index(c) for c in dead]] = np.nan
    now, truth = data[columns[0]].to_numpy(), data["truth"].shift(-hours).to_numpy()
    year = data["at"].dt.year().to_numpy()
    known = ~np.isnan(now.astype(float))
    wet = known & ((now > np.nanquantile(now.astype(float), 0.5)) | (np.nan_to_num(data["rain_24"].to_numpy()) > 5))
    middle, high = np.full(len(now), np.nan), np.full(len(now), np.nan)
    for test_year in range(since, YEARS[-1] + 1):
        train = wet & (year < test_year) & ~np.isnan(truth)
        test = known & (year == test_year)
        change = (truth - now)[train]
        if (change > 50).sum() < 200:  # too few rises to learn from
            continue
        weight = 1 + 4 * (truth[train] > flood - 300)
        fill = np.nan_to_num(np.nanmedian(np.where(np.isnan(x[train]), np.nan, x[train]), axis=0))
        scale = StandardScaler().fit(np.where(np.isnan(x[train]), fill, x[train]))

        def ready(rows: np.ndarray, fill: np.ndarray = fill, scale: StandardScaler = scale) -> np.ndarray:
            return scale.transform(np.where(np.isnan(rows), fill, rows))

        line = Ridge(300).fit(ready(x[train]), change, sample_weight=weight)
        options = {"max_iter": 120, "learning_rate": 0.08, "min_samples_leaf": 40, "l2_regularization": 5, "random_state": 0}
        trees = HistGradientBoostingRegressor(**options).fit(x[train], change, sample_weight=weight)
        top = HistGradientBoostingRegressor(loss="quantile", quantile=0.8, **options).fit(x[train], change, sample_weight=weight)
        straight = line.predict(ready(broken[test]))
        middle[test] = now[test] + (straight + trees.predict(broken[test])) / 2
        rising = truth[train] - now[train] > 50
        spread = np.quantile((change - line.predict(ready(x[train])))[rising], 0.8)
        high[test] = now[test] + (straight + np.where(straight > 50, spread, 0) + top.predict(broken[test])) / 2
    return middle, high


def score(data: pl.DataFrame, forecasts: list[tuple[np.ndarray, np.ndarray]], flood: float, since: int) -> str:
    truth = data["truth"].to_numpy().astype(float)
    year = data["at"].dt.year().to_numpy()
    late = (year >= since) & np.isin(year, np.unique(year[~np.isnan(forecasts[0][0])]))
    errors = []
    for hours, (middle, _) in zip(HOURS, forecasts, strict=True):
        then = data["truth"].shift(-hours).to_numpy().astype(float)
        rising = late & (then - truth >= 100) & (then > flood - 400)
        errors.append(f"{np.nanmean(np.abs(middle - then)[rising]):3.0f} ({np.nanmean((middle - then)[rising]):+4.0f})")
    parts = []
    for side in (0, 1):
        alarm = late & np.logical_or.reduce([np.nan_to_num(f[side], nan=-1e9) >= flood for f in forecasts])
        level = np.where(late, truth, np.nan)
        hits, silent = floods(level, flood)
        hours = leads(alarm, hits)
        false, close, unknown = wrong(level, alarm, flood, 100)
        good = [n for n in hours if n >= 3]
        parts.append(f"{len(good):2}/{len(hits):<2} lead {np.median(hours) if hours else 0:4.1f} h, false {false:2} ({close} close{f', {unknown} unknown' if unknown else ''})"
                     + (f", {silent} with the gauge silent" if silent and not side else ""))
    return f"{errors[0]} | {errors[1]} | {parts[0]} | {parts[1]}"


def main() -> None:
    code, since, only = sys.argv[1], int((sys.argv[2:] or [YEARS[0]])[0]), sys.argv[3:]
    data, groups = table(code)
    flood = LEVELS[code][2]
    base = ["river", "upstream", "rain"]
    print(f"== {TOWNS[code][0]}\n{'':24}   6 h (bias) | 12 h (bias) | alarm by the middle: caught 3 h+ before | alarm by the high side")
    trials = {"river": ["river"], "+ upstream": base[:2], "+ rain = base": base}
    trials |= {f"base + {name}": [*base, name] for name in groups if name not in base}
    for name, chosen in trials.items():
        if only and name.removeprefix("base + ") not in only:
            continue
        columns = [c for group in chosen for c in groups[group]]
        print(f"{name:24} {score(data, [predict(data, columns, h, flood, since) for h in HOURS], flood, since)}", flush=True)


if __name__ == "__main__":
    main()
