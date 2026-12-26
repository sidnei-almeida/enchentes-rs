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
WEEKS = 24 * 21
LATE = 5


def build(points: dict[str, tuple[float, float]], out: Path) -> None:
    """Rain of each band of each point, from the gauges that can be trusted at each hour."""
    files = sorted(Path("data/satellite").glob("????-??.npz"))
    months = [np.load(f) for f in files]
    lat, lon = months[0]["lat"], months[0]["lon"]
    share = weights(lat, lon, points)
    needed = np.flatnonzero(sum(w for bands in share.values() for w in bands.values()) > 0)
    stations = pl.read_parquet("data/stations.parquet").select("code", "lat", "lon").unique("code")
    hourly = pl.scan_parquet("data/hourly.parquet").select("code", "at", "rain").drop_nulls().collect()
    stations = stations.filter(pl.col("code").is_in(hourly["code"].unique().to_list())).sort("code")
    x, y = stations["lon"].to_numpy(), stations["lat"].to_numpy()
    away = np.hypot((lon[needed, None] - x) * 97, (lat[needed, None] - y) * 111)
    near = away.min(0) < REACH
    stations, away = stations.filter(near), away[:, near]
    x, y = x[near], y[near]
    pull = np.where(away < REACH, 1 / (away**2 + 25), 0)
    pull /= np.maximum(pull.sum(1, keepdims=True), 1e-12)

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

    rows = []
    for code, bands in share.items():
        columns = {}
        for name in BANDS:
            pulls = bands[name][needed] @ pull
            have = known @ pulls
            enough = have > 0.25 * max(pulls.sum(), 1e-9)
            columns[name] = np.where(enough, np.nan_to_num(rain) @ pulls / np.maximum(have, 1e-9), np.nan)
        whole = sum(bands.values())[needed] @ pull
        rows.append(pl.DataFrame({"code": [code] * len(hours), "at": hours, **columns, "gauges": (known & (whole > 0)).sum(1)}))
    pl.concat(rows).fill_nan(None).write_parquet(out)


def main() -> None:
    build(POINTS, OUT)


if __name__ == "__main__":
    main()
