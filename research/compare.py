"""Every model in the same exam: floods caught, hours of warning, false alarms and September 2023.

Reads what research.hybrid and research/network.py left in data/. Run: python -m research.compare
"""
from datetime import datetime
from pathlib import Path

import numpy as np
import polars as pl

from pipeline.towns import LEVELS
from research.trial import HOURS, YEARS, score

USED = ("86510000", "86720000", "86879300", "87170000", "87270000")
KINDS = ("lstm", "transformer", "lstm-physical", "lstm-steep", "lstm-physical-steep", "best1", "best2")


def network(kind: str, mode: str, code: str, year: np.ndarray, end: str = "") -> list[tuple[np.ndarray, np.ndarray]] | None:
    """The forecasts of a network in the shape the score expects, or nothing if it was not trained."""
    path = Path(f"data/net-{kind}.npz")
    if not path.exists():
        return None
    out = np.full((len(year), 2, 2), np.nan)
    with np.load(path) as saved:
        for test_year in YEARS:
            if f"{mode}|{test_year}|{code}{end}" in saved:
                out[year == test_year] = saved[f"{mode}|{test_year}|{code}{end}"]
    return [(out[:, h, 0], np.maximum(out[:, h, 0], out[:, h, 1])) for h in range(2)]


def mean(*models: list[tuple[np.ndarray, np.ndarray]]) -> list[tuple[np.ndarray, np.ndarray]]:
    return [tuple(np.mean([m[h][side] for m in models], 0) for side in (0, 1)) for h in range(2)]


def main() -> None:
    with np.load("data/network.npz") as d:
        codes, hours = [str(c) for c in d["codes"]], d["at"].astype("datetime64[us]")
        levels = d["truth"] * d["size"] + d["middle"]
    names = dict(pl.read_parquet("data/stations.parquet").select("code", "name").iter_rows())
    for code in [*USED, *[c for c in LEVELS if c not in USED and c in codes]]:
        data = pl.DataFrame({"at": hours, "truth": levels[:, codes.index(code)].astype(float)}).with_columns(pl.col("truth").fill_nan(None))
        year, flood = data["at"].dt.year().to_numpy(), LEVELS[code][2]
        level = data["truth"].to_numpy().astype(float)
        at = data["at"].to_list().index(datetime(2023, 9, 4))
        for mode, short in (("past", "past"), ("other", "other")):
            models = {}
            path = Path(f"data/hybrid-{code}-{short}.npz")
            if path.exists():
                with np.load(path) as saved:
                    for name in ("+ physical", "+ forecast", "+ specialist"):
                        models[name] = [tuple(saved[f"{name}|{h}"]) for h in HOURS]
            for kind in KINDS:
                if (found := network(kind, mode, code, year)) is not None:
                    models[kind] = found
                if np.isfinite((found or [(np.array([np.nan]),)])[0][0]).any() and ("-" in kind):
                    models[f"{kind} tuned"] = network(kind, mode, code, year, "|tuned")
            for name in ("lstm", "lstm-physical", "lstm-physical-steep", "lstm-physical-steep tuned"):
                if name in models and "+ forecast" in models:
                    models[f"forecast + {name}"] = mean(models["+ forecast"], models[name])
            print(f"== {names[code]}{'' if code in USED else ' (never looked at)'}, learning from {mode}")
            for name, pairs in models.items():
                if not np.isfinite(pairs[0][0]).any():
                    continue
                if mode == "past":
                    print(f"{name:30} {score(data, pairs, flood, YEARS[0])}")
                if code in USED[:2]:
                    told = []
                    for start, h in ((4, 12), (6, 12), (8, 12), (8, 6), (10, 6), (12, 6)):
                        middle, high = (pairs[HOURS.index(h)][side][at + start] / 100 for side in (0, 1))
                        told.append(f"{start}>{start + h}h {middle:.1f} to {high:.1f} ({level[at + start + h] / 100:.1f})")
                    print(f"{name:30}  04/09", " | ".join(told))


if __name__ == "__main__":
    main()
