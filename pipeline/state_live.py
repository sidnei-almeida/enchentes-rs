"""The other rivers of the state, now: the readings of every gauge that speaks, and the forecast of the places of pipeline/state.py.

First the readings are asked and written in <state>/now.parquet, the last days of all the gauges, so that the screen has the river even if
the rest fails. Then one line for each place goes to <log>/state-<month>.csv, before the river answers.
Run: python -m pipeline.state_live <base> <state> <log>
"""
import json
import pickle
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl

from pipeline import state_model as model
from pipeline.clean import clean
from pipeline.gauges import fetch
from pipeline.live import newest, write
from pipeline.state import BANDS, PLACES

DAYS = 24  # of each gauge: a broken one is found by its last three weeks
SHOWN = 6  # days kept for the screen
PATIENCE = 270  # seconds with ANA
JUST = 900  # seconds: what pipeline/live.py asked in this same run is not asked again
TOLD = "https://previous-runs-api.open-meteo.com/v1/forecast?hourly=precipitation_previous_day1,precipitation_previous_day2&models=jma_seamless&past_days=3&forecast_days=4&timezone=America/Sao_Paulo"


def quiet(log: Path, now: datetime) -> bool:
    """One run in two leaves alone the gauges that no forecast hears, if no place had a warning: the free machine has a number of minutes."""
    files = sorted(log.glob("state-*.csv"))
    if not files or not now.hour // 3 % 2:
        return False
    last = pl.read_csv(files[-1], try_parse_dates=True).filter(pl.col("made") == pl.col("made").max())
    return now - last["made"][0] < timedelta(hours=7) and (last["level"] == "none").all()


def readings(base: Path, folder: Path, calm: bool) -> pl.DataFrame:
    """Checked hours of the last weeks. What was already asked is kept, here or by pipeline/live.py, so each run only asks for what is missing."""
    folder.mkdir(parents=True, exist_ok=True)
    today, enough = date.today(), time.time() + PATIENCE
    keep = datetime.combine(today, datetime.min.time()) - timedelta(days=DAYS)

    def one(row: tuple[str, float, bool, int]) -> pl.DataFrame | str:
        code, usual, dam, turn = row
        path = folder / f"{code}.parquet"
        old = pl.read_parquet(path) if path.exists() else None
        first = today - timedelta(days=DAYS) if old is None or not old.height else max(old["at"].max().date() - timedelta(days=1), today - timedelta(days=DAYS))
        why, asked = "late", folder.parent / f"raw/{code}.parquet"
        fresh = asked.exists() and time.time() - asked.stat().st_mtime < JUST
        new = pl.read_parquet(asked, columns=["at", "level", "rain"]) if fresh else None
        if new is not None and old is not None and new.height and new["at"].min() <= old["at"].max():
            old, why = newest(old, new, ["at"]).filter(pl.col("at") >= keep), ""
            old.write_parquet(path)
        elif calm and turn == 2:
            why = ""
        elif time.time() < enough:
            try:
                new = fetch(code, first, today + timedelta(days=1), tries=3, wait=30).select("at", "level", "rain")
                old = new if old is None else newest(old, new, ["at"])
                old = old.filter(pl.col("at") >= keep)
                old.write_parquet(path)
                why = ""
            except Exception as error:  # noqa: BLE001 - one gauge that fails does not silence the others
                why = str(getattr(error, "reason", error)) or type(error).__name__
        if old is None or not old.height:
            return why or "empty"
        return clean(old, usual, dam).select(pl.lit(code).alias("code"), "at", "level", "truth", "rain").with_columns(late=pl.lit(why))

    # The places first, then the gauges their forecasts hear, then the rest of the map.
    table = pl.read_parquet(base / "state/gauges.parquet").sort("turn")
    with ThreadPoolExecutor(3) as pool:
        got = list(pool.map(one, table.select("code", "usual", "gated", "turn").rows()))
    parts = [g for g in got if not isinstance(g, str)]
    bad = [g for g in got if isinstance(g, str)] + [g["late"][0] for g in parts if g["late"][0]]
    print(f"{len(got) - len(bad)} of {len(got)} gauges up to date", *(["; for example:", bad[0]] if bad else []), flush=True)
    if not parts:
        raise SystemExit("no gauge at all")
    return pl.concat(parts).drop("late")


def rain(base: Path, state: Path, at: np.ndarray) -> pl.DataFrame:
    """Satellite rain over each basin, from the months that pipeline/live.py keeps up to date."""
    with np.load(base / "state/land.npz") as kept:
        names, columns = [str(n) for n in kept["names"]], kept["columns"]
    out = []
    for path in sorted((state / "satellite").glob("????-??.npz"))[-3:]:
        with np.load(path) as month:
            here = month["hours"].astype("datetime64[us]") - np.timedelta64(3, "h")
            use = here >= at[0]
            if not use.any():
                continue
            fell = month["rain"][use]
        there = (fell != 65535).astype(np.float32)
        weight = there @ columns
        mean = np.where(weight > 0.5 * np.maximum(columns.sum(0), 1e-9), (fell * there / 10) @ columns / np.maximum(weight, 1e-9), np.nan)
        out.append(pl.DataFrame({"at": here[use]} | {n: mean[:, i] for i, n in enumerate(names)}))
    wide = pl.concat(out).unique("at").sort("at")
    codes = list(dict.fromkeys(n.split("|")[0] for n in names))
    return pl.concat([wide.select(pl.lit(c).alias("code"), "at", *(pl.col(f"{c}|{b}").alias(b) for b in BANDS)) for c in codes])


def told(base: Path, at: np.ndarray) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Rain announced one and two days before, until two days after the last hour."""
    shares = json.loads((base / "state/shares.json").read_text())
    points = sorted({(a, b) for one in shares.values() for a, b, _ in one})
    link = f"{TOLD}&latitude={','.join(str(a) for a, _ in points)}&longitude={','.join(str(b) for _, b in points)}"
    with urllib.request.urlopen(link, timeout=60) as reply:
        answers = json.load(reply)
    many, series = len(at) + 48, {}
    for point, answer in zip(points, answers, strict=True):
        where = (np.array(answer["hourly"]["time"], "datetime64[h]") - at[0]).astype(int)
        for i in (1, 2):
            value, line = np.array(answer["hourly"][f"precipitation_previous_day{i}"], float), np.full(many, np.nan)
            ok = (where >= 0) & (where < many)
            line[where[ok]] = value[ok]
            series[(*point, i)] = line
    out: dict = {}
    for key, used in shares.items():
        code, i = key.split("|")
        there = np.sum([np.isfinite(series[a, b, int(i)]) * s for a, b, s in used], 0)
        mean = np.sum([np.nan_to_num(series[a, b, int(i)]) * s for a, b, s in used], 0) / np.maximum(there, 1e-9)
        out.setdefault(code, [None, None])[int(i) - 1] = np.where(there > 0.5, mean, np.nan)
    return out


def warning(line: float, now: float, said: dict[int, tuple[float, float]]) -> str:
    """The likely level crosses the line: alarm. Only the high side does: attention."""
    middle, high = max(m for m, _ in said.values()), max(h for _, h in said.values())
    return "alarm" if max(now, middle) >= line else "attention" if high >= line else "none"


def main() -> None:
    base, state, log = (Path(a).resolve() for a in sys.argv[1:4])
    local = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=3)
    hourly = readings(base, state / "all", quiet(log, local))
    hourly.filter(pl.col("at") > local - timedelta(days=SHOWN)).drop_nulls("level").write_parquet(state / "now.parquet")
    hour = np.datetime64(local.replace(minute=0, second=0, microsecond=0), "h")
    first = hour - np.timedelta64(24 * 36, "h")
    at = np.arange(first, hour + np.timedelta64(1, "h"))
    try:
        announced = told(base, at)
    except Exception as error:  # noqa: BLE001 - the models know how to go without it
        print("no announced rain:", type(error).__name__)
        announced = {}
    world = model.world(hourly.filter(pl.col("at") <= hour.astype("datetime64[us]").item()), rain(base, state, at), announced, {}, str(first), hour)
    margins = json.loads((base / "state/margins.json").read_text())
    rows, stamp = [], local.isoformat(timespec="seconds")
    for code, place in PLACES.items():
        path = base / f"state/{code}.pkl"
        if not path.exists() or code not in world.level:
            continue
        ready = pickle.loads(path.read_bytes())
        for gauge in ready.gauges:  # one that did not come in these weeks is a hole, and the trees know holes
            for table in (world.level, world.truth, world.rain):
                table.setdefault(gauge, np.full(len(at), np.nan))
        if code not in world.land:
            world.land[code] = {}
        x, names = model.table(world, code, ready.gauges)
        x = np.column_stack([x[:, names.index(n)] if n in names else np.full(len(x), np.nan) for n in ready.names])
        now, age = (v[-1] for v in world.now(code))
        spoke = np.flatnonzero(np.isfinite(world.level[code]))
        if not np.isfinite(now) or not len(spoke):
            continue  # silent for half a day: the screen says that nothing can be said
        usual, missed = margins[code]["usual"], {h: margins[code][str(h)] for h in model.LEADS}
        wide = model.widen(np.array([now]), ready(x[-1:], np.array([now])), usual, place.levels[2], missed)
        said = {h: (float(m[0]), float(u[0])) for h, (m, u) in wide.items()}
        rows.append({"made": stamp, "hour": hour.astype("datetime64[us]").item().isoformat(timespec="minutes"), "code": code, "level": warning(place.levels[2], float(now), said),
                     "gauge": "speaks", "last_seen_h": int(age), "last_level": float(now), **{f"h{h}{side}": said[h][i] for h in model.LEADS for i, side in enumerate(("", "_high"))}})
    if rows:
        write(log / f"state-{local:%Y-%m}.csv", rows)
    print(len(rows), "of", len(PLACES), "places;", {n: sum(r["level"] == n for r in rows) for n in ("alarm", "attention", "none")})


if __name__ == "__main__":
    main()
