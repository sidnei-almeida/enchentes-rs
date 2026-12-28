"""When the rivers are asked again: pipeline/turn.py."""
from datetime import datetime, timedelta

import polars as pl
import pytest

from pipeline import turn as clock

NOW = datetime(2026, 12, 28, 15)


def runs(folder, *made: tuple[float, dict[str, tuple[str, int]]], kind="state", now=NOW):
    """Each run: hours ago, and for each place its warning and the age of its last reading."""
    rows = [{"made": now - timedelta(hours=ago), "hour": now - timedelta(hours=ago), "code": code, "level": level, "last_seen_h": seen} for ago, places in made for code, (level, seen) in places.items()]
    pl.DataFrame(rows).write_csv(folder / f"{kind}-2026-12.csv")


def told(folder, now=NOW, answers=()):
    asked = []
    return clock.turn(folder, now, lambda code, _: asked.append(code) or code in answers), asked


CALM = {"1": ("none", 0), "2": ("none", 0)}


@pytest.mark.parametrize(("made", "does"), [
    ([(3, CALM)], "run"),  # the usual turn
    ([(1, CALM)], "skip"),  # calm and everyone speaks: it waits for its turn
    ([(0.2, {"1": ("alarm", 0)})], "skip"),  # it has just run
    ([(0.5, {"1": ("alarm", 0)})], "skip"),  # a warning asks for one an hour, not two
    ([(1, {"1": ("alarm", 0), "2": ("none", 0)})], "run"),
])
def test_with_all_the_gauges(tmp_path, made, does):
    runs(tmp_path, *made)
    assert told(tmp_path) == (does, [])


def test_a_silent_gauge_is_asked_until_it_answers(tmp_path):
    runs(tmp_path, (4, CALM), (1, {"1": ("none", 3), "2": ("none", 0)}))
    assert told(tmp_path) == ("skip", ["1"])
    assert told(tmp_path, answers=("1",)) == ("now", ["1"])


def test_one_left_out_of_the_last_run_is_silent(tmp_path):
    runs(tmp_path, (4, CALM), (1, {"1": ("none", 0)}))
    assert told(tmp_path) == ("skip", ["2"])


@pytest.mark.parametrize(("silent", "minute", "asked"), [(4, 0, True), (4, 30, True), (10, 0, True), (10, 30, False), (40, 0, False)])
def test_less_often_the_longer_it_lasts(tmp_path, silent, minute, asked):
    now = NOW + timedelta(minutes=minute)
    runs(tmp_path, (1, {"1": ("none", silent), "2": ("none", 0)}), now=now)
    assert told(tmp_path, now)[1] == (["1"] if asked else [])


def test_after_a_run_that_got_nothing_a_few_are_asked(tmp_path):
    many = {str(n): ("none", 1) for n in range(20)}
    runs(tmp_path, (0.5, many))
    does, asked = told(tmp_path)
    assert (does, len(asked)) == ("skip", clock.FEW)
    assert told(tmp_path, answers=(asked[0],))[0] == "now"


def test_a_gauge_read_by_a_person_is_not_silent(tmp_path):
    runs(tmp_path, (1, CALM | {"75900000": ("none", 7)}))
    assert told(tmp_path) == ("skip", [])


def test_the_first_run_asks_everyone(tmp_path):
    assert told(tmp_path) == ("now", [])


def test_the_valleys_may_rest(tmp_path):
    runs(tmp_path, (4, CALM), (1, CALM))
    runs(tmp_path, (4, {"8": ("none", 0)}), kind="forecasts")
    assert told(tmp_path) == ("skip", [])


def test_a_service_that_is_down_is_not_an_answer(monkeypatch):
    def fail(*_, **__):
        raise OSError
    monkeypatch.setattr(clock, "fetch", fail)
    assert clock.heard("1", NOW) is False
