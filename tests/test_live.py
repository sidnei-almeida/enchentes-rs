"""What must hold when something fails: a source, a sensor, a file."""
import json
import os
from datetime import date, datetime, timedelta

import numpy as np
import polars as pl
import pytest
import shapely

from pipeline import gauges, live, satellite
from pipeline.shapes import packed, write

NOW = datetime(2026, 12, 26, 4)  # an odd run: the ones that may rest


def test_a_file_is_packed_only_when_asked(tmp_path):
    ring = shapely.box(-51.0, -29.0, -50.9, -28.9)
    write(tmp_path / "a.json", [(ring, {"n": "x"})])
    write(tmp_path / "b.json", [(ring, {"n": "x"})], small=True)
    assert json.loads((tmp_path / "a.json").read_text())["features"][0]["properties"] == {"n": "x"}
    assert json.loads((tmp_path / "b.json").read_text())["packed"][0][:2] == [{"n": "x"}, "Polygon"]


def test_a_packed_shape_opens_to_the_same_points():
    shape = shapely.Polygon([(-51.0, -29.0), (-50.9, -29.0), (-50.9, -28.9), (-51.0, -29.0)], [[(-50.93, -28.98), (-50.91, -28.98), (-50.91, -28.96), (-50.93, -28.98)]])
    x = y = 0
    for ring, line in zip(packed(shapely.geometry.mapping(shape), 1e-5), (shape.exterior, *shape.interiors), strict=True):
        points = []
        for east, north in zip(ring[::2], ring[1::2], strict=True):
            x, y = x + east, y + north
            points.append((x / 1e5, y / 1e5))
        assert np.allclose(points, list(line.coords)[:-1])


@pytest.mark.parametrize(("warnings", "hours", "rests"), [(["none", "none"], 3, True), (["none", "alarm"], 3, False), (["none", "none"], 9, False)])
def test_no_rest_while_there_is_a_warning(tmp_path, warnings, hours, rests):
    pl.DataFrame({"made": [NOW - timedelta(hours=hours)] * 2, "level": warnings}).write_csv(tmp_path / "forecasts-2026-12.csv")
    assert live.quiet(tmp_path, "forecasts", NOW) is rests


def test_a_broken_hour_does_not_lose_the_others(tmp_path, monkeypatch):
    (tmp_path / "satellite").mkdir()
    (tmp_path / "until.txt").write_text("2026-12-25T00:00:00")
    monkeypatch.setattr(live, "WINDOW", timedelta(0))
    known = np.datetime64("2026-12-25T00", "h")
    np.savez_compressed(tmp_path / "satellite/2026-12.npz", rain=np.ones((1, 2), np.uint16), lat=np.zeros(2), lon=np.zeros(2), hours=np.array([known]))

    class Link:
        def __init__(self, *_, **__): self.asked = 0
        def request(self, *_): self.asked += 1
        def getresponse(self): return self
        def read(self): return b"broken" if self.asked == 3 else b"good"
        def close(self): pass
        status = 200

    def read(body):
        if body == b"broken":
            raise ValueError
        return np.array([1.0, 2.0]), None, None

    monkeypatch.setattr(live.http.client, "HTTPSConnection", Link)
    monkeypatch.setattr(satellite, "read", read)
    said = live.rain_seen(tmp_path, tmp_path, datetime(2026, 12, 25, 6))
    with np.load(tmp_path / "satellite/2026-12.npz") as kept:
        assert len(kept["hours"]) == 9 and np.datetime64("2026-12-25T03", "h") not in kept["hours"]
    assert said == "8 hours, 1 failed: ValueError"


def test_a_past_year_saved_too_early_is_asked_again(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(gauges, "RAW", tmp_path)
    monkeypatch.setattr(gauges, "FIRST_YEAR", date.today().year - 2)
    monkeypatch.setattr(gauges, "fetch", lambda _, first, __: asked.append(first.year) or pl.DataFrame({"at": [1]}))
    for year, saved in ((date.today().year - 1, datetime(date.today().year - 1, 12, 25)), (date.today().year - 2, datetime(date.today().year - 1, 3, 1))):
        pl.DataFrame({"at": [1]}).write_parquet(path := tmp_path / f"1-{year}.parquet")
        os.utime(path, (saved.timestamp(),) * 2)
    gauges.save("1")
    assert asked == [date.today().year, date.today().year - 1]
