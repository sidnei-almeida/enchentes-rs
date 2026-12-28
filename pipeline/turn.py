"""Whether it is time to ask the rivers again. GitHub starts a schedule late, or not at all, so the workflow `clock` knocks every hour and this decides.

On a common day a run every three hours is enough. When a gauge that speaks every hour falls silent, or any place has a warning, it is asked again
an hour later, until it answers and the warning is over. Prints `skip`, `run`, or `now` (all the gauges, even in calm weather).
Run: python -m pipeline.turn <log>
"""
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl

USUAL, AGAIN = timedelta(hours=2, minutes=45), timedelta(minutes=45)  # with some slack: the knocks are not on the minute
SILENT, GONE = 3, 24  # hours: from when a silence is strange, and from when it is a broken gauge that nobody will mend in an hour
BY_HAND = ("74100000", "75900000")  # Iraí and Itaqui: read by a person a few times a day


def turn(log: Path, now: datetime) -> str:
    parts = [pl.read_csv(p, schema_overrides={"code": pl.String}, try_parse_dates=True).select("made", "hour", "code", "level", "last_seen_h", kind=pl.lit(kind)) for kind in ("state", "forecasts") for p in sorted(log.glob(f"{kind}-*.csv"))[-2:]]
    if not parts:
        return "now"
    said = pl.concat(parts, how="vertical_relaxed").filter(pl.col("made") > now - timedelta(days=4)).sort("made")
    if not said.height or now - said["made"].max() >= USUAL:
        return "run"
    if now - said["made"].max() < AGAIN:
        return "skip"
    # The towns of the valleys rest in calm weather, so each kind is held to its own last run.
    said = said.with_columns(newest=pl.col("made").max().over("kind"))
    last = said.group_by("code").agg(pl.all().last())
    # A place that was left out of the last run has its last reading in the run before.
    age = (pl.lit(now) - pl.col("hour")).dt.total_minutes() / 60 + pl.col("last_seen_h")
    silent = last.filter(~pl.col("code").is_in(BY_HAND), age.is_between(SILENT, GONE), pl.col("last_seen_h").ge(SILENT) | pl.col("made").lt(pl.col("newest") - timedelta(hours=1)))
    if silent.height:
        return "now"
    return "run" if (last["level"] != "none").any() else "skip"


if __name__ == "__main__":
    print(turn(Path(sys.argv[1]), datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=3)))
