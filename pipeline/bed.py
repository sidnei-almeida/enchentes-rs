"""Floods move the bed of a river: the same water reads another level afterwards.

Encantado reads about 140 cm lower since the flood of September 2023, Nova Palmira about 115 cm higher since
May 2024. The step shrinks as the river rises. Old readings are told here as the gauge would read them on the bed
of today, by the flow that ANA publishes for each level on each bed, so that one history teaches the models.
The bed is only known from the year after it moved.
"""
from datetime import datetime
from pathlib import Path

import numpy as np
import polars as pl

KEPT = Path("data/bed.npz")  # the live forecast carries the answer and not the years of readings
USED = ("87160000",)  # the towns whose own forecast it helps, in the exam of research/bed.py
MOVED = {"86720000": datetime(2023, 9, 7), "87160000": datetime(2024, 5, 3)}


def moved(code: str, year: int | None) -> datetime | None:
    """When the bed last moved, if a forecast made in that year could know it."""
    when = MOVED.get(code)
    return when if when and year and when.year < year else None


def known(code: str, year: int) -> int | None:
    """The year to ask the bed of, for the forecast of a town; None is to take the readings as they are."""
    return year if code in USED and moved(code, year) else None


def pairs(code: str, first: datetime, last: datetime) -> tuple[np.ndarray, np.ndarray]:
    """Level and flow, one pair every 10 cm, both only going up."""
    files = [f for y in range(first.year, last.year + 1) if (f := Path(f"data/raw/{code}-{y}.parquet")).exists()]
    read = pl.concat([pl.read_parquet(f, columns=["at", "level", "flow"]) for f in files], how="vertical_relaxed").drop_nulls()
    read = read.filter(pl.col("at").is_between(first, last), pl.col("flow") > 0)
    table = read.with_columns(level=(pl.col("level") / 10).round() * 10).group_by("level").agg(pl.col("flow").median(), n=pl.len()).filter(pl.col("n") > 1).sort("level")
    return table["level"].to_numpy(), np.maximum.accumulate(table["flow"].to_numpy()) + np.arange(table.height) * 1e-6


def step(code: str, when: datetime, year: int) -> tuple[np.ndarray, np.ndarray]:
    """How much higher the same water reads now, at each old level."""
    if KEPT.exists():
        with np.load(KEPT) as kept:
            return kept[f"{code}|{year}|level"], kept[f"{code}|{year}|step"]
    old, new = pairs(code, datetime(2021, 1, 1), when), pairs(code, when, datetime(year - 1, 12, 31, 23))
    # Only where both beds have a flow; beyond it the last step known stays.
    both = (old[1] >= new[1][0]) & (old[1] <= new[1][-1])
    return old[0][both], (np.interp(old[1], new[1], new[0]) - old[0])[both]


def today(code: str, year: int | None, readings: pl.DataFrame) -> pl.DataFrame:
    """The readings of one gauge (at, level, truth) on the bed known at the start of `year`."""
    when = moved(code, year)
    if when is None:
        return readings
    levels, higher = step(code, when, year)
    return readings.with_columns(pl.when(pl.col("at") < when).then(pl.col(c) + pl.col(c).map_batches(
        lambda s: pl.Series(np.interp(s.to_numpy().astype(float), levels, higher)), return_dtype=pl.Float64)).otherwise(pl.col(c)).alias(c)
        for c in ("level", "truth") if c in readings.columns)
