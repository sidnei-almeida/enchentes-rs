"""The water learned from the pictures: pipeline/radar.py."""
from datetime import datetime, timedelta

import numpy as np
import polars as pl

from pipeline import radar

SLOPE = np.tile(np.arange(120) * 10.0, (120, 1))  # gets wet at 0 cm on one side and at 1190 on the other
NONE = np.zeros(SLOPE.shape, bool)


def days(*edges: float, cm: float = 600, dark: np.ndarray = NONE) -> list:
    """Floods, a month apart, that reached a height of the slope with the river at a level."""
    return [(f"2026-{month:02}-01", cm, cm, edge >= SLOPE, dark) for month, edge in enumerate(edges, 1)]


def test_the_edge_goes_to_where_the_water_was():
    for edge in (450, 750):
        learned = radar.learn(SLOPE, days(edge, edge), NONE)
        assert abs((learned[60] <= 600).sum() * 10 - edge) <= 60


def test_nothing_changes_where_it_was_right_or_not_seen():
    assert np.abs(radar.learn(SLOPE, days(600, 600), NONE) - SLOPE).max() < 30
    assert np.allclose(radar.learn(SLOPE, days(300, 300, dark=~NONE), NONE), SLOPE)
    assert radar.learn(SLOPE, [], NONE) is SLOPE


def test_the_town_is_left_to_the_official_level():
    town = NONE.copy()
    town[:, 40:80] = True
    learned = radar.learn(SLOPE, days(300, 300), town)
    assert np.array_equal(learned[town], SLOPE[town])


def test_when_in_doubt_it_draws_the_water():
    learned = radar.learn(SLOPE, days(500, 700), NONE)
    assert (learned[60] <= 600).sum() * 10 >= 600


def test_one_flood_alone_does_not_decide():
    assert radar.learn(SLOPE, days(300), NONE) is SLOPE
    assert radar.floods(["2026-06-21", "2026-06-23", "2026-06-27", "2026-09-01"]) == 2


def test_the_great_flood_that_was_checked_stays_as_the_terrain_says():
    learned = radar.learn(SLOPE, days(300, 300), NONE, 900)
    assert np.array_equal(learned <= 900, SLOPE <= 900)
    assert (learned[60] <= 600).sum() < (SLOPE[60] <= 600).sum() - 10


def test_ground_never_seen_wet_is_spared():
    patch = NONE.copy()
    patch[50:70, 20:40] = True
    seen = [(day, cm, held, wet & ~patch, dark) for day, cm, held, wet, dark in days(600, 600, 600)]
    assert not (radar.learn(SLOPE, seen, NONE)[55:65, 25:35] <= 600).any()
    assert (radar.spared(seen)[60, 30], radar.spared(seen[:2]).max()) == (625, -np.inf)
    seen[0] = (*seen[0][:3], seen[0][3] | patch, NONE)  # once wet is enough to keep the water
    assert radar.spared(seen)[60, 30] == -np.inf


def test_two_pictures_of_one_flood_count_once():
    seen = [(day, 600, 600, NONE, NONE) for day in ("2026-06-21", "2026-06-23", "2026-09-01")]
    assert np.isneginf(radar.spared(seen)).all()


def test_a_field_already_full_before_the_flood_says_nothing(tmp_path, monkeypatch):
    shot, dry, late = (np.full((60, 60), -11, "float16") for _ in range(3))
    dry[:, 30:33] = shot[:, 30:33] = late[:, 30:33] = -20  # the river
    shot[10:50, 5:25] = -20  # water on the day of the flood
    late[10:50, 5:15] = -20  # half of it was there weeks before, with the river low: rice
    monkeypatch.setattr(radar, "SEEN", tmp_path)
    monkeypatch.setattr(radar, "PHOTOS", tmp_path / "none")
    for layers, blind in (((shot, dry, late), True), ((shot, dry), False)):
        np.savez(tmp_path / "town.npz", **{"2027-01-02 1073 1073": np.stack(layers)})
        (_, _, _, wet, dark), = radar.scenes("town")
        assert wet[30, 20] and not dark[30, 20]
        assert dark[30, 10] == blind


def test_the_weeks_before_a_flood_are_only_those_with_the_river_low():
    day = datetime(2027, 1, 2)
    table = pl.DataFrame({"at": [day - timedelta(days=d) for d in (90, 24, 12, 6, 0)], "orbit": [97, 97, 97, 12, 97], "level": [400.0, 500.0, 1050.0, 400.0, 1073.0], "url": list("abcde")})
    asked = []
    assert radar.lately(table, day, 97, 1100, lambda url: asked.append(url) or np.zeros((2, 2))) is not None
    assert asked == ["b"]
    assert radar.lately(table, day, 5, 1100, lambda url: np.zeros((2, 2))) is None
