"""Saves the rain that three weather models had forecast one day before, since 2024."""
import json
import urllib.request
from pathlib import Path

import polars as pl

POINTS = {"taquari": [(-28.8, -50.6), (-28.9, -51.2), (-28.7, -51.8), (-29.0, -51.6), (-28.9, -52.1)],
          "cai": [(-29.3, -50.7), (-29.3, -51.0), (-29.4, -51.3)]}
MODELS = ["ecmwf_ifs025", "gfs_seamless", "icon_seamless"]


def main() -> None:
    frames = []
    for valley, points in POINTS.items():
        for year in (2024, 2025, 2026):
            url = ("https://previous-runs-api.open-meteo.com/v1/forecast?hourly=precipitation_previous_day1"
                   f"&latitude={','.join(str(lat) for lat, _ in points)}&longitude={','.join(str(lon) for _, lon in points)}"
                   f"&start_date={year}-02-01&end_date={year}-12-{25 if year == 2026 else 31}"
                   f"&timezone=America/Sao_Paulo&models={','.join(MODELS)}")
            with urllib.request.urlopen(url, timeout=100) as reply:
                answers = json.load(reply)
            for answer in answers:
                hourly = answer["hourly"]
                frames.append(pl.DataFrame({"at": hourly["time"]}).with_columns(
                    pl.lit(valley).alias("valley"), pl.col("at").str.to_datetime("%Y-%m-%dT%H:%M"),
                    *[pl.Series(m, hourly[f"precipitation_previous_day1_{m}"], dtype=pl.Float64) for m in MODELS]))
    frame = pl.concat(frames).group_by("valley", "at").agg(pl.col(MODELS).mean()).sort("valley", "at")
    frame.write_parquet(Path("data/rain-forecast.parquet"))
    print(frame.height, frame.null_count().rows())


if __name__ == "__main__":
    main()
