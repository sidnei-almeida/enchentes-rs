"""Is the live forecast the one that was examined? Runs pipeline/live.py as if it were some past hour, from a pack cut
days before and only the readings that had come, and compares with the same models reading the tables of the exam.

The rain to come is told here by the fit that did not see its year, as in the exam; live it is the one that saw them all.
So the pack is changed, and serves only for this.
Run: python -m research.replay <pack> <empty folder> 2026-12-10T08 [another hour ...]
"""
import os
import pickle
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl

from pipeline import live
from pipeline.bed import known
from pipeline.gauges import RAW
from pipeline.next_rain import beside, day_before, likely
from pipeline.towns import LEVELS
from research import blind, final, hybrid, physical
from research.river import CENTRE
from research.trial import TOWNS


def exam(code: str, hours: list[datetime]) -> list[dict]:
    """The forecasts of the same models over the whole tables."""
    kept, water = (pickle.loads(Path(f"data/final/{name}.pkl").read_bytes()) for name in (code, f"water-{code}"))
    town = hybrid.Town(code, *({f"past|{final.NEXT}|{k}": v for k, v in water[part].items()} for part in ("river", "physical")), bed=known(code, final.NEXT))
    clock, view, out = town.data["at"].to_list(), blind.View(town, final.NEXT), []
    unseen = np.hstack([view.x, blind.last_seen(view.now, view.rise, view.alone, blind.silence(view.now))])
    for hour in hours:
        k = clock.index(hour)
        here, said = slice(k, k + 1), {"now_without_gauge": float(kept["models"]["blind", 0](unseen[k:k + 1], view.base(0)[k:k + 1])[0, 0])}
        for h in final.AHEAD:
            said[f"h{h}_without_gauge"] = float(kept["models"]["blind", h](unseen[here], view.base(h)[here])[0, 0])
            if np.isfinite(town.now[k]):
                a = {name: kept["models"][name, h](x[here], base[here])[:, 0] for name, (x, base) in final.inputs(town, h).items()}
                said[f"h{h}"], said[f"h{h}_high"] = np.maximum((a["+ river"] + a["river + trees"]) / 2, a["+ physical"]).tolist()
        out.append(said)
    return out


def rain_of_the_exam(code: str, year: int, kept: dict) -> dict:
    """The fits of the rain to come that did not see this year, learned from the whole tables."""
    data, land = physical.load(code)
    years, found = data["at"].dt.year().to_numpy(), {}
    fallen = np.nan_to_num(land.gauges) @ land.area / land.area.sum()
    likely(fallen, land.coming, day_before(data["at"]), beside(data["at"], *CENTRE[code]), np.where(years == year, final.NEXT, years), final.NEXT, np.array([0]), found)
    return {n: (trees, line, kept[n][2]) for n, (trees, line, _) in found.items()}


def main() -> None:
    base, place, hours = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), [datetime.fromisoformat(a) for a in sys.argv[3:]]
    until, repo = datetime.fromisoformat((base / "until.txt").read_text()), Path.cwd()
    told = {code: exam(code, hours) for code in TOWNS}
    for path in (base / "final").glob("*.pkl"):
        kept = pickle.loads(path.read_bytes())
        path.write_bytes(pickle.dumps(kept | {"rain": rain_of_the_exam(path.stem, hours[0].year, kept["rain"])}))
    codes = pl.read_parquet(base / "gauges.parquet")["code"].to_list()
    for i, hour in enumerate(hours):
        os.chdir(repo)
        state, world = place / f"state{i}", place / f"world{i}"
        (state / "raw").mkdir(parents=True), (state / "satellite").mkdir(), world.mkdir()
        for code in codes:
            files = [f for y in (hour.year - 1, hour.year) if (f := RAW / f"{code}-{y}.parquet").exists()]
            pl.concat([pl.read_parquet(f) for f in files]).filter(pl.col("at") > until - timedelta(days=4), pl.col("at") <= hour).write_parquet(state / f"raw/{code}.parquet")
        for path in Path("data/satellite").glob(f"{hour.year}-??.npz"):
            with np.load(path) as month:
                come = month["hours"].astype("datetime64[us]") - np.timedelta64(3, "h") <= np.datetime64(hour) - np.timedelta64(5, "h")
                if come.any():
                    np.savez(state / "satellite" / path.name, rain=month["rain"][come], lat=month["lat"], lon=month["lon"], hours=month["hours"][come])
        for name, last in (("issued-rain", 24), ("older-jma", 24), ("dams", -2)):
            pl.read_parquet(f"data/{name}.parquet").filter(pl.col("at") <= hour + timedelta(hours=last)).write_parquet(state / f"{name}.parquet")
        live.assemble(base, state, world, hour)
        for code in TOWNS:
            said = live.forecast(code, base)
            gap = max(abs(said[k] - v) for k, v in told[code][i].items())
            print(f"{hour:%Y-%m-%d %Hh} {TOWNS[code][0]:22} {said['level']:11} last {said['last_level'] or 0:5.0f} cm, 12 h ahead {said['h12']:5.0f} to {said['h12_high']:5.0f} (flood {LEVELS[code][2]}),"
                  f" farthest from the exam {gap:.3f} cm in {len(told[code][i])} answers", flush=True)


if __name__ == "__main__":
    main()
