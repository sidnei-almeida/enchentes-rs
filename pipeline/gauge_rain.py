"""Rain over the land above each town from every rain gauge that is reporting, hour by hour.

Unlike the satellite it is known at once. Each cell of the basin takes the gauges around it,
and a gauge that disagrees too much with the satellite over the last weeks is left out.
Writes data/gauge-rain.parquet (code, at, one column per band in mm, gauges in use).
"""
from pathlib import Path

import numpy as np
import polars as pl

from pipeline.basins import BANDS, MISSING, POINTS, weights

OUT = Path("data/gauge-rain.parquet")
REACH = 60  # km
CLOSE = 40  # km to the gauge that a cell needs when it has a single one
WEEKS = 24 * 21
LATE = 5
# In some year the rain of these gauges matches the satellite only two hours or more away: their clock is wrong.
WRONG_CLOCK = ["70120000", "70719960", "70842000", "70844200", "72080000", "73528000", "74120700", "75050000", "75342000",
               "85350000", "85365500", "85500010", "85900000", "86504400", "87242000", "87795000"]


def build(points: dict[str, tuple[float, float]], out: Path) -> None:
    """Rain of each band of each point, from the gauges that can be trusted at each hour."""
    files = sorted(Path("data/satellite").glob("????-??.npz"))
    months = [np.load(f) for f in files]
    lat, lon = months[0]["lat"], months[0]["lon"]
    share = weights(lat, lon, points)
    needed = np.flatnonzero(sum(w for bands in share.values() for w in bands.values()) > 0)
    stations = pl.read_parquet("data/stations.parquet").select("code", "lat", "lon").unique("code")
    hourly = pl.scan_parquet("data/hourly.parquet").select("code", "at", "rain").drop_nulls().collect()
    stations = stations.filter(pl.col("code").is_in(hourly["code"].unique().to_list()), ~pl.col("code").is_in(WRONG_CLOCK)).sort("code")
    x, y = stations["lon"].to_numpy(), stations["lat"].to_numpy()
    away = np.hypot((lon[needed, None] - x) * 97, (lat[needed, None] - y) * 111)
    near = away.min(0) < REACH
    stations, away = stations.filter(near), away[:, near]
    x, y = x[near], y[near]
    pull = np.where(away < REACH, 1 / (away**2 + 25), 0)

    first, last = hourly["at"].min(), hourly["at"].max()
    hours = pl.datetime_range(first, last, "1h", eager=True).alias("at")
    wide = pl.DataFrame({"at": hours})
    rain = np.full((len(hours), len(stations)), np.nan, np.float32)
    for i, code in enumerate(stations["code"]):
        part = hourly.filter(code=code).unique("at")
        rain[:, i] = wide.join(part.select("at", "rain"), on="at", how="left").sort("at")["rain"].to_numpy()
    rain[(rain < 0) | (rain > 120)] = np.nan

    # What the satellite saw over each gauge, to find the ones that are blocked or broken.
    cell = np.hypot((lon[:, None] - x) * 97, (lat[:, None] - y) * 111).argmin(0)
    seen = np.full_like(rain, np.nan)
    start = np.datetime64(first, "h")
    for month in months:
        at = (month["hours"] - np.timedelta64(3, "h") - start).astype(int)
        inside = (at >= 0) & (at < len(rain))
        values = month["rain"][:, cell].astype(np.float32)
        values[values == MISSING] = np.nan
        seen[at[inside]] = values[inside] / 10
    both = ~np.isnan(rain) & ~np.isnan(seen)

    def lately(values: np.ndarray) -> np.ndarray:
        total = np.cumsum(np.where(both, values, 0), 0, dtype=np.float64)
        total[WEEKS:] -= total[:-WEEKS].copy()
        return np.vstack([np.zeros((LATE + 24, values.shape[1])), total[: -(LATE + 24)]])

    mine, theirs = lately(rain), lately(seen)
    bad = (theirs > 30) & ((mine < 0.35 * theirs) | (mine > 2.8 * theirs))
    rain[bad] = np.nan
    known = ~np.isnan(rain)
    print(f"{len(stations)} gauges, {np.median(known.sum(1)):.0f} reporting in a usual hour, {bad.mean():.1%} of the hours left out as broken")

    # Each cell takes the gauges alive at that hour, and no gauge that was installed later weighs in.
    columns = np.column_stack([w[needed] for bands in share.values() for w in bands.values()]).astype(np.float32)
    mean = np.full((len(hours), columns.shape[1]), np.nan, np.float32)
    pull = pull.T.astype(np.float32)
    for a in range(0, len(hours), 4000):
        alive = known[a:a + 4000].astype(np.float32)
        weight = alive @ pull
        near = weight > 1 / (CLOSE**2 + 25)
        cells = np.where(near, (np.nan_to_num(rain[a:a + 4000]) @ pull) / np.maximum(weight, 1e-9), 0)
        have = near.astype(np.float32) @ columns
        mean[a:a + 4000] = np.where(have > 0.5 * columns.sum(0) + 1e-6, cells @ columns / np.maximum(have, 1e-9), np.nan)
    rows = []
    for i, (code, bands) in enumerate(share.items()):
        around = ((away < REACH) & (sum(bands.values())[needed] > 0)[:, None]).any(0)
        rows.append(pl.DataFrame({"code": [code] * len(hours), "at": hours, **{n: mean[:, i * len(BANDS) + j].astype(float) for j, n in enumerate(BANDS)},
                                  "gauges": known[:, around].sum(1)}))
    pl.concat(rows).fill_nan(None).write_parquet(out)


def main() -> None:
    build(POINTS, OUT)


if __name__ == "__main__":
    main()
