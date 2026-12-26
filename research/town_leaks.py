"""The leak test of research/leaks.py for the towns' own model: trees, dams and the physical model.

Builds what the towns read again in a folder made by research.as_of, where nothing after T exists,
and compares the last week before T. The control moves the river reading three hours ahead and must fail.
Run: python -m research.town_leaks <repo> <folder of as_of> 2023-09-04T08
"""
import os
import sys
from pathlib import Path

import numpy as np
import polars as pl

repo, world, T = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), np.datetime64(sys.argv[3], "h")


def inputs(place: Path, code: str, year: int) -> tuple[np.ndarray, list[str]]:
    from research.hybrid import Town

    os.chdir(place)
    town = Town(code)
    told = [town.physical("past", year, h, forecast) for h in (6, 12) for forecast in (False, True)]
    x = np.column_stack([town.x, *told, town.coming, town.shared, town.wet])
    k = int(np.flatnonzero(town.data["at"].to_numpy().astype("datetime64[h]") == T)[0])
    names = town.columns + [f"physical {i}" for i in range(20)] + ["coming 6", "coming 12", "coming 24"]
    return x[k - 167:k + 1], names + [f"shared {i}" for i in range(x.shape[1] - len(names))]


def main() -> None:
    from pipeline import basins, gauge_rain
    from research import physical

    t, year = pl.lit(T.astype("datetime64[us]").item()), int(str(T)[:4])
    os.chdir(world)
    # The operator of the dams publishes two hours late, and the rain forecast is the one of the day before.
    pl.read_parquet(repo / "data/dams.parquet").filter(pl.col("at") <= t - pl.duration(hours=2)).write_parquet("data/dams.parquet")
    pl.read_parquet(repo / "data/rain-forecast.parquet").filter(pl.col("at") <= t + pl.duration(hours=24)).write_parquet("data/rain-forecast.parquet")
    Path("data/oni.txt").write_text((repo / "data/oni.txt").read_text())
    basins.main()
    gauge_rain.main()
    for code in physical.TOWNS:
        kept = Path(f"data/physical-{code}.npz")
        with np.load(repo / kept) as saved:  # the fit saw only the years before, so it is the same in both
            np.savez(kept, **{k: saved[k] for k in saved if k in (f"past|{year}|p", f"past|{year}|line")})
        _, said = physical.one((code, "past", year))
        np.savez(kept, **{f"past|{year}|{k}": v for k, v in said.items()})
        (a, names), (b, _) = inputs(repo, code, year), inputs(world, code, year)
        os.chdir(world)
        gap = np.where(np.isnan(a) & np.isnan(b), 0, np.abs(a - b) / (np.nanstd(a, 0) + 1e-9))
        gap = np.where(np.isnan(a) != np.isnan(b), 9, gap)
        bad = {names[j]: (round(float(gap[:, j].max()), 3), int(np.flatnonzero(gap[:, j] > 1e-3)[0]) - 167) for j in np.flatnonzero(gap.max(0) > 1e-3)}
        control = np.nanmax(np.abs(a[3:, 0] - a[:-3, 0]))
        print(f"{T} {physical.TOWNS[code][0]}: {a.shape[1]} inputs, {len(bad)} different {bad if bad else ''}, control {control:.0f} cm", flush=True)


if __name__ == "__main__":
    main()
