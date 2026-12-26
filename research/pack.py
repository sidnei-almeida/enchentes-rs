"""Packs what the live forecast needs to run anywhere: the past, cut at an hour, and the models of research/final.py.

Run: python -m research.pack <folder> [2026-12-20T00]   (without the hour, everything there is)
"""
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl

from pipeline.basins import BANDS, POINTS, weights
from pipeline.bed import USED, moved, step
from pipeline.clean import gated
from pipeline.forecast_rain import POINTS as FORECAST
from pipeline.gauge_rain import REACH, WRONG_CLOCK
from pipeline.gauges import RAW
from pipeline.live import WINDOW
from pipeline.next_rain import RINGS
from research.final import NEXT
from research.river import CENTRE
from research.trial import TOWNS


def main() -> None:
    out, until = Path(sys.argv[1]), datetime.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else None
    (out / "satellite").mkdir(parents=True)
    hourly = pl.scan_parquet("data/hourly.parquet")
    until = until or hourly.select(pl.col("at").max()).collect().item()
    used = sorted({g for code, (_, above, rain, _) in TOWNS.items() for g in (code, *above, *rain)})
    stations = pl.read_parquet("data/stations.parquet").unique("code")
    lately = hourly.filter(pl.col("at") > until - timedelta(days=120), pl.col("rain").is_not_null()).select("code").unique().collect()["code"].to_list()
    with np.load("data/satellite/2023-09.npz") as month:
        lat, lon = month["lat"], month["lon"]
    share = weights(lat, lon)
    np.savez_compressed(out / "weights.npz", **{f"{code}|{name}": share[code][name] for code in POINTS for name in BANDS})
    np.savez(out / "bed.npz", **{f"{code}|{NEXT}|{name}": part for code in USED for name, part in zip(("level", "step"), step(code, moved(code, NEXT), NEXT), strict=True)})
    need = np.flatnonzero(sum(w for bands in share.values() for w in bands.values()) > 0)
    around = stations.filter(pl.col("code").is_in(lately), ~pl.col("code").is_in(WRONG_CLOCK))
    x, y = around["lon"].to_numpy(), around["lat"].to_numpy()
    near = np.hypot((lon[need, None] - x) * 97, (lat[need, None] - y) * 111).min(0) < REACH
    close = set(around["code"].to_numpy()[near])
    near |= np.min([np.hypot((x - b) * 97, (y - a) * 111) for a, b in set(CENTRE.values())], 0) < RINGS[-1][1]
    codes = sorted({*used, *around["code"].to_numpy()[near]})
    past = hourly.filter(pl.col("code").is_in(codes), pl.col("at") <= until)
    keep = past.filter(pl.col("code").is_in(used) | (pl.col("at") > until - WINDOW - timedelta(days=2))).collect()
    keep.write_parquet(out / "hourly.parquet")
    rows = []
    for code in codes:
        level = pl.concat([pl.read_parquet(f, columns=["at", "level"]) for f in sorted(RAW.glob(f"{code}-*.parquet"))]).filter(pl.col("at") <= until)
        usual = level.filter(pl.col("level") != 0)["level"].median()
        rows.append((code, usual, code in used and gated(past.filter(code=code).select("at", "level").sort("at").collect()), code in used, code in close))
    pl.DataFrame(rows, schema={"code": pl.String, "usual": pl.Float64, "gated": pl.Boolean, "used": pl.Boolean, "close": pl.Boolean}, orient="row").write_parquet(out / "gauges.parquet")
    for name in ("gauge-rain", "basin-rain", "dams"):
        pl.scan_parquet(f"data/{name}.parquet").filter(pl.col("at") <= until).collect().write_parquet(out / f"{name}.parquet")
    for name in ("issued-rain", "older-jma"):
        pl.scan_parquet(f"data/{name}.parquet").filter(pl.col("at") <= until + timedelta(hours=24)).collect().write_parquet(out / f"{name}.parquet")
    for path in sorted(Path("data/satellite").glob("????-??.npz")):
        if until - WINDOW - timedelta(days=33) < datetime.fromisoformat(f"{path.stem}-01") <= until:
            with np.load(path) as month:
                known = month["hours"].astype("datetime64[us]") <= np.datetime64(until) - np.timedelta64(2, "h")  # hours in UTC, five hours late
                np.savez_compressed(out / "satellite" / path.name, rain=month["rain"][known], lat=month["lat"], lon=month["lon"], hours=month["hours"][known])
    for name in ("stations.parquet", "oni.txt", "rain-forecast.parquet"):
        shutil.copy(f"data/{name}", out / name)
    # The rain forecast over each basin, as research/network_data.py makes it: 20 points to the land of each town.
    places = np.array(sorted(FORECAST))
    away = np.hypot((lon[:, None] - places[:, 1]) * 97, (lat[:, None] - places[:, 0]) * 111)
    pull = np.where(away <= np.sort(away, 1)[:, 2:3], 1 / (away**2 + 100), 0)
    whole = np.stack([sum(share[c].values()) for c in POINTS])
    np.savez(out / "pull.npz", pull=(whole @ (pull / pull.sum(1, keepdims=True))).T / whole.sum(1), codes=np.array(list(POINTS)))
    shutil.copytree("data/final", out / "final", ignore=shutil.ignore_patterns("water-*"))
    (out / "until.txt").write_text(until.isoformat())
    print(len(codes), "gauges,", sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) // 10**6, "MB until", until)


if __name__ == "__main__":
    main()
