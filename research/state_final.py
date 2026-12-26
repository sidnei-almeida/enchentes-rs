"""The models of the other rivers with everything learned, and what they need to run anywhere: <folder>/state/.

The margins come from the years left out in research/state.py, so that exam comes first.
Run: python -m research.state_final <folder> [gauge ... | margins]
"""
import os

os.environ["OMP_NUM_THREADS"] = "1"
import json
import pickle
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import polars as pl

from pipeline import state_model as model
from pipeline.basins import weights
from pipeline.clean import gated
from pipeline.state import BANDS, PLACES
from research.state import LAST, OUT, load, missed


def one(job: tuple[str, str]) -> tuple[str, list[str]]:
    code, folder = job
    world = load(code)
    ready = model.fit(world, code, np.ones(len(world.at), bool), world.at >= LAST - np.timedelta64(24 * 45, "h"))
    Path(folder, f"{code}.pkl").write_bytes(pickle.dumps(ready))
    return code, ready.gauges


def margins(folder: Path) -> None:
    out = {}
    for code in PLACES:
        with np.load(OUT / f"{code}.npz") as kept:
            said = {h: (kept[f"middle{h}"], kept[f"high{h}"]) for h in model.LEADS}
        out[code] = {"usual": float(np.nanmedian(load(code).truth[code]))} | {str(h): round(v, 1) for h, v in missed(code, said).items()}
    (folder / "margins.json").write_text(json.dumps(out))


def main() -> None:
    folder = Path(sys.argv[1]) / "state"
    folder.mkdir(parents=True, exist_ok=True)
    margins(folder)
    if sys.argv[2:] == ["margins"]:
        return
    with ProcessPoolExecutor(10, mp_context=get_context("spawn")) as pool:
        hears = dict(pool.map(one, [(code, str(folder)) for code in sys.argv[2:] or PLACES]))
    kept = folder / "hears.json"
    hears = (json.loads(kept.read_text()) if kept.exists() else {}) | hears
    kept.write_text(json.dumps(hears))
    stations = {row["code"]: row for row in pl.read_parquet("data/stations.parquet").iter_rows(named=True)}
    with np.load("data/satellite/2018-06.npz") as month:
        share = weights(month["lat"], month["lon"], {c: p.drains or (stations[c]["lon"], stations[c]["lat"]) for c, p in PLACES.items()}, BANDS)
    np.savez_compressed(folder / "land.npz", names=np.array([f"{c}|{b}" for c in share for b in BANDS]), columns=np.column_stack([share[c][b] for c in share for b in BANDS]).astype(np.float32))
    shutil.copy("data/state-shares.json", folder / "shares.json")
    # Every gauge of the map: the places, what they hear, and all the others that still speak and are not of a dam.
    helps = {g for some in hears.values() for g in some}
    hourly = pl.scan_parquet("data/hourly.parquet").select("code", "at", "level", "truth")
    last = hourly.filter(pl.col("truth").is_not_null()).group_by("code").agg(pl.col("at").max(), n=pl.len()).collect()
    alive = set(last.filter(pl.col("at") > pl.lit(LAST).cast(pl.Datetime("us")) - pl.duration(days=20), pl.col("n") > 400)["code"])
    codes = sorted({c for c in alive if c in stations and stations[c]["source"] != "Setor Elétrico"} | helps | set(PLACES))
    rows = []
    for (code,), mine in hourly.filter(pl.col("code").is_in(codes)).collect().sort("code", "at").group_by(["code"]):
        truth = mine["truth"].drop_nulls()
        marks = [truth.quantile(q) for q in (0.5, 0.9, 0.99)] + [truth.max()]
        rows.append((code, mine["level"].median(), gated(mine.select("at", "level")), 0 if code in PLACES else 1 if code in helps else 2, marks, mine.drop_nulls("truth")["at"].min().year))
    pl.DataFrame(rows, orient="row", schema={"code": pl.String, "usual": pl.Float64, "gated": pl.Boolean, "turn": pl.Int32, "marks": pl.List(pl.Float64), "since": pl.Int32}).write_parquet(folder / "gauges.parquet")
    print(len(rows), "gauges;", len(hears), "models;", sum(p.stat().st_size for p in folder.iterdir()) // 10**6, "MB")


if __name__ == "__main__":
    main()
