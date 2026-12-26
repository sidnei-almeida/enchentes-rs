"""Every model in the same exam, town by town: floods caught, hours of warning, false alarms and September 2023.

All models answer for the same hours: a year that one of them could not forecast is left out for all.
Reads what research.hybrid and research/said.py left in data/. Run: python -m research.compare
"""
from datetime import datetime
from pathlib import Path

import numpy as np
import polars as pl

from pipeline.towns import LEVELS
from research.trial import HOURS, YEARS, score

USED = ("86510000", "86720000", "86879300", "87170000", "87270000")
Pairs = list[tuple[np.ndarray, np.ndarray]]


def mean(*models: Pairs) -> Pairs:
    return [tuple(np.mean([m[h][side] for m in models], 0) for side in (0, 1)) for h in range(2)]


def main() -> None:
    with np.load("data/network.npz") as d:
        codes, hours, size, middle = [str(c) for c in d["codes"]], d["at"].astype("datetime64[us]"), d["size"], d["middle"]
        levels, now = d["truth"] * size + middle, d["level"] * size + middle
    with np.load("data/said.npz") as saved:
        said = {k.split("|")[1]: saved[k] for k in saved if k.startswith("past|")}
    names = dict(pl.read_parquet("data/stations.parquet").select("code", "name").iter_rows())
    for code in [*USED, *[c for c in LEVELS if c not in USED and c in codes]]:
        r, flood = codes.index(code), LEVELS[code][2]
        data = pl.DataFrame({"at": hours, "truth": levels[:, r].astype(float)}).with_columns(pl.col("truth").fill_nan(None))
        year, level = data["at"].dt.year().to_numpy(), levels[:, r].astype(float)
        models: dict[str, Pairs] = {}
        if (path := Path(f"data/hybrid-{code}-past.npz")).exists():
            with np.load(path) as saved:
                for name in ("+ physical", "+ river", "river + trees", "together"):
                    models[name] = [tuple(saved[f"{name}|{h}"]) for h in HOURS]
        for kind, table in said.items():
            out = table[:, r].astype(float) * size[r] + middle[r]
            models[kind] = [(out[:, h, 0], np.maximum(out[:, h, 0], out[:, h, 1])) for h in range(2)]
        models["three networks"] = mean(models["before"], models["best1"], models["best2"])
        if "together" in models:
            models["together and networks"] = mean(models["together"], models["three networks"])
        models["river already high"] = [(now[:, r].astype(float),) * 2] * 2
        told = {n: {y for y in YEARS if np.isfinite(p[0][0][year == y]).sum() > 2000} for n, p in models.items()}
        common = sorted(set.intersection(*told.values()))
        print(f"== {names[code]}{'' if code in USED else ' (never looked at)'}, {common[0]} to {common[-1]}" if common else f"== {names[code]}: no year in common")
        for name, pairs in models.items():
            pairs = [tuple(np.where(np.isin(year, common), side, np.nan) for side in pair) for pair in pairs]
            if common:
                print(f"{name:26} {score(data, pairs, flood, common[0])}")
        if code in USED[:2]:
            at = data["at"].to_list().index(datetime(2023, 9, 4))
            for name, pairs in models.items():
                parts = []
                for start, h in ((4, 12), (6, 12), (8, 12), (8, 6), (10, 6), (12, 6)):
                    low, high = (pairs[HOURS.index(h)][side][at + start] / 100 for side in (0, 1))
                    parts.append(f"{start}>{start + h}h {low:.1f} to {high:.1f} ({level[at + start + h] / 100:.1f})")
                print(f"{name:26} 04/09", " | ".join(parts))


if __name__ == "__main__":
    main()
