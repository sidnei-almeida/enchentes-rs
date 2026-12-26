"""Turns the raw readings into one hourly table, without the readings a gauge gets wrong.

Two versions of the level are kept. `level` only drops what could be recognised
as wrong at that moment, so a forecast made from it is an honest one. `truth`
also looks at the readings that came after, and is what forecasts are judged by.
"""
from pathlib import Path

import polars as pl

from pipeline.gauges import RAW

HOURLY = Path("data/hourly.parquet")
BELOW, ABOVE = 1000, 3500  # cm from the gauge's usual level; each gauge has its own zero
JUMP = 200  # cm away from the readings around it


def clean(readings: pl.DataFrame) -> pl.DataFrame:
    """Hourly level (cm) and rain (mm) of one gauge."""
    # Some gauges speak every 15 minutes and others every hour, when the river has had time to move much more.
    slow = pl.col("at").diff().dt.total_minutes().rolling_median(5, min_samples=1).fill_null(15) >= 45
    usual = pl.col("level").filter(pl.col("level") != 0).median()
    grid = (
        readings.unique("at", keep="last").sort("at")
        .with_columns(pl.when(pl.col("level").is_between(usual - BELOW, usual + ABOVE) & (pl.col("level") != 0)).then("level"))
        .with_columns(
            slow=slow,
            before=pl.when(slow).then(pl.col("level").rolling_median_by("at", "150m", min_samples=3))
            .otherwise(pl.col("level").rolling_median_by("at", "75m", min_samples=3)),
            around=pl.col("level").rolling_median(5, center=True, min_samples=3),
        )
        .with_columns(
            level=pl.when((pl.col("level") - pl.col("before")).abs().fill_null(0) <= pl.when("slow").then(2 * JUMP).otherwise(JUMP)).then("level"),
            truth=pl.when((pl.col("level") - pl.col("around")).abs() <= pl.when("slow").then(JUMP).otherwise(JUMP / 4)).then("level"),
            # More than 60 mm in 15 minutes, or 120 in an hour, has never been measured here.
            rain=pl.when(pl.col("rain").is_between(0, pl.when("slow").then(120).otherwise(60))).then("rain"),
        )
    )
    # A reading belongs to the hour it completes: 13:15 to 14:00 make the row of 14:00.
    return grid.group_by_dynamic("at", every="1h", closed="right", label="right").agg(
        pl.col("level").drop_nulls().last(), pl.col("truth").drop_nulls().last(), pl.col("rain").sum(),
        rain_readings=pl.col("rain").count(),
    ).with_columns(rain=pl.when(pl.col("rain_readings") > 0).then("rain")).drop("rain_readings")


def main() -> None:
    frames = []
    for code in sorted({file.name[:8] for file in RAW.glob("*.parquet")}):
        readings = pl.concat([pl.read_parquet(file) for file in RAW.glob(f"{code}-*.parquet")])
        if readings.height:
            frames.append(clean(readings).select(pl.lit(code).alias("code"), "at", "level", "truth", "rain"))
    pl.concat(frames).write_parquet(HOURLY)


if __name__ == "__main__":
    main()
