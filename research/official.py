"""Puts our forecast beside the official one, that of the Brazilian Geological Survey (SGB).

Same town, same hour of the readings, same hours ahead, same gauge: every forecast written in a bulletin since 2022
against what our models said at that hour, trained only on the years before, and against saying that the river stays
where it is. The survey works live, with gauges failing; ours is an exam done afterwards on the readings as they are kept.
Needs `python -m pipeline.official` and research/physical.py, river.py and hybrid.py run with HOURS="4 6 10 12".
Writes reports/metrics/official-*.csv. Run: python -m research.official
"""
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path

import numpy as np
import polars as pl

from pipeline.towns import LEVELS
from research.counting import floods
from research.trial import TOWNS, table

OUT = Path("reports/metrics")
SAME = 20  # cm: further than this from our reading, the bulletin speaks of another gauge or another hour
STORM = timedelta(days=4)  # without bulletins, the next one is another storm
RISING = 50  # cm
BEFORE = 48  # hours before a flood in which a bulletin is looked for
DRAWS = 4000


def between(level: np.ndarray, hour: np.ndarray, part: np.ndarray) -> np.ndarray:
    """The level at a fraction of an hour: a few bulletins are of half past."""
    here, there = level[np.minimum(hour, len(level) - 1)], level[np.minimum(hour + 1, len(level) - 1)]
    return np.where(part == 0, here, here + (there - here) * part)


def beside(code: str, said: pl.DataFrame) -> pl.DataFrame:
    """Every official forecast of a town with what came and what ours said."""
    mine = said.filter(pl.col("code") == code).drop_nulls("forecast").sort("at")
    (start, *_), level = hours(code)
    with np.load(f"data/hybrid-{code}-past.npz") as saved:
        ours = {h: saved[f"together|{h}"] for h in (4, 6, 10)}
    at, ahead = mine["at"].to_list(), mine["ahead"].to_numpy()
    hour = np.array([int((a - start).total_seconds() // 3600) for a in at])
    part = np.array([a.minute / 60 for a in at])
    middle, high = (np.array([ours[h][side][i] for h, i in zip(ahead, hour, strict=True)]) for side in (0, 1))
    line = LEVELS[code][2]
    storm = np.cumsum([i == 0 or b - a > STORM for i, (a, b) in enumerate(zip([at[0], *at], at))])
    return mine.with_columns(
        reading=between(level, hour, part), came=between(level, hour + ahead, part), ours=middle, ours_high=high,
        flood=pl.lit(float(line)), storm=pl.lit(code[:2] + "-") + pl.Series(storm).cast(pl.String), town=pl.lit(TOWNS[code][0]),
    )


@cache
def hours(code: str) -> tuple[list[datetime], np.ndarray]:
    """The clock of the models and the level at each hour."""
    data, _ = table(code)
    return data["at"].to_list(), data["truth"].to_numpy().astype(float)


def summary(pairs: pl.DataFrame, title: str, where: str) -> dict:
    came = pairs["came"].to_numpy()
    miss = {name: np.abs(pairs[column].to_numpy() - came) for name, column in (("official", "forecast"), ("ours", "ours"), ("stays", "now"))}
    # Bulletins of one storm resemble each other: whole storms are drawn again, not bulletins.
    groups = [np.flatnonzero(pairs["storm"].to_numpy() == s) for s in pairs["storm"].unique().sort()]
    dice, gain = np.random.default_rng(0), miss["official"] - miss["ours"]
    sums, sizes = np.array([gain[g].sum() for g in groups]), np.array([len(g) for g in groups])
    drawn = dice.integers(len(groups), size=(DRAWS, len(groups)))
    means = sums[drawn].sum(1) / sizes[drawn].sum(1)
    return {"where": where, "which": title, "forecasts": len(pairs), "storms": len(groups),
            **{f"{name}_mean_cm": round(float(m.mean()), 1) for name, m in miss.items()}, **{f"{name}_median_cm": round(float(np.median(m)), 1) for name, m in miss.items()},
            "official_bias_cm": round(float((pairs["forecast"].to_numpy() - came).mean()), 1), "ours_bias_cm": round(float((pairs["ours"].to_numpy() - came).mean()), 1),
            "ours_closer": round(float((miss["ours"] < miss["official"]).mean()), 3), "gain_low_cm": round(float(np.quantile(means, 0.025)), 1),
            "gain_high_cm": round(float(np.quantile(means, 0.975)), 1), "ours_better_in_draws": round(float((means > 0).mean()), 3)}


def crossing(pairs: pl.DataFrame, where: str) -> dict:
    """Below the flood level now: who saw it coming within the hours of the bulletin, and who saw it for nothing."""
    below = pairs.filter(pl.col("reading") < pl.col("flood"))
    came = (below["came"] >= below["flood"]).to_numpy()
    out = {"where": where, "forecasts": len(below), "flooded": int(came.sum())}
    for name, column in (("official", "forecast"), ("ours", "ours"), ("ours_high", "ours_high")):
        saw = (below[column] >= below["flood"]).to_numpy()
        out |= {f"{name}_seen": int((saw & came).sum()), f"{name}_false": int((saw & ~came).sum())}
    return out


def first(code: str, said: pl.DataFrame) -> list[dict]:
    """For each flood since 2022: hours from the first warning to the flood level, in the bulletins and in ours."""
    clock, level = hours(code)
    line, mine = LEVELS[code][2], said.filter(pl.col("code") == code).sort("at")
    seen = np.where(np.array([a.year >= 2022 for a in clock]), level, np.nan)
    with np.load(f"data/hybrid-{code}-past.npz") as saved:
        alarm, attention = (np.logical_or.reduce([np.nan_to_num(saved[f"together|{h}"][side], nan=-1e9) >= line for h in (6, 12)]) for side in (0, 1))
    out = []
    for hit in floods(seen, line)[0]:
        when = clock[hit]
        near = mine.filter(pl.col("at").is_between(when - timedelta(hours=BEFORE), when + timedelta(hours=24)))
        warned = near.filter((pl.col("forecast") >= line) & (pl.col("at") < when))
        row = {"town": TOWNS[code][0], "flood": when, "top_cm": float(np.nanmax(level[hit:hit + 72])), "bulletins": near["file"].n_unique(),
               "official_hours": round((when - warned["at"].min()).total_seconds() / 3600, 1) if len(warned) else 0.0}
        for name, flags in (("alarm", alarm), ("attention", attention | alarm)):
            said_at = np.flatnonzero(flags[max(0, hit - BEFORE):hit])
            row[f"{name}_hours"] = min(BEFORE, hit) - int(said_at[0]) if len(said_at) else 0
        out.append(row)
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    pl.Config.set_tbl_rows(80).set_tbl_cols(30).set_tbl_width_chars(230)
    said = pl.read_parquet("data/official.parquet")
    pairs = pl.concat([beside(code, said) for code in TOWNS])
    whole = len(pairs)
    pairs = pairs.filter(pl.col("came").is_not_nan() & pl.col("reading").is_not_nan())
    print(f"{whole} official forecasts; {len(pairs)} with our reading then and later", end="; ")
    pairs = pairs.filter((pl.col("now") - pl.col("reading")).abs() <= SAME)
    print(f"{len(pairs)} of the same gauge and hour", end="; ")
    print(f"{pairs['ours'].is_nan().sum()} where ours said nothing")
    pairs = pairs.filter(pl.col("ours").is_not_nan())
    pairs.sort("at").write_csv(OUT / "official-pairs.csv")
    rows, crossings = [], []
    for where, part in [("all", pairs), *((town, pairs.filter(pl.col("town") == town)) for town in pairs["town"].unique(maintain_order=True))]:
        up = part.filter(pl.col("came") - pl.col("reading") > RISING)
        rows += [summary(part, "every forecast", where), summary(up, "river rising", where)]
        crossings.append(crossing(part, where))
    for year in range(2022, 2027):
        rows.append(summary(pairs.filter(pl.col("at").dt.year() == year), "every forecast", str(year)))
    warnings = pl.DataFrame([row for code in TOWNS for row in first(code, said)])
    for name, found in (("error", pl.DataFrame(rows)), ("crossing", pl.DataFrame(crossings)), ("first-warning", warnings)):
        found.write_csv(OUT / f"official-{name}.csv")
        print(found)
    heard = warnings.filter(pl.col("bulletins") > 0)
    for name in ("official", "alarm", "attention"):
        lead = heard[f"{name}_hours"]
        print(f"{name:10} {(lead > 0).sum()}/{len(heard)} floods with a warning before, median {lead.median()} h, 6 h or more in {(lead >= 6).sum()}")


if __name__ == "__main__":
    main()
