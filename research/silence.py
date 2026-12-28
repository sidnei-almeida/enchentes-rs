"""How long the gauges of the towns stay silent, and when it pays to ask again: where the hours of pipeline/turn.py come from.

A machine that falls is often covered by a person who reads the gauge at 7:00 and at 17:00. Those readings do not end the silence of the
machine, so only a level with another one within two hours counts. The archive does not say when a reading arrived: a late one is not seen here.
Run: python -m research.silence
"""
import numpy as np
import polars as pl

from pipeline import state, store
from pipeline.turn import BY_HAND

HOURS = 24 * 39  # a silence longer than this is a gauge that was taken away


def silences() -> np.ndarray:
    codes = ({place[1] for place in store.PLACES.values()} | set(state.PLACES)) - set(BY_HAND)
    hours = lambda by: (pl.col("at") - pl.col("at").shift(by).over("code")).dt.total_minutes().abs() / 60
    read = pl.scan_parquet("data/hourly.parquet").with_columns(pl.col("code").cast(pl.String)).filter(pl.col("at").dt.year() >= 2023, pl.col("level").is_not_null(), pl.col("code").is_in(codes)).select("code", "at").collect().sort("code", "at")
    machine = read.filter((hours(1) <= 2) | (hours(-1) <= 2))
    return machine.with_columns(gap=hours(1) - 1).filter(pl.col("gap") >= 1)["gap"].to_numpy()


def main() -> None:
    gone = silences()
    print(f"{len(gone)} silences: half end in {np.median(gone):.0f} h, the mean is {gone.mean():.0f} h")
    for hour in (1, 2, 3, 6, 12, 24, 48):
        left = gone >= hour
        print(f"over in {hour:2} h: {(gone <= hour).mean():4.0%}   silent for {hour:2} h already, back in the next three: {(left & (gone < hour + 3)).sum() / left.sum():4.0%}")
    back = gone[gone < HOURS] + np.random.default_rng(0).random((gone < HOURS).sum())  # back at any minute of its hour
    half = np.median(gone)
    plans = {"every 3 h": np.arange(3, HOURS + 3, 3.0), "after the median, then every 3 h": half + np.arange(0, HOURS + 3, 3.0), "every hour": np.arange(1, HOURS + 1, 1.0),
             "30 min for 6 h, hourly for a day, then 3 h": np.r_[np.arange(0.5, 6, 0.5), np.arange(6, 24, 1.0), np.arange(24, HOURS + 3, 3.0)]}
    for name, asks in plans.items():
        found = np.searchsorted(asks, back)
        print(f"{name:44} seen {(asks[found] - back).mean() * 60:3.0f} min after it is back, {(found + 1).mean():4.1f} questions")


if __name__ == "__main__":
    main()
