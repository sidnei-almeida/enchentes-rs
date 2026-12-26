"""One table for the neural networks: every river gauge of the Guaíba basin on the same scale.

Each river is measured against its own size (its median and the level passed 1% of the time),
so that a flood in one valley teaches the others. Writes data/network.npz.
"""
from itertools import pairwise
from pathlib import Path

import numpy as np
import polars as pl

from pipeline.basins import BANDS, drainage, weights
from pipeline.basins import build as satellite
from pipeline.gauge_rain import build
from research.trial import TOWNS

RAIN, SATELLITE = Path("data/network-rain.parquet"), Path("data/network-satellite.parquet")


def grade(level: np.ndarray, truth: np.ndarray, storm: np.ndarray, known: np.ndarray) -> tuple[dict, np.ndarray, np.ndarray]:
    """What is wrong with a gauge (cm, mm an hour over its basin), and its level without the hours of a stuck sensor.

    Three questions: does its zero stay in place, is the sensor alive, does the river answer to the rain.
    """
    level, truth, count = level.copy(), truth.copy(), len(truth)
    total, told = (np.concatenate([[0], np.cumsum(np.nan_to_num(x))]) for x in (storm, known))
    seen = np.flatnonzero(np.isfinite(truth))
    first, then = seen[:-1], seen[1:]
    moves = []
    for i in np.flatnonzero(np.abs(truth[then] - truth[first]) > 80):
        a, b = first[i], then[i]
        before, after = truth[max(0, a - 24):a + 1], truth[b:b + 24]
        calm = np.nanstd(before) < 15 and np.nanstd(after) < 15 and total[b] - total[max(0, a - 48)] < 10
        if calm and b - a < 720 and abs(np.nanmedian(after) - np.nanmedian(before)) > 80:
            moves.append(abs(truth[b] - truth[a]))
    stuck = 0
    edges = np.concatenate([[0], np.flatnonzero(np.diff(truth[seen]) != 0) + 1, [len(seen)]])
    for a, b in pairwise(edges):
        hours = seen[a:b]
        if len(hours) >= 48 and total[hours[-1]] - total[hours[0]] > 30:
            stuck += len(hours)
            truth[hours] = np.nan
            # At the time it can only be known after two days without moving and with rain on the ground.
            sure = (np.arange(len(hours)) >= 48) & (told[hours + 1] - told[hours[0]] > 30)
            level[hours[sure]] = np.nan
    day = np.full(count, np.nan)
    day[24:] = truth[24:] - truth[:-24]
    wet = np.concatenate([np.zeros(24), total[24:count] - total[:count - 24]])
    answer = 0.0
    for lag in (0, 6, 12, 18, 24, 36):
        late = np.concatenate([np.zeros(lag), wet[:count - lag]])
        use = np.isfinite(day) & (late > 5)
        if use.sum() > 500:
            answer = max(answer, np.corrcoef(np.sqrt(late[use]), np.clip(day[use], *np.quantile(day[use], [0.005, 0.995])))[0, 1])
    return {"moves": len(moves), "largest": int(max(moves, default=0)), "stuck": stuck / max(len(seen), 1), "answer": round(float(answer), 2)}, level, truth


def main(only: list[str] | None = None) -> None:
    """All rivers that pass, or the ones given, to build the same table as of another day."""
    hourly = pl.scan_parquet("data/hourly.parquet").filter(pl.col("at") >= pl.datetime(2018, 6, 1))
    summary = hourly.filter(pl.col("truth").is_not_null()).group_by("code").agg(
        pl.len(), middle=pl.col("truth").median(), high=pl.col("truth").quantile(0.99)).collect()
    stations = pl.read_parquet("data/stations.parquet").unique("code").join(summary, on="code")
    if only:
        stations = stations.filter(pl.col("code").is_in(only)).sort("code")
    else:
        # Levels behind a dam follow its gates, not the rain.
        stations = stations.filter(pl.col("code").str.slice(0, 2).is_in(["86", "87"]), pl.col("len") > 17000, pl.col("high") - pl.col("middle") > 60,
                                   ~pl.col("code").str.starts_with("874500"),  # the lake at Porto Alegre obeys the wind and the lagoon
                                   ~pl.col("name").str.contains("BARRAMENTO") | pl.col("code").is_in(list(TOWNS))).sort("code")
    points = {c: (x, y) for c, x, y in stations.select("code", "lon", "lat").iter_rows()}
    _, home, above = drainage(points)
    codes = [c for c in stations["code"] if c in home]
    build({c: points[c] for c in codes}, RAIN)
    satellite({c: points[c] for c in codes}, SATELLITE)
    hours = pl.datetime_range(pl.datetime(2018, 6, 1), pl.datetime(2026, 12, 25), "1h", eager=True)
    grid = pl.DataFrame({"at": hours})
    level, truth = (np.full((len(hours), len(codes)), np.nan, np.float32) for _ in range(2))
    rain = np.full((len(hours), len(codes), len(BANDS)), np.nan, np.float32)
    levels = hourly.filter(pl.col("code").is_in(codes)).collect()
    wet = pl.read_parquet(RAIN)
    size, middle, grades = [], [], []
    share = weights(*(np.load("data/satellite/2023-09.npz")[k] for k in ("lat", "lon")), {c: points[c] for c in codes})
    lat, lon = (np.load("data/satellite/2023-09.npz")[k] for k in ("lat", "lon"))
    cell = 123.6 * np.cos(np.radians(lat))  # km2 of each cell of 0.1 degree
    area = np.array([[share[c][b] @ cell for b in BANDS] for c in codes], np.float32)
    official = dict(pl.read_parquet("data/areas.parquet").iter_rows())
    above_all = pl.read_parquet(SATELLITE)
    for i, code in enumerate(codes):
        row = stations.row(by_predicate=pl.col("code") == code, named=True)
        middle.append(row["middle"])
        size.append(row["high"] - row["middle"])
        part = grid.join(levels.filter(code=code).unique("at"), on="at", how="left").sort("at")
        rain[:, i] = grid.join(wet.filter(code=code).unique("at"), on="at", how="left").sort("at").select(list(BANDS)).to_numpy()

        seen = grid.join(above_all.filter(code=code).unique("at"), on="at", how="left").sort("at").select(list(BANDS)).to_numpy()
        storm, known = (np.nan_to_num(x) @ area[i] / area[i].sum() for x in (seen, rain[:, i]))
        found, now, real = grade(part["level"].forward_fill(2).to_numpy().astype(float), part["truth"].to_numpy().astype(float), storm, known)
        level[:, i], truth[:, i] = (now - middle[-1]) / size[-1], (real - middle[-1]) / size[-1]
        ratio = area[i].sum() / official[code] if code in official else 1.0
        fine = found["moves"] <= 2 and found["largest"] <= 200 and found["stuck"] <= 0.02 and found["answer"] >= 0.5 and 0.67 < ratio < 1.5
        grades.append({"code": code, "name": row["name"], **found, "area": round(float(ratio), 2), "fine": fine})
    table = pl.DataFrame(grades)
    if only:
        table = table.with_columns(fine=pl.lit(True))
    else:
        table.write_csv("data/rivers.csv")
    if missing := [c for c in TOWNS if not only and not table.filter(code=c)["fine"].all()]:
        raise SystemExit(f"a town did not pass: {missing}")
    # Only rivers that pass teach the others.
    keep = np.flatnonzero(table["fine"].to_numpy())
    codes, area, level, truth, rain = [codes[i] for i in keep], area[keep], level[:, keep], truth[:, keep], rain[:, keep]
    size, middle = [size[i] for i in keep], [middle[i] for i in keep]
    print(f"{len(keep)} of {len(grades)} rivers pass")

    # Forecast rain over each basin, from the nearest points of the forecast grid.
    ahead = pl.read_parquet("data/ecmwf.parquet")
    places = ahead.select("lat", "lon").unique(maintain_order=True)
    table = np.column_stack([grid.join(ahead.filter(lat=a, lon=b).unique("at"), on="at", how="left").sort("at")["mm"].to_numpy() for a, b in places.iter_rows()])
    # What had really been forecast the day before takes the place of the archive since it exists.
    issued = pl.read_parquet("data/issued-rain.parquet").with_columns(mm=pl.coalesce("ecmwf_ifs025", "gfs_seamless", "icon_seamless"))
    real = np.column_stack([grid.join(issued.filter(lat=a, lon=b).unique("at"), on="at", how="left").sort("at")["mm"].to_numpy() for a, b in places.iter_rows()])
    table = np.nan_to_num(np.where(np.isnan(real), table, real))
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
