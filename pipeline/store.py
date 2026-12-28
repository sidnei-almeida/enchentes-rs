"""Puts in the database what the dashboard shows: small tables only, the free plan holds 1 GB.

`fixed` writes what changes with a study (places, homes at each level, speed of the rise, streets, past floods, how the warnings did).
`live <log>` adds the forecasts that pipeline/live.py and pipeline/state_live.py kept in a folder. `now <file>` adds the last days of every gauge,
which pipeline/state_live.py leaves in a file, and the floods that they show, with their films. `recent` adds the last weeks of the checked readings.
Needs NEON_URL. Run: python -m pipeline.store fixed <base> | recent | live <log> | now <file>
"""
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl
import psycopg

from pipeline import films, state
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
    "places": "slug text primary key, name text, gauge text, river text, valley text, place_order int, lon real, lat real, attention int, alert int, flood int, source text, feeds text[]",
    "gauges": "code text primary key, name text, river text, lon real, lat real, feeds text[], usual real, gated boolean, town text, marks real[], since int",
    "risk": "slug text, level int, source text, home int, home_low int, home_high int, school int, school_high int, health int, health_high int, floods int, hours real, hours_fastest real, primary key (slug, level)",
    "streets": "slug text, street text, bridge boolean, kind text, level int, primary key (slug, street, bridge)",
    "floods": "slug text, start timestamp, peak_cm int, hours_to_peak real, cm_per_hour real, observation_h int, attention_h int, alarm_h int, primary key (slug, start)",
    "films": "gauge text, start timestamp, begins timestamp, ended boolean, came int[], middle int[], high int[], primary key (gauge, start)",
    "scores": "slug text, warning text, years int, floods int, warned int, median_hours real, false_warnings int, false_per_year real, primary key (slug, warning)",
    "past": "slug text, flood text, at timestamp, came real, middle_6h real, high_6h real, middle_12h real, high_12h real, primary key (slug, flood, at)",
    "readings": "code text, at timestamp, cm real, rain real, primary key (code, at)",
    "passes": "slug text, at timestamp, cm real, km2 real, drawn real, shared real, apart real, sees real, wind boolean, next timestamp, shape text, primary key (slug, at)",  # by pipeline/passes.py
    "forecasts": "code text, hour timestamp, made timestamp, warning text, gauge text, last_seen_h int, last_level real, h6 real, h6_high real, h12 real, h12_high real, storm real, h24 real, h24_high real, h48 real, h48_high real, primary key (code, hour)",
}
NOVA = [("observation", 6, 12, 12, 21.0, 30, 5.0), ("attention", 6, 12, 12, 9.5, 28, 4.7), ("alarm", 6, 12, 12, 7.5, 9, 1.5)]  # its exam, 2021 to 2026 (README)
KEPT = 45  # days of readings


def put(link: psycopg.Connection, table: str, rows: pl.DataFrame, whole: bool = False, until: datetime | None = None) -> None:
    """Writes the rows over the ones with the same key. `whole` first empties the table: what it had and is not here any more is gone. `until` leaves what started later."""
    columns = [c.split()[0] for c in TABLES[table].split(", primary key (")[0].split(", ")]
    keys = TABLES[table].split("primary key (")[1].rstrip(")").split(", ") if "primary key (" in TABLES[table] else columns[:1]
    # A hole in the data is an empty cell, never a NaN: the screen would draw one as a number.
    rows = rows.select(columns).unique(keys, keep="last").with_columns(pl.selectors.float().fill_nan(None))
    with link.cursor() as cursor:
        cursor.execute(f"create table if not exists {table} ({TABLES[table]})")
        for column in TABLES[table].split(", primary key (")[0].split(", "):  # one that came later
            cursor.execute(f"alter table {table} add column if not exists {column.replace(' primary key', '')}")
        cursor.execute(f"create temp table fresh (like {table}) on commit drop")
        with cursor.copy(f"copy fresh ({', '.join(columns)}) from stdin") as copy:
            for row in rows.iter_rows():
                copy.write_row(row)
        if whole:
            cursor.execute(f"delete from {table}" + (" where start <= %s" if until else ""), (until,) if until else None)
        rest = [c for c in columns if c not in keys]
        cursor.execute(f"insert into {table} ({', '.join(columns)}) select {', '.join(columns)} from fresh on conflict ({', '.join(keys)}) do update set {', '.join(f'{c} = excluded.{c}' for c in rest)}")
    link.commit()
    print(table, rows.height)


def titled(text: str) -> str:
    small = {"das", "do", "da", "de", "dos", "e", "a", "o"}
    return " ".join(w if w in small and i else w[:1].upper() + w[1:] for i, w in enumerate(text.lower().split())).replace("Cgh", "CGH").replace("Pch", "PCH").replace("Uhe", "UHE")


def fixed(link: psycopg.Connection, base: Path) -> None:
    slugs = {name: slug for slug, (name, *_) in PLACES.items()} | {p.name: p.slug for p in state.PLACES.values()}
    named = lambda table: table.with_columns(slug=pl.col("town").replace_strict(slugs, default=None)).drop_nulls("slug")
    stations = pl.read_parquet("data/stations.parquet").unique("code")
    spot = {row["code"]: row for row in stations.iter_rows(named=True)}
    hears = json.loads((base / "state/hears.json").read_text())
    names = ["slug", "name", "gauge", "river", "valley", "place_order", "lon", "lat", "attention", "alert", "flood", "source", "feeds"]
    rows = [(slug, *rest, *LEVELS[rest[1]], "SGB", UPSTREAM[rest[1]]) for slug, rest in PLACES.items()]
    # Down each river in the order of its water, after the ones of the two valleys.
    rows += [(p.slug, p.name, code, p.river, p.basin, 0 if p.slug == "santa-tereza" else 10 + i, spot[code]["lon"], spot[code]["lat"], *p.levels, p.source, hears.get(code, [])) for i, (code, p) in enumerate(state.PLACES.items())]
    put(link, "places", pl.DataFrame(rows, orient="row", schema=dict.fromkeys(names, pl.String) | dict.fromkeys(("place_order", "attention", "alert", "flood"), pl.Int32) | dict.fromkeys(("lon", "lat"), pl.Float64) | {"feeds": pl.List(pl.String)}), whole=True)
    title = lambda name: pl.col(name).map_elements(titled, return_dtype=pl.String)
    put(link, "gauges", pl.read_parquet(base / "state/gauges.parquet").join(stations, on="code").select("code", "usual", "gated", "marks", "since", "lon", "lat", title("name"), title("river"), title("town"),
                                                                                                feeds=pl.lit(None, pl.List(pl.String))), whole=True)
    levels = pl.read_csv("data/rise-levels.csv").select("town", "level", "floods", "hours", "hours_fastest")
    put(link, "risk", named(pl.read_csv("data/risk.csv").join(levels, on=["town", "level"], how="left")), whole=True)
    put(link, "streets", named(pl.read_csv("data/streets.csv")).with_columns(pl.col("level").cast(pl.Int32)), whole=True)
    warned = pl.read_csv("reports/metrics/floods.csv", try_parse_dates=True).select("town", start=pl.col("flood").cast(pl.Datetime("us")), observation_h="observation_hours", attention_h="attention_hours", alarm_h="alarm_hours")
    warned = pl.concat([warned, warned.filter(pl.col("town") == "Estrela").with_columns(town=pl.lit("Lajeado"))])
    rose = pl.read_csv("data/rise.csv", try_parse_dates=True).with_columns(pl.col("start").cast(pl.Datetime("us")), pl.col("peak_cm").cast(pl.Int32))
    others = pl.read_parquet("data/floods.parquet").with_columns(pl.col("peak_cm").cast(pl.Int32))
    # The floods that the live runs found after the end of this history stay.
    end = pl.scan_parquet("data/hourly.parquet").select(pl.col("at").max()).collect().item()
    put(link, "films", pl.read_parquet("data/films.parquet"), whole=True, until=end)
    put(link, "floods", pl.concat([named(rose.join(warned, on=["town", "start"], how="left")), named(others)], how="diagonal_relaxed").with_columns(pl.col("observation_h").cast(pl.Int32)), whole=True, until=end)
    scores = named(pl.read_csv("reports/metrics/towns.csv")).select("slug", "years", "floods", "false_warnings", "median_hours", warning="level", warned="warned_3h_or_more", false_per_year="false_per_year")
    nova = pl.DataFrame([("nova-palmira", *row) for row in NOVA], orient="row", schema=["slug", "warning", "years", "floods", "warned", "median_hours", "false_warnings", "false_per_year"])
    twin = scores.filter(pl.col("slug") == "estrela").with_columns(slug=pl.lit("lajeado"))  # the same gauge
    rest = named(pl.read_csv("reports/metrics/state-places.csv")).select(scores.columns)
    put(link, "scores", pl.concat([scores, twin.select(scores.columns), nova.select(scores.columns), rest], how="vertical_relaxed"), whole=True)
    put(link, "past", named(pl.read_csv("reports/metrics/hydrographs.csv", try_parse_dates=True)).rename(
        {"came_cm": "came", **{f"{side}_{h}h_before_cm": f"{side}_{h}h" for side in ("middle", "high") for h in (6, 12)}}), whole=True)


def recent(link: psycopg.Connection) -> None:
    codes = [code for (code,) in link.execute("select code from gauges").fetchall()]
    hourly = pl.scan_parquet("data/hourly.parquet").filter(pl.col("code").is_in(codes)).collect()
    put(link, "readings", hourly.filter(pl.col("at") > hourly["at"].max() - timedelta(days=KEPT)).select("code", "at", "rain", cm="truth").filter(pl.col("cm").is_not_null() | pl.col("rain").is_not_null()))


def live(link: psycopg.Connection, log: Path) -> None:
    text = {"code": pl.String}
    files = [p for kind in ("forecasts", "state") for p in sorted(log.glob(f"{kind}-*.csv"))[-2:]]
    said = pl.concat([pl.read_csv(p, schema_overrides=text, try_parse_dates=True) for p in files], how="diagonal_relaxed")
    said = said.with_columns(pl.lit(None, pl.Float64).alias(c) for c in ("h24", "h24_high", "h48", "h48_high", "if_the_storm_came_here") if c not in said.columns)
    put(link, "forecasts", said.rename({"level": "warning", "if_the_storm_came_here": "storm"}).sort("made"))


def now(link: psycopg.Connection, file: Path) -> None:
    """The last days again at every run: what was late, or lost while ANA was down, comes in the next one."""
    read = pl.read_parquet(file).select("code", "at", "rain", cm="truth")
    # An hour whose level was lost or refused still has its rain. One that looked right before and was refused later loses its level here.
    put(link, "readings", read)
    with link.cursor() as cursor:
        cursor.execute("delete from readings where cm is null and rain is null")
        cursor.execute("delete from readings where at < (select max(at) from readings) - make_interval(days => %s)", (KEPT,))
    link.commit()
    films.grow(link)


def address() -> str:
    """From the environment, or from .env on the owner's machine."""
    if "NEON_URL" in os.environ:
        return os.environ["NEON_URL"]
    return next(line.split("=", 1)[1].strip().strip("'\"") for line in Path(".env").read_text().splitlines() if line.startswith("NEON_URL"))


if __name__ == "__main__":
    with psycopg.connect(address(), connect_timeout=30) as opened:
        {"fixed": lambda: fixed(opened, Path(sys.argv[2])), "recent": lambda: recent(opened), "live": lambda: live(opened, Path(sys.argv[2])), "now": lambda: now(opened, Path(sys.argv[2]))}[sys.argv[1]]()
