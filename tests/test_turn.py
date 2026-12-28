"""When the rivers are asked again: pipeline/turn.py."""
from datetime import datetime, timedelta

import polars as pl
import pytest

from pipeline.turn import turn

NOW = datetime(2026, 12, 28, 15)


def runs(folder, *made: tuple[float, dict[str, tuple[str, int]]], kind="state"):
    """Each run: hours ago, and for each place its warning and the age of its last reading."""
    rows = [{"made": NOW - timedelta(hours=ago), "hour": NOW - timedelta(hours=ago), "code": code, "level": level, "last_seen_h": seen} for ago, places in made for code, (level, seen) in places.items()]
    pl.DataFrame(rows).write_csv(folder / f"{kind}-2026-12.csv")


CALM = {"1": ("none", 0), "2": ("none", 1)}


@pytest.mark.parametrize(("made", "does"), [
    ([(3, CALM)], "run"),  # the usual turn
    ([(1, CALM)], "skip"),  # calm and everyone speaks: it waits for its turn
    ([(0.3, {"1": ("alarm", 0)})], "skip"),  # it has just run
    ([(1, {"1": ("alarm", 0), "2": ("none", 0)})], "run"),  # a warning: every hour
    ([(4, CALM), (1, {"1": ("none", 5), "2": ("none", 0)})], "now"),  # one fell silent
    ([(7, CALM), (4, CALM), (1, {"1": ("none", 0)})], "now"),  # one was left out of the last run
    ([(4, CALM), (1, {"1": ("none", 40), "2": ("none", 0)})], "skip"),  # broken for days: nobody mends it in an hour
    ([(4, CALM), (1, CALM | {"75900000": ("none", 7)})], "skip"),  # Itaqui is read by a person twice a day
])
def test_turn(tmp_path, made, does):
    runs(tmp_path, *made)
    assert turn(tmp_path, NOW) == does


def test_the_first_run_asks_everyone(tmp_path):
    assert turn(tmp_path, NOW) == "now"


def test_the_valleys_may_rest(tmp_path):
    runs(tmp_path, (4, CALM), (1, CALM))
    runs(tmp_path, (4, {"8": ("none", 0)}), kind="forecasts")
    assert turn(tmp_path, NOW) == "skip"
