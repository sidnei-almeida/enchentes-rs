"""Every flood on record since 2013 and its film, with the forecasts of the exam, for `pipeline.store fixed`: data/films.parquet, and data/floods.parquet
with the floods of the places of pipeline/state.py. The ones of the first towns are in data/rise.csv (pipeline/rise.py), with the marks that people read on the walls.

From the last of them on, pipeline/films.py makes the new ones at every live run. Needs the exams of research/hybrid.py and research/state.py.
Run: python -m research.films
"""
from pathlib import Path

import numpy as np
import polars as pl

from pipeline import state_model as model
from pipeline.films import AHEAD, facts, film, runs
from pipeline.state import PLACES
from pipeline.towns import LEVELS
from research import state

OUT = Path("data/films.parquet")
LEAST = 2  # readings over the level: a single one, in years that nobody can check any more, may be a mistake of the gauge


def told(code: str) -> tuple[np.datetime64, np.ndarray, np.ndarray] | None:
    """What had been said twelve hours before: the first hour of the exam, the likely level and the high one, by the hour in which they were said."""
    old = Path(f"data/hybrid-{code}-past.npz")
    if old.exists():
        with np.load(old) as kept:
            middle, high = kept[f"together|{AHEAD}"]
        return np.datetime64("2018-06-01T00"), middle, high
    if not (state.OUT / f"{code}.npz").exists():
        return None
    with np.load(state.OUT / f"{code}.npz") as kept:
        at, both = kept["at"], {h: (kept[f"middle{h}"], kept[f"high{h}"]) for h in model.LEADS}
    # The margin of each year comes from the other ones, as in the exam.
    world, line = state.load(code), PLACES[code].levels[2]
    year, usual = world.at.astype("datetime64[Y]").astype(int) + 1970, np.nanmedian(world.truth[code])
    other = {y: state.missed(code, both, y) for y in np.unique(year[np.isfinite(both[24][0])]).tolist()}
    middle, high = model.widen(world.now(code)[0], both, usual, line, {h: np.array([other[y][h] if y in other else 0.0 for y in year.tolist()]) for h in model.LEADS})[AHEAD]
    return at[0], middle, high


def main() -> None:
    lines = {code: p.levels[2] for code, p in PLACES.items()} | {code: levels[2] for code, levels in LEVELS.items()}
    when, rows, record = pl.col("start").cast(pl.Datetime("us")), [], []
    rose = pl.read_csv("data/rise.csv", schema_overrides={"gauge": pl.String}, try_parse_dates=True).select("gauge", when).unique()
    names = {code: p.name for code, p in PLACES.items()}
    exam = {(town, start): rest for town, start, *rest in pl.read_csv("reports/metrics/state-floods.csv", try_parse_dates=True).select("town", when, "observation_h", "attention_h", "alarm_h").iter_rows()}
    for code in sorted({*names, *rose["gauge"]}):
        grid = pl.scan_parquet("data/hourly.parquet").filter(pl.col("code") == code).select("at", "truth").collect().sort("at").upsample("at", every="1h")
        level, clock, sides = grid["truth"].cast(pl.Float64).fill_null(np.nan).to_numpy(), grid["at"][0], [np.full(grid.height, np.nan) for _ in range(2)]
        if said := told(code):
            shift = int((said[0] - np.datetime64(clock, "h")) / np.timedelta64(1, "h")) + AHEAD
            for side, values in zip(sides, said[1:], strict=True):
                first, last = max(0, shift), min(len(side), shift + len(values))
                side[first:last] = values[first - shift:last - shift]
        if code in names:
            found = [(a, b) for a, b in runs(level, lines[code]) if a > 0 and (level[a:b + 1] >= lines[code]).sum() >= LEAST]
        else:
            firsts = [round((start - clock).total_seconds() / 3600) for start in rose.filter(pl.col("gauge") == code)["start"].sort()]
            found = [(first, first + runs(level[first:], lines[code])[0][1]) for first in firsts]
        for run in found:
            rows.append({"gauge": code, **(one := film(level, clock, run, *sides))})
            if code in names:
                record.append({"town": names[code], "start": one["start"], **facts(level, run), **dict(zip(("observation_h", "attention_h", "alarm_h"), exam.get((names[code], one["start"]), (None,) * 3), strict=True))})
        mine = rows[-len(found):]
        print(code, len(mine), "floods since", mine[0]["start"].year, "|", sum(r["middle"] is not None for r in mine), "forecast |", max(len(r["came"]) for r in mine), "hours at most", "" if all(r["ended"] for r in mine) else "| one going on")
    cells = pl.List(pl.Int32)
    pl.DataFrame(rows, schema={"gauge": pl.String, "start": pl.Datetime("us"), "begins": pl.Datetime("us"), "ended": pl.Boolean, "came": cells, "middle": cells, "high": cells}).write_parquet(OUT)
    pl.DataFrame(record, infer_schema_length=None).write_parquet("data/floods.parquet")
    print(len(rows), "films,", OUT.stat().st_size // 1000, "kB")


if __name__ == "__main__":
    main()
