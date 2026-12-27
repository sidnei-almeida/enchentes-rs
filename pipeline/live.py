"""Forecasts from now on, with what is known at this hour and nothing else, and keeps them before the river answers.

`base/` holds the past and the models (research/pack.py). Each run asks the sources for what is new, builds the same
tables that the exam used and writes one line per town in log/forecasts-<month>.csv. A source that does not answer is
written down too, in log/runs-<month>.csv, and the forecast goes on with what is left: a silent gauge has its own model.
log/readings-<month>.csv says when each reading of the towns arrived, which the archives do not keep.
ANA takes a second for each gauge. The far ones only say if a storm is coming this way, so in calm weather they are left alone,
and one run in two does nothing unless `now` is given.
Run: python -m pipeline.live <base> <state> <log> [now]
"""
import csv
import http.client
import io
import json
import os
import pickle
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl

from pipeline import basins, gauge_rain, satellite
from pipeline.bed import known
from pipeline.clean import clean
from pipeline.next_rain import beside, day_before, tell
from pipeline.river import River
from pipeline.towns import LEVELS
from pipeline.watershed import LATE

DAMS = "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/dados_hidrologicos_ho/DADOS_HIDROLOGICOS_HO_{0:%Y_%m}.parquet"
WINDOW = timedelta(days=24)  # of every gauge of the state before the first new hour: a broken one is found by its last three weeks
KEYS = ["lat", "lon", "at"]
PATIENCE = 240  # seconds with ANA, which on a bad day takes ten for each gauge; the machine is free for a number of minutes a month
SLACK = 150  # cm added for the high side when only the satellite is left: the exam of research/dark.py


def newest(old: pl.DataFrame, new: pl.DataFrame, keys: list[str]) -> pl.DataFrame:
    return pl.concat([old, new.select(old.columns).cast(old.schema)]).unique(keys, keep="last").sort(keys)


# What the sources have that we do not.

def stormy(base: Path, state: Path, now: datetime) -> bool:
    """If it rains or may rain, with some slack: in other hours the models do not read the gauges far away (pipeline/next_rain.py)."""
    near = day_before(pl.Series("at", [now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=h) for h in range(1, 25)]), state).sum(0)
    with np.load(base / "pull.npz") as pull:
        told = near @ pull["pull"]
    fallen = []
    for code in pl.read_parquet(base / "gauges.parquet").filter("close")["code"]:
        if (path := state / f"raw/{code}.parquet").exists():
            fallen.append(pl.read_parquet(path).filter(pl.col("at") > now - timedelta(hours=24), pl.col("rain").is_between(0, 120))["rain"].sum())
    return bool(near.max() > 17 or told.max() > 5.5 or (fallen and np.quantile(fallen, 0.75) > 10))


def quiet(log: Path, kind: str, now: datetime) -> bool:
    """One run in two can do less, if no place had a warning in the last one. A river goes on rising after the rain: weather alone never says so."""
    files = sorted(log.glob(f"{kind}-*.csv"))
    if not files or not now.hour // 3 % 2:
        return False
    last = pl.read_csv(files[-1], try_parse_dates=True).filter(pl.col("made") == pl.col("made").max())
    return now - last["made"][0] < timedelta(hours=7) and (last["level"] == "none").all()


def gauges(base: Path, state: Path, now: datetime) -> str:
    """Readings of the gauges since the last ones we have."""
    from pipeline.gauges import fetch

    folder = state / "raw"
    folder.mkdir(parents=True, exist_ok=True)
    known = pl.read_parquet(base / "gauges.parquet")
    until = datetime.fromisoformat((base / "until.txt").read_text().strip())

    def one(code: str, start: datetime) -> int:
        path = folder / f"{code}.parquet"
        old = pl.read_parquet(path) if path.exists() else None
        since = max(old["at"].max(), start) if old is not None and old.height else start
        new = fetch(code, (since - timedelta(days=1)).date(), now.date(), tries=2, wait=25)
        whole = new if old is None else newest(old, new, ["at"])
        whole.filter(pl.col("at") > until - timedelta(days=4)).write_parquet(path)
        return whole.height - (0 if old is None else old.height)

    enough = time.time() + PATIENCE

    def tried(job: tuple[str, datetime]) -> int | None:
        try:
            return one(*job) if time.time() < enough else None
        except Exception:  # noqa: BLE001 - the service is down or slow: the others still count
            return None

    got: list = []
    with ThreadPoolExecutor(2) as pool:
        for which, start in ((pl.col("used"), until), (pl.col("close") & ~pl.col("used"), until), (~pl.col("close") & ~pl.col("used"), max(until, now - timedelta(days=1)))):
            if got and (all(n is None for n in got) or (start != until and not stormy(base, state, now))):
                break  # nobody answers, or it is calm: do not knock on the other doors
            # The ones that waited longest go first, so that a slow day does not always leave out the same.
            codes = sorted(known.filter(which)["code"], key=lambda code: path.stat().st_mtime if (path := folder / f"{code}.parquet").exists() else 0)
            got += list(pool.map(tried, [(code, start) for code in codes]))
    return f"{sum(n is not None for n in got)} of {len(got)} gauges, {sum(n or 0 for n in got)} new"


def rain_seen(base: Path, state: Path, now: datetime) -> str:
    """Satellite rain of the hours that are missing, by month as in pipeline/satellite.py. Hours are UTC here."""
    clock = (now + timedelta(hours=3)).replace(minute=0, second=0, microsecond=0)
    start = datetime.fromisoformat((base / "until.txt").read_text().strip()) - WINDOW
    hours, got = [clock - timedelta(hours=h) for h in range(int((clock - start).total_seconds() // 3600))][::-1], 0
    bad, why = 0, ""
    link = http.client.HTTPSConnection(satellite.HOST, timeout=30)
    for path in {state / f"satellite/{h:%Y-%m}.npz": None for h in hours}:
        mine = [h for h in hours if f"{h:%Y-%m}" == path.stem]
        with np.load(path if path.exists() else max(path.parent.glob("????-??.npz"))) as kept:
            lat, lon = kept["lat"], kept["lon"]
            have = {h.item(): row for h, row in zip(kept["hours"].astype("datetime64[us]"), kept["rain"], strict=True)} if path.exists() else {}
        for hour in mine:
            if hour in have and (have[hour] != satellite.MISSING).any():
                continue
            try:
                link.request("GET", satellite.SOURCE.format(hour))
                reply = link.getresponse()
                body = reply.read()
                if reply.status == 200:
                    have[hour], got = satellite.tenths(satellite.read(body)[0]), got + 1
            except Exception as error:  # noqa: BLE001 - an hour that is broken there must not take the others with it
                bad, why = bad + 1, type(error).__name__
                link.close()
                if bad == 6:
                    break
        order = sorted(have)
        if order:
            np.savez_compressed(path, rain=np.stack([have[h] for h in order]), lat=lat, lon=lon, hours=np.array(order, "datetime64[h]"))
    if bad and not got:
        raise ConnectionError(why)
    return f"{got} hours" + (f", {bad} failed: {why}" if bad else "")


def rain_told(state: Path, now: datetime) -> str:
    """Rain forecast a day before for the last days and the next one, as in the tables of the exam."""
    from pipeline.issued_rain import MODELS, POINTS

    names = [*MODELS, "jma_seamless"]
    url = ("https://previous-runs-api.open-meteo.com/v1/forecast?hourly=precipitation_previous_day1&past_days=7&forecast_days=3&timezone=America/Sao_Paulo"
           f"&models={','.join(names)}&latitude={','.join(str(a) for a, _ in POINTS)}&longitude={','.join(str(b) for _, b in POINTS)}")
    with urllib.request.urlopen(url, timeout=60) as reply:
        answers = json.load(reply)
    frames = [pl.DataFrame({"at": a["hourly"]["time"], **{m: pl.Series(a["hourly"][f"precipitation_previous_day1_{m}"], dtype=pl.Float64) for m in names}}).select(
        pl.lit(lat).alias("lat"), pl.lit(lon).alias("lon"), pl.col("at").str.to_datetime("%Y-%m-%dT%H:%M"), *names) for (lat, lon), a in zip(POINTS, answers, strict=True)]
    rows = pl.concat(frames).filter(pl.any_horizontal(pl.col(names).is_not_null()))
    for name, new in (("issued-rain", rows), ("older-jma", rows.rename({"jma_seamless": "mm"}).drop_nulls("mm"))):
        newest(pl.read_parquet(state / f"{name}.parquet"), new, KEYS).write_parquet(state / f"{name}.parquet")
    return f"until {rows['at'].max():%d %Hh}"


def dams(state: Path, now: datetime) -> str:
    old, late = pl.read_parquet(state / "dams.parquet"), []
    months = sorted({(now - timedelta(days=3)).replace(day=1).date(), now.replace(day=1).date()})
    for month in months:
        try:
            with urllib.request.urlopen(DAMS.format(month), timeout=60) as reply:
                new = pl.read_parquet(io.BytesIO(reply.read()))
        except Exception as error:  # noqa: BLE001 - the file of a new month comes late, and the month before must not wait for it
            late.append(f"{month:%Y-%m} {type(error).__name__}")
            continue
        name = pl.col("nom_reservatorio").str.strip_chars()
        old = newest(old, new.filter(name.is_in(old["dam"].unique().to_list())).select(
            dam=name, at=pl.col("din_instante").cast(pl.Datetime("us")).dt.round("1h"), up="val_nivelmontante", out="val_vazaodefluente", inn="val_vazaoafluente"), ["dam", "at"])
    if len(late) == len(months):
        raise ConnectionError(late[-1])
    old.write_parquet(state / "dams.parquet")
    return f"until {old.drop_nulls('out')['at'].max():%d %Hh}" + (f", without {', '.join(late)}" if late else "")


# The same tables as in the exam.

def assemble(base: Path, state: Path, world: Path, hour: datetime) -> None:
    """Builds in `world` what the models read, as known at `hour`."""
    until, told = datetime.fromisoformat((base / "until.txt").read_text().strip()), hour + timedelta(hours=24)
    (world / "recent/data/satellite").mkdir(parents=True)
    (world / "data").mkdir()
    for name in ("stations.parquet", "weights.npz", "bed.npz", "oni.txt", "rain-forecast.parquet"):
        for place in (world / "data", world / "recent/data"):
            (place / name).symlink_to((base / name).resolve())
    frames = [pl.read_parquet(base / "hourly.parquet")]
    habit = {code: (usual, gated) for code, usual, gated, _ in pl.read_parquet(base / "gauges.parquet").select("code", "usual", "gated", "used").iter_rows()}
    for path in sorted((state / "raw").glob("*.parquet")):
        raw = pl.read_parquet(path).filter(pl.col("at") <= hour)
        if raw.height:
            fresh = clean(raw, *habit[path.stem]).filter(pl.col("at") > until, pl.col("at") <= hour)
            frames.append(fresh.select(pl.lit(path.stem).alias("code"), "at", "level", "truth", "rain"))
    hourly = pl.concat(frames)
    hourly.write_parquet(world / "data/hourly.parquet")
    hourly.filter(pl.col("at") > until - WINDOW).write_parquet(world / "recent/data/hourly.parquet")
    for path in sorted((state / "satellite").glob("????-??.npz")):
        with np.load(path) as kept:
            here = kept["hours"].astype("datetime64[us]") - np.timedelta64(3, "h")
            known = (here > np.datetime64(until - WINDOW)) & (here <= np.datetime64(hour))
            if known.any():
                np.savez(world / "recent/data/satellite" / path.name, rain=kept["rain"][known], lat=kept["lat"], lon=kept["lon"], hours=kept["hours"][known])
    back = os.getcwd()
    os.chdir(world / "recent")
    try:
        basins.main()
        gauge_rain.main()
    finally:
        os.chdir(back)
    for name in ("gauge-rain", "basin-rain"):
        old, new = pl.read_parquet(base / f"{name}.parquet"), pl.read_parquet(world / f"recent/data/{name}.parquet")
        pl.concat([old, new.filter(pl.col("at") > until).select(old.columns).cast(old.schema)]).sort("code", "at").write_parquet(world / f"data/{name}.parquet")
    for name, last in (("issued-rain", told), ("older-jma", told), ("dams", hour)):
        pl.read_parquet(state / f"{name}.parquet").filter(pl.col("at") <= last).write_parquet(world / f"data/{name}.parquet")
    os.chdir(world)
    from research import trial

    trial.LAST = told
    grid = pl.DataFrame({"at": pl.datetime_range(pl.datetime(2018, 6, 1), told, "1h", eager=True)})
    with np.load(base / "pull.npz") as pull:
        np.savez("data/network.npz", coming=(day_before(grid["at"]) @ pull["pull"]).astype(np.float32), codes=pull["codes"])


def forecast(code: str, base: Path) -> dict:
    """What the models say of one town at the last hour of the world being used, 24 hours before the end of its tables."""
    from research import blind, final, hybrid, physical
    from research.ladder import storm_here
    from research.river import CENTRE, next_hours

    kept = pickle.loads((base / "final" / f"{code}.pkl").read_bytes())
    numbers, curve, line, year = kept["numbers"], kept["curve"], LEVELS[code][2], final.NEXT
    data, land = physical.load(code, known(code, year))
    k, count = data.height - 25, data.height
    asked, now = np.array([k]), data[f"now{code}"].to_numpy().astype(float)
    seen = np.where(np.isfinite(now), curve.to_flow(np.nan_to_num(now)), 0)
    river, near = River(land.gauges, land.area, land.distance), day_before(data["at"])
    fallen = np.nan_to_num(land.gauges) @ land.area / land.area.sum()
    middle, high = tell(kept["rain"], fallen, land.coming, near, beside(data["at"], *CENTRE[code]), asked)
    said: dict = {}
    for end, after in {"": np.zeros((1, 24)), "f": next_hours(land.coming, asked), "m": middle, "k": high}.items():
        for name, heard in (("", seen), ("blind_", np.zeros(count))):
            runs = [river.run(p, heard, asked, after) for p in numbers["river"]]
            ahead = np.mean([curve.to_level(a) for _, a in runs], 0)[0]
            said["now"] = np.mean([curve.to_level(alone) for alone, _ in runs], 0)
            for what, value in ((f"h{h}", ahead[h - 1]) for h in final.AHEAD):
                said[f"{name}{what}{end}"] = np.full(count, value)
            said[f"{name}top{end}"] = np.full(count, ahead.max())
    town = hybrid.Town(code, {f"past|{year}|{key}": value.astype(np.float32) for key, value in said.items()},
                       {f"past|{year}|{key}": value.astype(np.float32) for key, value in physical.speak(land, numbers["physical"].astype(float), numbers["line"].astype(float)).items()}, known(code, year))
    here, view, models = slice(k, k + 1), blind.View(town, year), kept["models"]
    unseen = np.hstack([view.x, blind.last_seen(view.now, view.rise, view.alone, blind.silence(view.now))])[here]
    without = {h: models["blind", h](unseen, view.base(h)[here])[:, 0] for h in blind.AHEAD}
    sees = bool(np.isfinite(town.now[k]))
    if sees:
        answers = {h: {name: models[name, h](x[here], base[here])[:, 0] for name, (x, base) in final.inputs(town, h).items()} for h in final.AHEAD}
        told = {h: np.maximum((a["+ river"] + a["river + trees"]) / 2, a["+ physical"]) for h, a in answers.items()}
    else:
        told = {h: without[h] for h in final.AHEAD}
    # No gauge of the basin at all, as when the service of ANA is down: only the satellite is left, and it is much worse.
    rain = pl.read_parquet("data/gauge-rain.parquet").filter(pl.col("code") == code, pl.col("at") > data["at"][k] - timedelta(hours=3), pl.col("at") <= data["at"][k])
    dark = not sees and not rain["gauges"].sum()
    if dark:
        late = asked - LATE
        far = np.mean([curve.to_level(River(land.rain, land.area, land.distance).run(p, np.zeros(count), late, next_hours(land.coming, late))[1]) for p in numbers["river"]], 0)[0]
        told = {h: far[h + LATE - 1] + np.array([0, SLACK]) for h in final.AHEAD}
    storm = float(storm_here(river, curve, numbers["river"], seen, near, asked)[0])
    passes = [max(told[h][side] for h in final.AHEAD) >= line for side in (0, 1)]
    level = "alarm" if passes[0] else "attention" if passes[1] else "observation" if storm >= line else "none"
    heard = pl.scan_parquet("data/hourly.parquet").filter(pl.col("code") == code, pl.col("level").is_not_null()).select("at", "level").last().collect()
    ago = int((data["at"][k] - heard["at"][0]).total_seconds() // 3600)
    return {"level": level, "gauge": "speaks" if sees else "all silent" if dark else "silent", "last_seen_h": ago, "last_level": float(heard["level"][0]),
            "now_without_gauge": float(without[0][0]), **{f"h{h}{side}": float(told[h][i]) for h in final.AHEAD for i, side in enumerate(("", "_high"))},
            **{f"h{h}_without_gauge": float(without[h][0]) for h in final.AHEAD}, "if_the_storm_came_here": storm}


def write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="") as file:
        table = csv.DictWriter(file, rows[0].keys())
        if new:
            table.writeheader()
        table.writerows({k: round(v, 1) if isinstance(v, float) else v for k, v in row.items()} for row in rows)


def arrived(base: Path, state: Path, log: Path, stamp: str) -> None:
    """Readings of the gauges of the towns that were not there in the last run."""
    marks, rows = state / "arrived.json", []
    last = json.loads(marks.read_text()) if marks.exists() else {}
    for code in pl.read_parquet(base / "gauges.parquet").filter("used")["code"]:
        if (path := state / f"raw/{code}.parquet").exists():
            new = pl.read_parquet(path).filter(pl.col("at") > datetime.fromisoformat(last.get(code, "2000-01-01")))
            rows += [{"seen": stamp, "code": code, "at": f"{at:%Y-%m-%dT%H:%M}", "level": level, "rain": rain} for at, level, rain in new.select("at", "level", "rain").iter_rows()] if code in last else []
            last[code] = max(new["at"].max().isoformat(), last.get(code, "")) if new.height else last.get(code, "2000-01-01")
    marks.write_text(json.dumps(last))
    if rows:
        write(log / f"readings-{stamp[:7]}.csv", rows)


def main() -> None:
    base, state, log = (Path(a).resolve() for a in sys.argv[1:4])
    if not (state / "satellite").exists():  # the first run, or the machine that kept the state forgot it
        (state / "satellite").mkdir(parents=True, exist_ok=True)
        for path in (base / "satellite").glob("*.npz"):
            (state / "satellite" / path.name).write_bytes(path.read_bytes())
        for name in ("issued-rain", "older-jma", "dams"):
            (state / f"{name}.parquet").write_bytes((base / f"{name}.parquet").read_bytes())
    local = datetime.now(UTC).replace(tzinfo=None) - timedelta(hours=3)
    hour, stamp, run = local.replace(minute=0, second=0, microsecond=0), local.isoformat(timespec="seconds"), {}
    for name, ask in {"rain_forecast": lambda: rain_told(state, local), "satellite": lambda: rain_seen(base, state, local),
                      "dams": lambda: dams(state, local), "gauges": lambda: gauges(base, state, local)}.items():
        start = time.time()
        try:
            run[name] = ask()
        except Exception as error:  # noqa: BLE001 - goes on without this source, and says so
            run[name] = f"failed: {type(error).__name__}"
        run[f"{name}_s"] = round(time.time() - start)
        print(name, run[name], run[f"{name}_s"], "s", flush=True)
        if name == "rain_forecast" and "now" not in sys.argv and quiet(log, "forecasts", local) and not stormy(base, state, local):
            return print("calm: the next run will do")
    arrived(base, state, log, stamp)
    with tempfile.TemporaryDirectory() as folder:
        assemble(base, state, Path(folder), hour)
        rows = [{"made": stamp, "hour": hour.isoformat(timespec="minutes"), "code": code, **forecast(code, base)} for code in basins.POINTS]
        os.chdir(base)
    write(log / f"forecasts-{date.today():%Y-%m}.csv", rows)
    write(log / f"runs-{date.today():%Y-%m}.csv", [{"made": stamp, **run}])
    for row in rows:
        print(row, flush=True)


if __name__ == "__main__":
    main()
