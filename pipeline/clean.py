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
SWING, TURNS = 100, 3  # a river does not go up and down a metre in an hour, three times in two days
OFTEN = 0.01  # of the hours


def turns(hourly: pl.DataFrame) -> pl.DataFrame:
    """For each hour, how many times the level turned back by a metre or more in the last two days, and two days around."""
    moves = hourly.select("at", "level").drop_nulls().with_columns(move=pl.col("level").diff(), gap=pl.col("at").diff())
    moves = moves.with_columns(way=pl.when((pl.col("move").abs() >= SWING) & (pl.col("gap") <= pl.duration(hours=12))).then(pl.col("move").sign()))
    moves = moves.with_columns(last=pl.col("way").shift(1).forward_fill(), when=pl.when(pl.col("way").is_not_null()).then("at").shift(1).forward_fill())
    turn = (pl.col("way") != pl.col("last")) & (pl.col("at") - pl.col("when") <= pl.duration(hours=24))
    seen = hourly.select("at").join(moves.select("at", turn=turn.fill_null(False).cast(pl.Int32)), on="at", how="left").with_columns(pl.col("turn").fill_null(0))
    past = seen.rolling("at", period="48h").agg(past=pl.col("turn").sum())
    return past.join(seen.rolling("at", period="96h", offset="-48h").agg(around=pl.col("turn").sum()), on="at")


def gated(hourly: pl.DataFrame) -> bool:
    """A gauge that swings all the time is below a dam, and tells the truth."""
    return (turns(hourly)["past"] >= TURNS).mean() > OFTEN


def mad(hourly: pl.DataFrame, dam: bool | None = None) -> pl.DataFrame:
    """Silences a gauge that swings as no river does: Costa do Rio Cadeia read 494, 118, 1092 and 999 cm in July 2024.

    `level` is silenced from the third turn until two days without one, as could be done at that moment; `truth` also before.
    """
    found = turns(hourly)
    if (found["around"] < TURNS).all() or (gated(hourly) if dam is None else dam):
        return hourly
    return hourly.join(found, on="at").sort("at").with_columns(
        level=pl.when(pl.col("past") < TURNS).then("level"), truth=pl.when(pl.col("around") < TURNS).then("truth")).drop("past", "around")


def clean(readings: pl.DataFrame, usual: float | None = None, dam: bool | None = None) -> pl.DataFrame:
    """Hourly level (cm) and rain (mm) of one gauge. A few days of readings need the usual level and the habit of the gauge from its past."""
    # Some gauges speak every 15 minutes and others every hour, when the river has had time to move much more.
    slow = pl.col("at").diff().dt.total_minutes().rolling_median(5, min_samples=1).fill_null(15) >= 45
    usual = pl.col("level").filter(pl.col("level") != 0).median() if usual is None else pl.lit(usual)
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
            # A gauge that speaks a few times a day has nobody around to disagree with.
            truth=pl.when((pl.col("level") - pl.col("around")).abs().fill_null(0) <= pl.when("slow").then(JUMP).otherwise(JUMP / 4)).then("level"),
            # More than 60 mm in 15 minutes, or 120 in an hour, has never been measured here.
            rain=pl.when(pl.col("rain").is_between(0, pl.when("slow").then(120).otherwise(60))).then("rain"),
        )
    )
    # A reading belongs to the hour it completes: 13:15 to 14:00 make the row of 14:00.
    return mad(grid.group_by_dynamic("at", every="1h", closed="right", label="right").agg(
        pl.col("level").drop_nulls().last(), pl.col("truth").drop_nulls().last(), pl.col("rain").sum(),
        rain_readings=pl.col("rain").count(),
    ).with_columns(rain=pl.when(pl.col("rain_readings") > 0).then("rain")).drop("rain_readings"), dam)


def main() -> None:
    frames = []
    for code in sorted({file.name[:8] for file in RAW.glob("*.parquet")}):
        readings = pl.concat([pl.read_parquet(file) for file in RAW.glob(f"{code}-*.parquet")])
        if readings.height:
            frames.append(clean(readings).select(pl.lit(code).alias("code"), "at", "level", "truth", "rain"))
    pl.concat(frames).write_parquet(HOURLY)


if __name__ == "__main__":
    main()
