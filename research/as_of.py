"""Builds every input again as if the last thing known were hour T, to find anything that comes from the future.

Run: python -m research.as_of <repo> <empty folder> 2023-09-04T08, and then research/leaks.py with the same three.
"""

import os
import sys
from pathlib import Path

import numpy as np
import polars as pl

repo, world, T = Path(sys.argv[1]), Path(sys.argv[2]), np.datetime64(sys.argv[3], "h")
t = pl.lit(T.astype("datetime64[us]").item())
if __name__ == "__main__":
    (world / "data/satellite").mkdir(parents=True, exist_ok=True)
    from pipeline.clean import clean

    frames = []
    for code in sorted({f.name[:8] for f in (repo / "data/raw").glob("*.parquet")}) if (repo / "data/raw").exists() else []:
        q = pl.concat([pl.read_parquet(f) for f in (repo / "data/raw").glob(f"{code}-*.parquet")]).filter(pl.col("at") <= t)
        if q.height:
            frames.append(clean(q).select(pl.lit(code).alias("code"), "at", "level", "truth", "rain"))
    pl.concat(frames).filter(pl.col("at") <= t).write_parquet(world / "data/hourly.parquet")
    for f in ("stations", "areas"):
        os.symlink(repo / f"data/{f}.parquet", world / f"data/{f}.parquet")
    os.symlink(repo / "data/basins", world / "data/basins")
    for f in ("older-jma", "issued-rain"):
        pl.read_parquet(repo / f"data/{f}.parquet").filter(pl.col("at") <= t + pl.duration(hours=24)).write_parquet(world / f"data/{f}.parquet")
    for f in sorted((repo / "data/satellite").glob("*.npz")):
        z = dict(np.load(f))
        local = z["hours"].astype("datetime64[h]") - np.timedelta64(3, "h")
        ok = local <= T - np.timedelta64(5, "h")
        if ok.all():
            os.symlink(f, world / "data/satellite" / f.name)
        elif ok.any():
            z["rain"] = np.where(ok[:, None], z["rain"], 65535).astype(z["rain"].dtype)
            np.savez(world / "data/satellite" / f.name, **z)
    os.chdir(world)
    from research import network_data, network_physical

    whole = np.load(repo / "data/network.npz")
    network_data.main([str(c) for c in whole["codes"]])
    by = dict(zip(map(str, whole["codes"]), np.load(repo / "data/network-physical.npz")["numbers"]))
    codes = [str(c) for c in np.load("data/network.npz")["codes"]]
    flows, rains = zip(
        *[
            network_physical.say((i, by[c])) if c in by else (np.full((len(whole["at"]), 5), np.nan), np.full((len(whole["at"]), 4), np.nan))
            for i, c in enumerate(codes)
        ]
    )
    np.savez("data/network-physical.npz", flow=np.stack(flows, 1).astype(np.float32), late=np.stack(rains, 1))
