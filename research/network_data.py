"""One table for the neural networks: every river gauge of the Guaíba basin on the same scale.

Each river is measured against its own size (its median and the level passed 1% of the time),
so that a flood in one valley teaches the others. Writes data/network.npz.
"""
from pathlib import Path

import numpy as np
import polars as pl

from pipeline.basins import BANDS, drainage, weights
from pipeline.gauge_rain import build
from research.trial import TOWNS

RAIN = Path("data/network-rain.parquet")


def main() -> None:
    hourly = pl.scan_parquet("data/hourly.parquet").filter(pl.col("at") >= pl.datetime(2018, 6, 1))
    summary = hourly.filter(pl.col("truth").is_not_null()).group_by("code").agg(
        pl.len(), middle=pl.col("truth").median(), high=pl.col("truth").quantile(0.99)).collect()
    stations = pl.read_parquet("data/stations.parquet").unique("code").join(summary, on="code")
    # Levels behind a dam follow its gates, not the rain.
    stations = stations.filter(pl.col("code").str.slice(0, 2).is_in(["86", "87"]), pl.col("len") > 17000, pl.col("high") - pl.col("middle") > 60,
                               ~pl.col("name").str.contains("BARRAMENTO") | pl.col("code").is_in(list(TOWNS))).sort("code")
    points = {c: (x, y) for c, x, y in stations.select("code", "lon", "lat").iter_rows()}
    _, home, above = drainage(points)
    codes = [c for c in stations["code"] if c in home]
    build({c: points[c] for c in codes}, RAIN)
    hours = pl.datetime_range(pl.datetime(2018, 6, 1), pl.datetime(2026, 12, 25), "1h", eager=True)
    grid = pl.DataFrame({"at": hours})
    level, truth = (np.full((len(hours), len(codes)), np.nan, np.float32) for _ in range(2))
    rain = np.full((len(hours), len(codes), len(BANDS)), np.nan, np.float32)
    levels = hourly.filter(pl.col("code").is_in(codes)).collect()
    wet = pl.read_parquet(RAIN)
    size, middle = [], []
    for i, code in enumerate(codes):
        row = stations.row(by_predicate=pl.col("code") == code, named=True)
        middle.append(row["middle"])
        size.append(row["high"] - row["middle"])
        part = grid.join(levels.filter(code=code).unique("at"), on="at", how="left").sort("at")
        level[:, i] = (part["level"].forward_fill(2).to_numpy() - middle[-1]) / size[-1]
        truth[:, i] = (part["truth"].to_numpy() - middle[-1]) / size[-1]
        rain[:, i] = grid.join(wet.filter(code=code).unique("at"), on="at", how="left").sort("at").select(list(BANDS)).to_numpy()

    share = weights(*(np.load("data/satellite/2023-09.npz")[k] for k in ("lat", "lon")), {c: points[c] for c in codes})
    lat, lon = (np.load("data/satellite/2023-09.npz")[k] for k in ("lat", "lon"))
    area = np.array([[share[c][b].sum() for b in BANDS] for c in codes], np.float32) * 121
    # Forecast rain over each basin, from the nearest points of the forecast grid.
    ahead = pl.read_parquet("data/ecmwf.parquet")
    places = ahead.select("lat", "lon").unique(maintain_order=True)
    table = np.column_stack([grid.join(ahead.filter(lat=a, lon=b).unique("at"), on="at", how="left").sort("at")["mm"].to_numpy() for a, b in places.iter_rows()])
    table = np.nan_to_num(table)
    away = np.hypot((lon[:, None] - places["lon"].to_numpy()) * 97, (lat[:, None] - places["lat"].to_numpy()) * 111)
    pull = 1 / (away**2 + 100)
    pull = np.where(away <= np.sort(away, 1)[:, 2:3], pull, 0)
    pull /= pull.sum(1, keepdims=True)
    whole = np.stack([sum(share[c].values()) for c in codes])
    coming = (table @ (whole @ pull).T / whole.sum(1)).astype(np.float32)

    # The three gauges upstream that carry most water, or the ones chosen by hand for the towns.
    up = np.full((len(codes), 3), -1)
    for i, code in enumerate(codes):
        chosen = [c for c in TOWNS[code][1] if c in codes][-3:] if code in TOWNS else [
            c for c in sorted(codes, key=lambda c: -len(above[c])) if c != code and home[c] in above[code] and home[c] != home[code]][:3]
        up[i, :len(chosen)] = [codes.index(c) for c in chosen]
    np.savez(Path("data/network.npz"), at=hours.to_numpy().astype("datetime64[h]"), codes=np.array(codes), level=level, truth=truth, rain=rain,
             coming=coming, area=area, up=up, size=np.array(size, np.float32), middle=np.array(middle, np.float32))
    print(len(codes), "gauges;", (up >= 0).any(1).sum(), "with a gauge upstream;", f"{np.isfinite(truth).mean():.0%} of the hours with level;",
          f"{np.isfinite(rain[:, :, 0]).mean():.0%} with rain nearby")


if __name__ == "__main__":
    main()
