"""A flood that nobody recorded by hand: the record has to find it, follow it and close it by itself."""
from datetime import datetime, timedelta

from pipeline.films import renew, top_of

HOUR, DAY = timedelta(hours=1), datetime(2026, 1, 1)
LINE = 500


def readings(levels: dict[int, float], until: int) -> dict[datetime, float]:
    """An hour by hour river at 100 cm but for the hours given."""
    return {DAY + i * HOUR: levels.get(i, 100.0) for i in range(until + 1)}


RISE = {60 + i: 100 + 50 * i for i in range(12)} | {72 + i: 650 - 40 * i for i in range(12)}  # over the level from hour 68 to 75


def test_a_flood_enters_the_record_and_grows_until_it_is_over() -> None:
    kept = None
    for until in range(66, 200, 3):
        floor, found = renew(LINE, readings(RISE, until), DAY, [(DAY + 60 * HOUR, "alarm", 620.0, 700.0)], kept)
        if until < 68:
            assert not found
            continue
        if found:
            assert floor <= DAY + 68 * HOUR
            kept, facts = found[0]
    assert kept["start"] == DAY + 68 * HOUR and kept["ended"]
    assert kept["begins"] == DAY + 32 * HOUR and len(kept["came"]) == 36 + 7 + 1 + 24
    assert facts["peak_cm"] == 650 and facts["alarm_h"] == 8 and facts["hours_to_peak"] == 3
    assert kept["middle"][40] == 620 and kept["high"][40] == 700  # said at hour 60 for hour 72


def test_the_next_flood_is_another_one() -> None:
    first = renew(LINE, readings(RISE, 180), DAY, [], None)[1][0][0]
    again = RISE | {hour + 200: cm for hour, cm in RISE.items()}
    found = renew(LINE, readings(again, 300), DAY, [], first)[1]
    assert [one["start"] for one, _ in found] == [DAY + 268 * HOUR]


def test_a_reading_refused_later_leaves_no_flood_behind() -> None:
    spike = renew(LINE, readings({80: 900.0}, 81), DAY, [], None)[1][0][0]
    assert not spike["ended"]
    assert renew(LINE, readings({}, 84), DAY, [], spike)[1] == []


def test_a_gauge_that_dies_with_the_river_high_keeps_the_film_open() -> None:
    alive = {at: cm for at, cm in readings(RISE, 90).items() if at <= DAY + 71 * HOUR}
    one, facts = renew(LINE, alive | {DAY + 131 * HOUR: 120.0}, DAY, [], None)[1][0]
    assert facts["hours_to_peak"] is None and one["came"][-1] is not None and one["came"].count(None) > 50


def test_a_false_peak_goes_away_with_its_reading() -> None:
    assert top_of(1250, 1400, [900, None, 1400, 1250]) == 1250
    assert top_of(1250, 2611, [900, None, 1400, 1250]) == 2611  # from the marks on the walls
    assert top_of(1300, 1250, [900, 1250]) == 1300
