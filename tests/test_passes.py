from datetime import datetime, timedelta

import numpy as np

from pipeline import passes

DAY = datetime(2026, 12, 26, 6, 4)


def place(size: int = 80) -> dict[str, np.ndarray]:
    """A plain that gets wet from the river on the left to the right, ten centimetres a column."""
    river = np.zeros((size, size), bool)
    river[:, :3] = True
    level = np.tile(np.arange(size) * 10, (size, 1)).astype("int16")
    none = np.zeros((size, size), bool)
    return {"level": level, "plain": level, "river": river, "town": none, "trees": none.copy(), "core": ~none, "top": np.array(600)}


def seen(until: int, size: int = 80) -> np.ndarray:
    """Dark where there is water: up to that column."""
    out = np.full((size, size), -9.0, "float32")
    out[:, :until] = -20
    return out


def test_counts_only_the_water_that_was_not_there():
    told, wet = passes.judge(place(), seen(40), [seen(10)] * 3, 390)
    assert not told["wind"] and told["sees"] > 0.9
    assert abs(told["km2"] - 30 * 80 * passes.CELL) < 2 * 80 * passes.CELL
    assert not wet[:, :8].any() and wet[:, 15:35].all() and not wet[:, 45:].any()
    assert told["shared"] <= min(told["km2"], told["drawn"]) and told["shared"] > 0.9 * told["km2"]


def test_a_dry_day_has_no_flood():
    told, wet = passes.judge(place(), seen(10), [seen(10)] * 3, 90)
    assert told["km2"] == 0 and not wet.any()


def test_a_field_filled_since_the_first_pictures_is_not_a_flood():
    told, wet = passes.judge(place(), seen(40), [seen(10), seen(10), seen(10), seen(40)], 390)
    assert told["km2"] == 0 and not told["wind"] and not wet.any()


def test_wind_says_nothing_and_not_that_it_is_dry():
    told, _ = passes.judge(place(), np.full((80, 80), -9.0, "float32"), [seen(10)] * 3, 390)
    assert told["wind"] and told["km2"] is None


def test_what_is_out_of_reach_or_out_of_sight_does_not_count():
    here = place()
    here["town"][:, 20:30] = True
    told, wet = passes.judge(here, seen(80), [seen(10)] * 3, 390)
    assert not wet[:, 20:30].any() and not wet[:, 62:].any()
    assert 0.5 < told["sees"] < 0.9


def test_a_field_with_water_far_above_the_river_is_not_the_flood():
    shot = seen(20)
    shot[20:50, 50:60] = -20
    told, wet = passes.judge(place(), shot, [seen(10)] * 3, 190)
    assert wet[:, 12:17].all() and not wet[:, 45:].any() and told["apart"] > 0.15
    shot[30:34, 15:55] = -20  # the same field, with the river coming in: the map may be wrong, and the radar is believed
    assert passes.judge(place(), shot, [seen(10)] * 3, 190)[1][25:45, 52:58].all()


def test_without_a_reading_there_is_nothing_to_compare_with():
    told, _ = passes.judge(place(), seen(40), [seen(10)] * 3, None)
    assert told["km2"] > 0 and told["drawn"] is None


def test_the_next_pass_is_the_first_of_any_orbit():
    mine = [(DAY - timedelta(days=24), 170, ""), (DAY - timedelta(days=17), 97, ""), (DAY - timedelta(days=12), 170, ""), (DAY - timedelta(days=5), 97, ""), (DAY, 170, "")]
    assert passes.coming(mine, DAY + timedelta(days=2)) == DAY + timedelta(days=7)
    assert passes.coming(mine, DAY + timedelta(days=30)) > DAY + timedelta(days=30)
    assert passes.coming(mine[:1], DAY) is None


def test_two_images_of_one_pass_are_one():
    whole, part = (-56, -31, -53, -28), (-54.5, -31, -53, -28)
    away = (-52, -31, -50, -28)
    found = [(DAY, 170, whole, "a"), (DAY + timedelta(seconds=25), 170, part, "b"), (DAY + timedelta(days=6), 68, part, "c"), (DAY + timedelta(days=7), 24, away, "d")]
    assert [urls for *_, urls in passes.over((-55, -30, -54, -29), found)] == [("a", "b"), ("c",)]
