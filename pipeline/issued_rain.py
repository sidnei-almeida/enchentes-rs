"""Rain that ECMWF, GFS and ICON had really forecast one day before, on the same points as the archive.

The archive in data/ecmwf.parquet joins the first hours of every run, so it knows more than anyone
knew at the time. These runs exist since February 2024. Writes data/issued-rain.parquet.
"""
import json
import time
import urllib.request

import polars as pl

from pipeline.forecast_rain import POINTS

MODELS = ("ecmwf_ifs025", "gfs_seamless", "icon_seamless")
PERIODS = (("2024-02-01", "2024-12-31"), ("2025-01-01", "2025-12-31"), ("2026-01-01", "2026-12-25"))


def main() -> None:
    frames = []
    for some in (POINTS[:10], POINTS[10:]):
        for first, last in PERIODS:
            url = ("https://previous-runs-api.open-meteo.com/v1/forecast?hourly=precipitation_previous_day1"
                   f"&latitude={','.join(str(a) for a, _ in some)}&longitude={','.join(str(b) for _, b in some)}"
                   f"&start_date={first}&end_date={last}&timezone=America/Sao_Paulo&models={','.join(MODELS)}")
            with urllib.request.urlopen(url, timeout=100) as reply:
                answers = json.load(reply)
            for (lat, lon), answer in zip(some, answers, strict=True):
                hourly = answer["hourly"]
                frames.append(pl.DataFrame({"at": hourly["time"]}).select(
                    pl.lit(lat).alias("lat"), pl.lit(lon).alias("lon"), pl.col("at").str.to_datetime("%Y-%m-%dT%H:%M"),
                    *[pl.Series(m, hourly[f"precipitation_previous_day1_{m}"], dtype=pl.Float64) for m in MODELS]))
            time.sleep(20)  # the free service counts by the minute
    frame = pl.concat(frames)
    frame.write_parquet("data/issued-rain.parquet")
    print(frame.height, "rows, missing:", dict(zip(MODELS, frame.select(pl.col(MODELS).null_count()).row(0), strict=True)))


if __name__ == "__main__":
    main()
