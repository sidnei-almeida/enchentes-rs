"""Every flood hour by hour, and how a new one enters the record by itself.

A flood starts when the river passes the flood level of its gauge and ends when it has been back for three days. Its film goes from a day and a
half before until a day after the last hour of flood, with what the gauge measured and what had been said of each hour twelve hours before it.
The past ones are made by research/films.py with the forecasts of the exam. `grow` runs after every live run, with the forecasts that were
really made: a flood of today is on the record as soon as the river passes the level, and its film gets longer at each run until it is over.
"""
from datetime import datetime, timedelta
from itertools import pairwise

import numpy as np
import psycopg

AHEAD, QUIET, BEFORE, AFTER = 12, 72, 36, 24  # hours
LOST = 15 * 24  # with no reading at all between two high ones, it is one flood, unless they are this far from each other
SILENT = 60  # a gauge that died with the river high does not say when the water went away: the film goes on for this long at least
FAR = 48  # a warning is never credited with more than this
NEAR = 6  # forecasts closer than this are joined by a line
WARNINGS = ("observation", "attention", "alarm")
HOUR = timedelta(hours=1)


def runs(level: np.ndarray, line: float) -> list[tuple[int, int]]:
    """The first and the last hour of each flood."""
    over = np.flatnonzero(np.nan_to_num(level, nan=-np.inf) >= line)
    if not len(over):
        return []
    cuts = np.array([i for i in np.flatnonzero(np.diff(over) > QUIET) if over[i + 1] - over[i] > LOST or np.isfinite(level[over[i] + 1:over[i + 1]]).any()], dtype=int)
    return list(zip(over[np.r_[0, cuts + 1]].tolist(), over[np.r_[cuts, len(over) - 1]].tolist(), strict=True))


def whole(values: np.ndarray) -> list[int | None]:
    return [round(float(v)) if np.isfinite(v) else None for v in values]


def film(level: np.ndarray, clock: datetime, run: tuple[int, int], middle: np.ndarray, high: np.ndarray) -> dict:
    """`middle` and `high` are what had been said of each hour, on the same clock as the level."""
    first, last = run
    dead = not np.isfinite(level[last + 1:last + 7]).any()
    part = slice(max(0, first - BEFORE), min(len(level), (max(last, first + SILENT) if dead else last) + AFTER + 1))
    told = bool(np.isfinite(middle[part]).any())
    return {"start": clock + first * HOUR, "begins": clock + part.start * HOUR, "ended": len(level) - 1 - last > QUIET, "came": whole(level[part]),
            "middle": whole(middle[part]) if told else None, "high": whole(np.fmax(middle, high)[part]) if told else None}


def facts(level: np.ndarray, run: tuple[int, int]) -> dict:
    """The top of the flood, the hours to it, and the fastest that it came up, over three hours."""
    first, last = run
    top = first + int(np.nanargmax(level[first:last + 1]))
    # With the gauge dead at the top, the real one was never measured.
    alive = top + 1 >= len(level) or np.isfinite(level[top + 1:top + 7]).any()
    climb = level[max(0, first - 24):top + 1]
    by = (climb[3:] - climb[:-3]) / 3
    return {"peak_cm": round(float(level[top])), "hours_to_peak": float(top - first) if alive else None, "cm_per_hour": round(float(np.nanmax(by)), 1) if np.isfinite(by).any() else None}


def warned(start: datetime, said: list[tuple[datetime, str]]) -> dict[str, int | None]:
    """Hours before the flood at which each warning was first out: zero when it was not, nothing when nobody was forecasting."""
    before = [(hour, warning) for hour, warning in said if start - FAR * HOUR <= hour < start]
    out: dict[str, int | None] = {}
    for i, name in enumerate(WARNINGS):
        hours = [hour for hour, warning in before if warning in WARNINGS[i:]]
        out[f"{name}_h"] = None if not before else round((start - min(hours)) / HOUR) if hours else 0
    return out


def joined(said: dict[int, float], length: int) -> np.ndarray:
    """One value for each hour, from forecasts made every few hours."""
    out, known = np.full(length, np.nan), sorted(i for i in said if 0 <= i < length)
    for i in known:
        out[i] = said[i]
    for a, b in pairwise(known):
        if 1 < b - a <= NEAR:
            out[a:b + 1] = np.linspace(said[a], said[b], b - a + 1)
    return out


def renew(line: float, readings: dict[datetime, float], since: datetime, said: list[tuple], kept: dict | None) -> tuple[datetime, list[tuple[dict, dict]]]:
    """The floods of a gauge that began after the last one on record was over, that one included if it is not. Returns also from when they count.

    `readings` go back to `since`; what is older comes from the film on record. `said` has the hour, the warning, and the likely and the high level twelve hours later.
    """
    ongoing = kept is not None and not kept["ended"]
    clock = min(since, kept["begins"]) if ongoing else since
    end = max([*readings, *([kept["begins"] + (len(kept["came"]) - 1) * HOUR] if ongoing else [])], default=since)
    at = lambda hour: round((hour - clock) / HOUR)
    level, middle, high = np.full(at(end) + 1, np.nan), {}, {}
    if ongoing:
        old = {column: {at(kept["begins"]) + i: float(v) for i, v in enumerate(kept[column] or []) if v is not None} for column in ("came", "middle", "high")}
        # A reading that was refused later is gone from the readings, and must not live on in the film.
        for i, v in old["came"].items():
            if i < at(since):
                level[i] = v
        middle, high = old["middle"], old["high"]
    for hour, cm in readings.items():
        level[at(hour)] = cm
    for hour, _, likely, far in said:
        if likely is not None:
            middle[at(hour) + AHEAD], high[at(hour) + AHEAD] = likely, max(likely, far if far is not None else likely)
    sides = joined(middle, len(level)), joined(high, len(level))
    floor = kept["begins"] if ongoing else kept["begins"] + len(kept["came"]) * HOUR if kept else clock
    # With the river already over the level at the first hour, nobody knows when it began.
    fresh = [run for run in runs(level, line) if run[0] > 0 and clock + run[0] * HOUR >= floor]
    warnings = [(hour, warning) for hour, warning, *_ in said]
    return floor, [(film(level, clock, run, *sides), {"start": clock + run[0] * HOUR, **facts(level, run), **warned(clock + run[0] * HOUR, warnings)}) for run in fresh]


def top_of(now: int, before: int | None, came: list[int | None]) -> int:
    """A peak on record higher than all that the gauge had said was measured later, by somebody. If not, it came from a reading, and falls with it."""
    return max(now, before) if before and before > max((v for v in came if v is not None), default=0) + 1 else now


def grow(link: psycopg.Connection) -> None:
    """Puts on the record what the last readings show, for every place."""
    towns: dict[str, tuple[float, list[str]]] = {}
    for slug, gauge, line in link.execute("select slug, gauge, flood from places").fetchall():
        towns.setdefault(gauge, (line, []))[1].append(slug)
    since = link.execute("select min(at) from readings").fetchone()[0]
    readings, said = {gauge: {} for gauge in towns}, {gauge: [] for gauge in towns}
    for code, at, cm in link.execute("select code, at, cm from readings where code = any(%s) and cm is not null", (list(towns),)):
        readings[code][at] = cm
    for code, *row in link.execute("select code, hour, warning, h12, h12_high from forecasts where code = any(%s) and hour >= %s order by hour", (list(towns), since - FAR * HOUR)):
        said[code].append(tuple(row))
    names = ("start", "begins", "ended", "came", "middle", "high")
    latest = {gauge: dict(zip(names, row, strict=True)) for gauge, *row in link.execute(f"select distinct on (gauge) gauge, {', '.join(names)} from films order by gauge, start desc")}
    for gauge, (line, slugs) in towns.items():
        kept = latest.get(gauge)
        floor, found = renew(line, readings[gauge], since, said[gauge], kept)
        if not found and (kept is None or kept["ended"]):
            continue
        with link.transaction(), link.cursor() as cursor:
            # What people found out later, such as a peak read from the marks on the walls, stays.
            known = cursor.execute("select max(peak_cm), max(observation_h), max(attention_h), max(alarm_h) from floods where slug = any(%s) and start >= %s", (slugs, floor)).fetchone()
            cursor.execute("delete from films where gauge = %s and start >= %s", (gauge, floor))
            cursor.execute("delete from floods where slug = any(%s) and start >= %s", (slugs, floor))
            for i, (one, fact) in enumerate(found):
                if i == 0 and kept and not kept["ended"]:
                    fact["peak_cm"] = top_of(fact["peak_cm"], known[0], kept["came"])
                    fact |= {f"{name}_h": fact[f"{name}_h"] if fact[f"{name}_h"] is not None else before for name, before in zip(WARNINGS, known[1:], strict=True)}
                cursor.execute(f"insert into films (gauge, {', '.join(one)}) values (%s{', %s' * len(one)})", (gauge, *one.values()))
                for slug in slugs:
                    cursor.execute(f"insert into floods (slug, {', '.join(fact)}) values (%s{', %s' * len(fact)})", (slug, *fact.values()))
        for one, fact in found:
            print("flood", ", ".join(slugs), fact["start"], "top", fact["peak_cm"], "cm,", len(one["came"]), "hours", "" if one["ended"] else "and going on")
    link.commit()
