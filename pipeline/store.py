"""Puts in the database what the dashboard shows: small tables only, the free plan holds 1 GB.

`fixed` writes what changes with a study (places, homes at each level, speed of the rise, streets, past floods, how the warnings did).
`live <log>` adds the forecasts that pipeline/live.py kept in a folder. `now` asks ANA for the last days of the gauges on the screen, in calm
weather too, when the forecast leaves the gauges alone. `recent` adds the last weeks of the checked readings.
Needs NEON_URL. Run: python -m pipeline.store fixed | recent | live <log> | now
"""
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import polars as pl
import psycopg

from pipeline.clean import clean, gated
from pipeline.gauges import fetch
from pipeline.towns import LEVELS

PLACES = {  # slug: name, gauge, river, valley, order from the head of the valley, lon, lat
    "mucum": ("Muçum", "86510000", "Rio Taquari", "Taquari", 1, -51.8686, -29.1650), "encantado": ("Encantado", "86720000", "Rio Taquari", "Taquari", 2, -51.8697, -29.2361),
    "lajeado": ("Lajeado", "86879300", "Rio Taquari", "Taquari", 3, -51.9650, -29.4660), "estrela": ("Estrela", "86879300", "Rio Taquari", "Taquari", 4, -51.9560, -29.5000),
    "nova-palmira": ("Nova Palmira", "87160000", "Rio Caí", "Caí", 1, -51.1889, -29.3356), "sao-sebastiao-do-cai": ("São Sebastião do Caí", "87170000", "Rio Caí", "Caí", 2, -51.3770, -29.5880),
    "montenegro": ("Montenegro", "87270000", "Rio Caí", "Caí", 3, -51.4610, -29.6890),
}
UPSTREAM = {  # the gauges whose water passes by each one, nearest first
    "86510000": ["86472600", "86472000", "86500000", "86160000"], "86720000": ["86510000", "86560000", "86472600"], "86879300": ["86720000", "86780000", "86510000"],
    "87160000": ["87150000"], "87170000": ["87165001", "87163000", "87160000", "87168000"], "87270000": ["87170000", "87230000", "87165001"],
}
TABLES = {
    "places": "slug text primary key, name text, gauge text, river text, valley text, place_order int, lon real, lat real, attention int, alert int, flood int",
    "gauges": "code text primary key, name text, river text, lon real, lat real, feeds text[], usual real, gated boolean",
    "risk": "slug text, level int, source text, home int, home_low int, home_high int, school int, school_high int, health int, health_high int, floods int, hours real, hours_fastest real, primary key (slug, level)",
    "streets": "slug text, street text, bridge boolean, kind text, level int, primary key (slug, street, bridge)",
    "floods": "slug text, start timestamp, peak_cm int, hours_to_peak real, cm_per_hour real, observation_h int, attention_h int, alarm_h int, primary key (slug, start)",
    "scores": "slug text, warning text, years int, floods int, warned int, median_hours real, false_warnings int, false_per_year real, primary key (slug, warning)",
    "past": "slug text, flood text, at timestamp, came real, middle_6h real, high_6h real, middle_12h real, high_12h real, primary key (slug, flood, at)",
    "readings": "code text, at timestamp, cm real, rain real, primary key (code, at)",
    "forecasts": "code text, hour timestamp, made timestamp, warning text, gauge text, last_seen_h int, last_level real, h6 real, h6_high real, h12 real, h12_high real, storm real, primary key (code, hour)",
}
NOVA = [("observation", 6, 12, 12, 21.0, 30, 5.0), ("attention", 6, 12, 12, 9.5, 28, 4.7), ("alarm", 6, 12, 12, 7.5, 9, 1.5)]  # its exam, 2021 to 2026 (README)
KEPT = 45  # days of readings


def put(link: psycopg.Connection, table: str, rows: pl.DataFrame, whole: bool = False) -> None:
    """Writes the rows over the ones with the same key. `whole` first empties the table: what it had and is not here any more is gone."""
    columns = [c.split()[0] for c in TABLES[table].split(", primary key (")[0].split(", ")]
    keys = TABLES[table].split("primary key (")[1].rstrip(")").split(", ") if "primary key (" in TABLES[table] else columns[:1]
    # A hole in the data is an empty cell, never a NaN: the screen would draw one as a number.
    rows = rows.select(columns).unique(keys, keep="last").with_columns(pl.selectors.float().fill_nan(None))
    with link.cursor() as cursor:
        cursor.execute(f"create table if not exists {table} ({TABLES[table]})")
        cursor.execute(f"create temp table fresh (like {table}) on commit drop")
        with cursor.copy(f"copy fresh ({', '.join(columns)}) from stdin") as copy:
            for row in rows.iter_rows():
                copy.write_row(row)
        if whole:
            cursor.execute(f"delete from {table}")
        rest = [c for c in columns if c not in keys]
        cursor.execute(f"insert into {table} select * from fresh on conflict ({', '.join(keys)}) do update set {', '.join(f'{c} = excluded.{c}' for c in rest)}")
    link.commit()
    print(table, rows.height)


def fixed(link: psycopg.Connection) -> None:
    slugs = {name: slug for slug, (name, *_) in PLACES.items()}
    named = lambda table: table.with_columns(slug=pl.col("town").replace_strict(slugs, default=None)).drop_nulls("slug")
    put(link, "places", pl.DataFrame([(slug, *rest[:4], *rest[4:], *LEVELS[rest[1]]) for slug, rest in PLACES.items()], orient="row",
                                     schema=["slug", "name", "gauge", "river", "valley", "place_order", "lon", "lat", "attention", "alert", "flood"]), whole=True)
    used = {g for g in UPSTREAM} | {g for feeds in UPSTREAM.values() for g in feeds}
    stations = pl.read_parquet("data/stations.parquet").filter(pl.col("code").is_in(list(used)))
    small = {"Das": "das", "Do": "do", "Da": "da", "De": "de", "Dos": "dos"}
    title = lambda s: " ".join(small.get(w.capitalize(), w.capitalize()) for w in s.split())
    hourly = pl.read_parquet("data/hourly.parquet").with_columns(pl.col("code").cast(pl.String)).filter(pl.col("code").is_in(list(used)))
    habit = pl.DataFrame([(code, one["level"].median(), gated(one)) for (code,), one in hourly.group_by(["code"])], orient="row", schema=["code", "usual", "gated"])
    put(link, "gauges", stations.join(habit, on="code").select("usual", "gated", "code", pl.col("name").map_elements(title, return_dtype=pl.String), pl.col("river").map_elements(title, return_dtype=pl.String), "lon", "lat",
                                        feeds=pl.col("code").map_elements(lambda c: [k for k, v in UPSTREAM.items() if c in v], return_dtype=pl.List(pl.String))), whole=True)
    levels = pl.read_csv("data/rise-levels.csv").select("town", "level", "floods", "hours", "hours_fastest")
    put(link, "risk", named(pl.read_csv("data/risk.csv").join(levels, on=["town", "level"], how="left")), whole=True)
    put(link, "streets", named(pl.read_csv("data/streets.csv")).with_columns(pl.col("level").cast(pl.Int32)), whole=True)
    warned = pl.read_csv("reports/metrics/floods.csv", try_parse_dates=True).select("town", start=pl.col("flood").cast(pl.Datetime("us")), observation_h="observation_hours", attention_h="attention_hours", alarm_h="alarm_hours")
    warned = pl.concat([warned, warned.filter(pl.col("town") == "Estrela").with_columns(town=pl.lit("Lajeado"))])
    rose = pl.read_csv("data/rise.csv", try_parse_dates=True).with_columns(pl.col("start").cast(pl.Datetime("us")), pl.col("peak_cm").cast(pl.Int32))
    put(link, "floods", named(rose.join(warned, on=["town", "start"], how="left")), whole=True)
    scores = named(pl.read_csv("reports/metrics/towns.csv")).select("slug", "years", "floods", "false_warnings", "median_hours", warning="level", warned="warned_3h_or_more", false_per_year="false_per_year")
    nova = pl.DataFrame([("nova-palmira", *row) for row in NOVA], orient="row", schema=["slug", "warning", "years", "floods", "warned", "median_hours", "false_warnings", "false_per_year"])
    twin = scores.filter(pl.col("slug") == "estrela").with_columns(slug=pl.lit("lajeado"))  # the same gauge
    put(link, "scores", pl.concat([scores, twin.select(scores.columns), nova.select(scores.columns)], how="vertical_relaxed"), whole=True)
    put(link, "past", named(pl.read_csv("reports/metrics/hydrographs.csv", try_parse_dates=True)).rename(
        {"came_cm": "came", **{f"{side}_{h}h_before_cm": f"{side}_{h}h" for side in ("middle", "high") for h in (6, 12)}}), whole=True)


def recent(link: psycopg.Connection) -> None:
    codes = [*UPSTREAM, *(g for feeds in UPSTREAM.values() for g in feeds)]
    hourly = pl.read_parquet("data/hourly.parquet").with_columns(pl.col("code").cast(pl.String)).filter(pl.col("code").is_in(codes))
    put(link, "readings", hourly.filter(pl.col("at") > hourly["at"].max() - timedelta(days=KEPT)).select("code", "at", "rain", cm="truth"))


def live(link: psycopg.Connection, log: Path) -> None:
    text = {"code": pl.String}
    said = pl.concat([pl.read_csv(p, schema_overrides=text, try_parse_dates=True) for p in sorted(log.glob("forecasts-*.csv"))[-2:]], how="diagonal_relaxed")
    put(link, "forecasts", said.rename({"level": "warning", "if_the_storm_came_here": "storm"}).sort("made"))


def now(link: psycopg.Connection) -> None:
    """The last days again at every run: what was late, or lost while ANA was down, comes in the next one."""
    habit = {code: (usual, dam) for code, usual, dam in link.execute("select code, usual, gated from gauges").fetchall()}
    link.commit()  # ANA may take minutes, and the database does not wait for it with a transaction open

    def one(code: str) -> pl.DataFrame | None:
        try:  # a broken gauge is found by its last three weeks
            came = fetch(code, date.today() - timedelta(days=24), date.today() + timedelta(days=1), tries=3, wait=40)
        except OSError as error:
            print(code, "did not come:", type(error).__name__)
            return None
        return clean(came.select("at", "level", "rain"), *habit[code]).select(pl.lit(code).alias("code"), "at", "rain", cm="truth") if came.height else None

    with ThreadPoolExecutor(4) as pool:
        parts = [part for part in pool.map(one, habit) if part is not None]
    if not parts:
        raise SystemExit("no gauge came")
    whole = pl.concat(parts).drop_nulls("cm")
    put(link, "readings", whole.filter(pl.col("at") > whole["at"].max() - timedelta(days=5)))
    with link.cursor() as cursor:
        cursor.execute("delete from readings where at < (select max(at) from readings) - make_interval(days => %s)", (KEPT,))
    link.commit()


def address() -> str:
    """From the environment, or from .env on the owner's machine."""
    if "NEON_URL" in os.environ:
        return os.environ["NEON_URL"]
    return next(line.split("=", 1)[1].strip().strip("'\"") for line in Path(".env").read_text().splitlines() if line.startswith("NEON_URL"))


if __name__ == "__main__":
    with psycopg.connect(address(), connect_timeout=30) as opened:
        {"fixed": lambda: fixed(opened), "recent": lambda: recent(opened), "live": lambda: live(opened, Path(sys.argv[2])), "now": lambda: now(opened)}[sys.argv[1]]()
