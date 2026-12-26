"""The exam of the places of pipeline/state.py: each year is forecast by a model that only saw the years before it.

Writes data/state-exam/<gauge>.npz with what was said at each hour. Run: python -m research.state [processes] [gauge ...] | report
"""
import os

os.environ["OMP_NUM_THREADS"] = "1"
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import polars as pl

from pipeline import state_model as model
from pipeline.state import PLACES
from research import counting

OUT = Path("data/state-exam")
YEARS = range(2022, 2027)
LAST = np.datetime64("2026-12-25T20")
SHARED = Path("data/state-world")
WORLDS: dict = {}


class Rows:
    """The series of every gauge in one file on disk, that all the processes read at the same time."""

    def __init__(self, name: str) -> None:
        self.rows = np.load(SHARED / f"{name}.npy", mmap_mode="r")
        self.where = {code: i for i, code in enumerate(np.load(SHARED / "codes.npy"))}

    def __contains__(self, code: str) -> bool:
        return code in self.where

    def __getitem__(self, code: str) -> np.ndarray:
        return np.array(self.rows[self.where[code]], float)


def share() -> None:
    above = model.above()
    wanted = list({c for code in PLACES for c in above[code]} | set(PLACES))
    hourly = pl.scan_parquet("data/hourly.parquet").filter(pl.col("code").is_in(wanted)).collect()
    world = model.world(hourly, pl.read_parquet("data/state-rain.parquet"), {}, above, "2018-06-01T00", LAST)
    SHARED.mkdir(exist_ok=True)
    codes = list(world.level)
    np.save(SHARED / "codes.npy", np.array(codes))
    np.save(SHARED / "at.npy", world.at)
    for name in ("level", "truth", "rain"):
        np.save(SHARED / f"{name}.npy", np.stack([getattr(world, name)[c] for c in codes]).astype(np.float32))
    np.savez(SHARED / "land.npz", **{f"{c}|{b}": v.astype(np.float32) for c, bands in world.land.items() for b, v in bands.items()})


def load(code: str) -> model.World:
    if code not in WORLDS:
        WORLDS.clear()
        at, land = np.load(SHARED / "at.npy"), {}
        told = (np.full(len(at) + 48, np.nan),) * 2
        with np.load(SHARED / "land.npz") as kept:
            land = {name.split("|")[1]: kept[name].astype(float) for name in kept.files if name.startswith(code)}
        if Path("data/state-told.npz").exists() and "NO_TOLD" not in os.environ:
            with np.load("data/state-told.npz") as kept:
                told = tuple(kept[f"{code}|{i}"][:len(at) + 48].astype(float) for i in (1, 2))
        WORLDS[code] = model.World(at, Rows("level"), Rows("truth"), Rows("rain"), {code: land}, {code: told}, model.above())
    return WORLDS[code]


def one(job: tuple[str, int]) -> tuple[str, int, list[str], dict]:
    code, test = job
    world = load(code)
    year = world.at.astype("datetime64[Y]").astype(int) + 1970
    use, here = year < test, year == test
    if (use & np.isfinite(world.truth[code])).sum() < 9000 or not np.isfinite(world.truth[code][here]).any():
        return code, test, [], {}
    recent = use & (world.at >= np.datetime64(f"{test - 1}-07-01"))
    ready = model.fit(world, code, use, recent)
    x, _ = model.table(world, code, ready.gauges)
    now = world.now(code)[0]
    return code, test, ready.gauges, {h: (m.astype(np.float32), u.astype(np.float32)) for h, (m, u) in ready(x[here], now[here]).items()}


def missed(code: str, said: dict[int, tuple[np.ndarray, np.ndarray]], without: int | None = None) -> dict[int, float]:
    """How far above the likely level the river came nine times in ten, with the water high. `without`: a year that is not looked at."""
    world, line = load(code), PLACES[code].levels[2]
    truth, now, year, out = world.truth[code], world.now(code)[0], world.at.astype("datetime64[Y]").astype(int) + 1970, {}
    usual = np.nanmedian(truth)
    for h, (middle, _) in said.items():
        then = model.after(truth, h)
        use = np.isfinite(middle) & np.isfinite(then) & (np.fmax(now, middle) > usual + 0.35 * (line - usual)) & (year != without)
        out[h] = float(np.quantile(np.maximum(then - middle, 0)[use], 0.9)) if use.sum() > 100 else 0.0
    return out


def judge(code: str, said: dict[int, tuple[np.ndarray, np.ndarray]]) -> dict:
    """Errors against leaving the river as it is, floods warned and false alarms."""
    world, line = load(code), PLACES[code].levels[2]
    truth, now = world.truth[code], world.now(code)[0]
    asked, usual = np.isfinite(said[24][0]), np.nanmedian(truth)
    row: dict = {"years": round(float(asked.sum()) / 8766, 1)}
    for h in model.LEADS:
        then = model.after(truth, h)
        busy = asked & np.isfinite(then) & (np.maximum(then, now) > usual + 0.35 * (line - usual))
        row |= {f"miss{h}": np.abs(said[h][0] - then)[busy].mean(), f"still{h}": np.abs(now - then)[busy].mean(), f"under{h}": (then[busy] <= said[h][1][busy]).mean()}
    counting.SOON, far = 60, 48
    level = np.where(asked, truth, np.nan)
    hits, _ = counting.floods(level, line)
    dry = ~(np.nan_to_num(now) >= line)
    for name, side in (("alarm", 0), ("attention", 1)):
        flag = dry & np.any([np.nan_to_num(said[h][side]) >= line for h in model.LEADS], 0)
        ahead = counting.leads(flag, hits, far)
        false, close, _ = counting.wrong(level, flag, line, 0.15 * (line - usual))
        row |= {f"{name}_caught": sum(a >= 3 for a in ahead), f"{name}_lead": float(np.median(ahead)) if ahead else np.nan, f"{name}_false": false, f"{name}_close": close}
        row[f"{name}_ahead"] = ahead
    return row | {"floods": len(hits), "hits": hits}


def episode(truth: np.ndarray, start: int, line: float) -> tuple[int, int]:
    """The highest level of a flood, and hours from its start to it: until three days below the line."""
    after = truth[start:start + 24 * 60]
    over = np.flatnonzero(np.nan_to_num(after) >= line)
    gaps = np.flatnonzero(np.diff(over) > counting.QUIET)
    top = after[:over[gaps[0]] + 1 if len(gaps) else over[-1] + 1]
    return round(float(np.nanmax(top))), int(np.nanargmax(top))


def publish(rows: list[dict], at: np.ndarray) -> None:
    """What the dashboard shows: how the warnings of each place did, and its floods one by one."""
    code_of, scores, floods = {p.name: c for c, p in PLACES.items()}, [], []
    for r in rows:
        code = code_of[r["place"]]
        truth, line = load(code).truth[code], PLACES[code].levels[2]
        for kind in ("alarm", "attention"):
            ahead = r[f"{kind}_ahead"]
            scores.append((r["place"], kind, max(1, round(r["years"])), len(ahead), r[f"{kind}_caught"], float(np.median(ahead)) if ahead else 0.0, r[f"{kind}_false"], round(r[f"{kind}_false"] / max(r["years"], 0.5), 1)))
        told = {h: (r["alarm_ahead"][i], r["attention_ahead"][i]) for i, h in enumerate(r["hits"])}
        for h in counting.floods(truth, line)[0]:
            peak, hours = episode(truth, h, line)
            floods.append((r["place"], at[h].astype("datetime64[us]").item(), hours, peak, None, None, told.get(h, (None, None))[1], told.get(h, (None, None))[0]))
    pl.DataFrame(scores, orient="row", schema=["town", "warning", "years", "floods", "warned", "median_hours", "false_warnings", "false_per_year"]).write_csv("reports/metrics/state-places.csv")
    pl.DataFrame(floods, orient="row", schema={"town": pl.String, "start": pl.Datetime("us"), "hours_to_peak": pl.Int64, "peak_cm": pl.Int64, "cm_per_hour": pl.Float64, "observation_h": pl.Int64, "attention_h": pl.Int64, "alarm_h": pl.Int64}).write_csv("reports/metrics/state-floods.csv")


def main() -> None:
    if sys.argv[1:] == ["report"]:
        return report(list(PLACES), np.load(SHARED / "at.npy"))
    workers, codes = int(sys.argv[1]) if len(sys.argv) > 1 else 11, sys.argv[2:] or list(PLACES)
    OUT.mkdir(exist_ok=True)
    start, found = time.time(), {}
    if not SHARED.exists():
        share()
    at = np.load(SHARED / "at.npy")
    year = at.astype("datetime64[Y]").astype(int) + 1970
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool:
        for job in as_completed([pool.submit(one, (code, y)) for y in YEARS for code in codes]):
            try:
                code, test, _, said = job.result()
            except Exception as error:  # noqa: BLE001 - one year of one place does not stop the others
                print("failed:", type(error).__name__, str(error)[:150], flush=True)
                continue
            if said:
                found.setdefault(code, {})[test] = said
    print(f"{time.time() - start:.0f} s")
    for code, tests in found.items():
        whole = {h: tuple(np.full(len(at), np.nan, np.float32) for _ in "mu") for h in model.LEADS}
        for test, said in tests.items():
            for h, sides in said.items():
                for i in (0, 1):
                    whole[h][i][year == test] = sides[i]
        np.savez_compressed(OUT / f"{code}.npz", at=at, **{f"{n}{h}": whole[h][i] for h in model.LEADS for i, n in enumerate(("middle", "high"))})
    report(codes, at)


def report(codes: list[str], at: np.ndarray) -> None:
    rows = []
    for code in codes:
        if not (OUT / f"{code}.npz").exists():
            print(PLACES[code].name, "not enough history")
            continue
        with np.load(OUT / f"{code}.npz") as kept:
            whole = {h: (kept[f"middle{h}"], kept[f"high{h}"]) for h in model.LEADS}
        # The margin of each year comes from the other ones.
        world = load(code)
        year, usual = world.at.astype("datetime64[Y]").astype(int) + 1970, np.nanmedian(world.truth[code])
        other = {y: missed(code, whole, y) for y in np.unique(year[np.isfinite(whole[24][0])]).tolist()}
        whole = model.widen(world.now(code)[0], whole, usual, PLACES[code].levels[2], {h: np.array([other[y][h] if y in other else 0.0 for y in year.tolist()]) for h in model.LEADS})
        rows.append({"place": PLACES[code].name, **judge(code, whole)})
    pl.DataFrame([{k: v for k, v in r.items() if not isinstance(v, list)} for r in rows]).write_csv(OUT / "scores.csv")
    if len(rows) > 20:
        publish(rows, at)
    print("place                yrs | miss cm (as it is)  6h        12h        24h        48h   | under high 24h | floods | alarm: caught lead false(close) | attention: caught lead false(close)")
    for r in rows:
        print(r["place"].ljust(20), r["years"], "|", "  ".join(f"{r[f'miss{h}']:4.0f} ({r[f'still{h}']:3.0f})" for h in model.LEADS), "|", f"{r['under24']:.2f}", "|", str(r["floods"]).rjust(3), "|",
              *(f"{r[f'{n}_caught']:3d} {r[f'{n}_lead']:4.0f}h {r[f'{n}_false']:3d} ({r[f'{n}_close']})  |" for n in ("alarm", "attention")))


if __name__ == "__main__":
    main()
