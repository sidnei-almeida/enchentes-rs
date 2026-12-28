"""Whether it is time to ask the rivers again. GitHub starts a schedule late, or not at all, so the workflow `clock` knocks every half hour
and this decides. On a common day a run every three hours is enough, and every hour while any place has a warning.

A gauge that fell silent is asked alone, and a run starts as soon as it answers. How often comes from the silences of the gauges of the towns
since 2023 (research/silence.py): half are over in an hour, four in five in six hours, and past a day nearly all are broken gauges. So it is
asked at every knock for six hours, then every hour until a day is over, and after that only with the others in the usual run.
Prints `skip`, `run`, or `now` (all the gauges, even in calm weather). Run: python -m pipeline.turn <log>
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl

from pipeline.gauges import fetch

USUAL, WARNED = timedelta(hours=2, minutes=45), timedelta(minutes=50)  # with some slack: the knocks are not on the minute
JUST = timedelta(minutes=20)
SILENT, OFTEN, GONE = 2.5, 6, 24  # hours: a silence that is strange; asked at every knock until; a broken gauge from then on
MOST, FEW = 0.6, 4  # of the gauges old together: the run failed; how many are asked then
BY_HAND = ("74100000", "75900000")  # Iraí and Itaqui: read by a person a few times a day


def heard(code: str, last: datetime) -> bool:
    """Whether a silent gauge has a level newer than the last one we know."""
    try:
        new = fetch(code, last.date(), last.date() + timedelta(days=2), tries=2, wait=25)
    except Exception:  # noqa: BLE001 - the service is down: the next knock asks again
        return False
    return new.filter(pl.col("at") > last + timedelta(hours=1), pl.col("level").is_not_null()).height > 0


def turn(log: Path, now: datetime, ask=heard) -> str:
    parts = [pl.read_csv(p, schema_overrides={"code": pl.String}, try_parse_dates=True).select("made", "hour", "code", "level", "last_seen_h", kind=pl.lit(kind)) for kind in ("state", "forecasts") for p in sorted(log.glob(f"{kind}-*.csv"))[-2:]]
    if not parts:
        return "now"
    said = pl.concat(parts, how="vertical_relaxed").filter(pl.col("made") > now - timedelta(days=4)).sort("made")
    since = now - said["made"].max() if said.height else USUAL
    if since >= USUAL:
        return "run"
    if since < JUST:
        return "skip"
    # A place that was left out of the last run has its last reading in the run before. The towns of the valleys rest in calm weather,
    # so each kind is held to its own last run.
    last = said.with_columns(newest=pl.col("made").max().over("kind")).group_by("code").agg(pl.all().last()).with_columns(spoke=pl.col("hour") - pl.duration(hours="last_seen_h"))
    if since >= WARNED and (last["level"] != "none").any():
        return "run"
    # When most of them are old together it was the run that failed, as when ANA does not answer: a few of them tell when it is back.
    machines = last.filter(~pl.col("code").is_in(BY_HAND))
    failed = bool(machines.height) and (machines["last_seen_h"] >= 1).mean() > MOST
    silent = machines if failed else machines.filter(pl.col("last_seen_h").ge(SILENT) | pl.col("made").lt(pl.col("newest") - timedelta(hours=1)))
    age = (pl.lit(now) - pl.col("spoke")).dt.total_minutes() / 60
    due = silent.sort("code")[:: max(1, silent.height // FEW)][:FEW] if failed else silent.filter(age.ge(SILENT), age.lt(OFTEN if now.minute >= 30 else GONE))
    with ThreadPoolExecutor(2) as pool:
        back = list(pool.map(ask, due["code"], due["spoke"]))
    print(f"{silent.height} silent, {due.height} asked, {sum(back)} back", file=sys.stderr)
    return "now" if any(back) else "skip"


if __name__ == "__main__":
    print(turn(Path(sys.argv[1]), datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=3)))
