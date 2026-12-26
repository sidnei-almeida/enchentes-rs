"""Saves the evaluation of the models as tables: reports/metrics/*.csv.

Every number is of a year the models had not seen: each year is forecast with what was learned before it.
  towns.csv        floods, warnings and false alarms of each town, for each level of warning
  floods.csv       every flood, its top and the hours of warning of each level
  error.csv        error 4, 6, 10 and 12 hours ahead, beside saying that the river stays where it is
  years.csv        the same error year by year
  sides.csv        how often the water came below the high side of the forecast
  hydrographs.csv  the great floods hour by hour, as they were forecast
  films.csv        the same for every flood of the exam, for the screen
Needs research/hybrid.py run with HOURS="4 6 10 12" and research/ladder.py. Run: python -m research.report
"""
import sys
from datetime import datetime, timedelta

import numpy as np
import polars as pl

from pipeline.towns import LEVELS
from research.counting import floods, leads, wrong
from research.ladder import FAR
from research.official import OUT, hours
from research.trial import TOWNS

AHEAD = (4, 6, 10, 12)
GREAT = {"2022-05": ("86879300", datetime(2022, 5, 2, 12), 72), "2023-09": ("86510000", datetime(2023, 9, 3, 12), 54), "2023-11": ("86720000", datetime(2023, 11, 17, 6), 72),
         "2024-05": ("86510000", datetime(2024, 4, 29, 12), 108), "2025-06": ("87170000", datetime(2025, 6, 17, 6), 80),
         "2026-07": ("86720000", datetime(2026, 7, 21, 12), 72)}


def warnings(code: str) -> tuple[list[dict], list[dict]]:
    clock, level = hours(code)
    line, year = LEVELS[code][2], np.array([a.year for a in clock])
    with np.load(f"data/hybrid-{code}-past.npz") as saved, np.load(f"data/watch-{code}.npz") as seen:
        alarm, attention = (np.logical_or.reduce([np.nan_to_num(saved[f"together|{h}"][side], nan=-1e9) >= line for h in (6, 12)]) for side in (0, 1))
        top = seen["top"]
    tested = np.isin(year, np.unique(year[np.isfinite(top)]))
    truth, years = np.where(tested, level, np.nan), len(np.unique(year[tested]))
    hits, _ = floods(truth, line)
    attention |= alarm
    flags = {"observation": (np.nan_to_num(top, nan=-1e9) >= line) | attention, "attention": attention, "alarm": alarm}
    lead = {name: np.array(leads(on & tested, hits, FAR)) for name, on in flags.items()}
    towns = [{"town": TOWNS[code][0], "level": name, "years": years, "floods": len(hits), "warned_3h_or_more": int((lead[name] >= 3).sum()),
              "median_hours": float(np.median(lead[name])), "warned_12h_or_more": int((lead[name] >= 12).sum()),
              "false_warnings": (false := wrong(truth, on & tested, line, 100)[0]), "false_per_year": round(false / years, 2)} for name, on in flags.items()]
    each = [{"town": TOWNS[code][0], "flood": clock[hit], "flood_level_cm": line, "top_cm": float(np.nanmax(level[hit:hit + 72]))}
            | {f"{name}_hours": int(found[i]) for name, found in lead.items()} for i, hit in enumerate(hits)]
    return towns, each


def errors(code: str) -> pl.DataFrame:
    """One line per hour in which the water came up a metre or more towards the flood level, or passed it."""
    clock, level = hours(code)
    line, year, parts = LEVELS[code][2], np.array([a.year for a in clock]), []
    with np.load(f"data/hybrid-{code}-past.npz") as saved:
        for ahead in AHEAD:
            middle, high = saved[f"together|{ahead}"]
            came = np.append(level[ahead:], np.full(ahead, np.nan))
            told = np.isfinite(middle) & np.isfinite(came) & np.isfinite(level)
            parts.append(pl.DataFrame({"year": year[told], "came": came[told], "now": level[told], "middle": middle[told], "high": high[told]}).with_columns(
                town=pl.lit(TOWNS[code][0]), ahead=pl.lit(ahead), rising=(pl.col("came") - pl.col("now") >= 100) & (pl.col("came") > line - 400), flood=pl.lit(float(line))))
    return pl.concat(parts)


def told(rows: pl.DataFrame, by: list[str]) -> pl.DataFrame:
    miss, stay = pl.col("middle") - pl.col("came"), pl.col("now") - pl.col("came")
    return rows.group_by(by, maintain_order=True).agg(
        hours=pl.len(), mean_error_cm=miss.abs().mean().round(1), median_error_cm=miss.abs().median().round(1), bias_cm=miss.mean().round(1),
        if_the_river_stayed_cm=stay.abs().mean().round(1), error_removed=(1 - miss.abs().mean() / stay.abs().mean()).round(3))


def hydrograph(name: str, code: str, start: datetime, length: int) -> pl.DataFrame:
    clock, level = hours(code)
    first = clock.index(start)
    when = np.arange(first, first + length)
    with np.load(f"data/hybrid-{code}-past.npz") as saved:
        sides = {f"{side}_{h}h_before_cm": saved[f"together|{h}"][i][when - h].round(1) for h in (6, 12) for i, side in enumerate(("middle", "high"))}
    return pl.DataFrame({"flood": name, "town": TOWNS[code][0], "at": [start + timedelta(hours=i) for i in range(length)], "came_cm": level[when], "flood_level_cm": float(LEVELS[code][2])} | sides)


def film(code: str, start: datetime) -> pl.DataFrame:
    """From a day and a half before a flood until half a day after the river is back, at most five days."""
    clock, level = hours(code)
    first = clock.index(start)
    back = next((i for i in range(first + 6, first + 96) if level[i] < LEVELS[code][2]), first + 60)
    return hydrograph(start.isoformat(), code, start - timedelta(hours=36), min(120, back - first + 48))


def films(found: pl.DataFrame) -> pl.DataFrame:
    codes = {name: code for code, (name, *_) in TOWNS.items()}
    return pl.concat([film(codes[town], start) for town, start in found.select("town", "flood").iter_rows()])


def main() -> None:
    if sys.argv[1:] == ["films"]:
        films(pl.read_csv(OUT / "floods.csv", try_parse_dates=True)).write_csv(OUT / "films.csv")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    pl.Config.set_tbl_rows(80).set_tbl_cols(20).set_tbl_width_chars(170)
    found = [warnings(code) for code in TOWNS]
    towns = pl.DataFrame([row for part, _ in found for row in part])
    whole = towns.group_by("level", maintain_order=True).agg(pl.lit("all").alias("town"), *(pl.col(c).sum() for c in ("years", "floods", "warned_3h_or_more", "warned_12h_or_more", "false_warnings")))
    each = pl.DataFrame([row for _, part in found for row in part])
    whole = whole.with_columns(median_hours=pl.Series([float(each[f"{name}_hours"].median()) for name in whole["level"]]), false_per_year=(pl.col("false_warnings") / pl.col("years")).round(2))
    rows = pl.concat([errors(code) for code in TOWNS])
    rising = rows.filter("rising")
    both = [told(rising, ["town", "ahead"]), told(rising, ["ahead"]).with_columns(town=pl.lit("all"))]
    danger = rows.filter(pl.col("came") > pl.col("flood") - 200)
    sides = pl.concat([part.group_by("ahead", maintain_order=True).agg(town=pl.lit(name), hours=pl.len(), came_below_high=(pl.col("came") <= pl.col("high")).mean().round(3),
                       high_above_middle_cm=(pl.col("high") - pl.col("middle")).mean().round(1)) for name, part in [("all", danger), *((t, danger.filter(pl.col("town") == t)) for t in danger["town"].unique(maintain_order=True))]])
    tables = {"towns": pl.concat([towns, whole.select(towns.columns)]), "floods": each, "error": pl.concat([both[0], both[1].select(both[0].columns)]),
              "years": told(rising, ["year", "ahead"]).sort("year", "ahead"), "sides": sides, "hydrographs": pl.concat([hydrograph(name, *what) for name, what in GREAT.items()]), "films": films(each)}
    for name, table in tables.items():
        table.write_csv(OUT / f"{name}.csv")
        if name not in ("hydrographs", "floods", "films"):
            print(name, table)


if __name__ == "__main__":
    main()
