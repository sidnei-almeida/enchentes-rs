"""Turns the raw readings into one hourly table, without the readings a gauge gets wrong.

Two versions of the level are kept. `level` only drops what could be recognised
as wrong at that moment, so a forecast made from it is an honest one. `truth`
also looks at the readings that came after, and is what forecasts are judged by.
"""
from pathlib import Path

import polars as pl

from pipeline.gauges import CAI, RAW, TAQUARI

HOURLY = Path("data/hourly.parquet")
BELOW, ABOVE = 1000, 3500  # cm from the gauge's usual level; each gauge has its own zero
JUMP = 200  # cm away from the readings around it


def clean(readings: pl.DataFrame) -> pl.DataFrame:
    """Hourly level (cm) and rain (mm) of one gauge."""
    usual = pl.col("level").filter(pl.col("level") != 0).median()
    grid = (
        readings.unique("at", keep="last").sort("at")
        .with_columns(pl.when(pl.col("level").is_between(usual - BELOW, usual + ABOVE) & (pl.col("level") != 0)).then("level"))
        .with_columns(
            before=pl.col("level").rolling_median_by("at", "75m", min_samples=3),
            around=pl.col("level").rolling_median(5, center=True, min_samples=3),
        )
        .with_columns(
            level=pl.when((pl.col("level") - pl.col("before")).abs().fill_null(0) <= JUMP).then("level"),
            truth=pl.when((pl.col("level") - pl.col("around")).abs() <= JUMP / 4).then("level"),
            # More than 60 mm in 15 minutes has never been measured here.
            rain=pl.when(pl.col("rain").is_between(0, 60)).then("rain"),
        )
    )
    # A reading belongs to the hour it completes: 13:15 to 14:00 make the row of 14:00.
    return grid.group_by_dynamic("at", every="1h", closed="right", label="right").agg(
        pl.col("level").drop_nulls().last(), pl.col("truth").drop_nulls().last(), pl.col("rain").sum(),
        rain_readings=pl.col("rain").count(),
    ).with_columns(rain=pl.when(pl.col("rain_readings") > 0).then("rain")).drop("rain_readings")


def main() -> None:
    frames = []
    for code in [*TAQUARI, *CAI]:
        files = sorted(RAW.glob(f"{code}-*.parquet"))
        readings = pl.concat([pl.read_parquet(file) for file in files]) if files else None
        if readings is not None and readings.height:
            frames.append(clean(readings).select(pl.lit(code).alias("code"), "at", "level", "truth", "rain"))
    pl.concat(frames).write_parquet(HOURLY)


if __name__ == "__main__":
    main()
