"""Rain forecast by ECMWF over the Guaíba basin, hour by hour since 2018.

The archive joins the first hours of each run, so it knows a little more than a forecast
made twelve hours before. research.rain_forecast has the real one-day-ahead runs, since 2024.
Writes data/ecmwf.parquet (lat, lon, at in local time, mm).
"""
import json
import time
import urllib.error
import urllib.request

import polars as pl

POINTS = [(-28.6, -50.1), (-28.6, -50.6), (-28.9, -50.4), (-28.5, -51.2), (-28.9, -51.0), (-28.4, -51.8), (-28.8, -51.7),
          (-28.6, -52.3), (-29.0, -52.2), (-29.3, -51.9), (-29.2, -50.7), (-29.4, -51.2), (-29.6, -50.6), (-29.3, -52.7),
          (-28.7, -53.0), (-29.2, -53.3), (-29.7, -53.0), (-30.0, -52.2), (-29.9, -53.8), (-30.5, -52.3)]
SOURCE = "https://historical-forecast-api.open-meteo.com/v1/forecast"


def main() -> None:
    frames = []
    for year in range(2018, 2027):
        first, last = f"{year}-01-01", "2026-12-25" if year == 2026 else f"{year}-12-31"
        for start in range(0, len(POINTS), 10):
            part = POINTS[start:start + 10]
            url = (f"{SOURCE}?hourly=precipitation&models=ecmwf_ifs&timezone=GMT&start_date={first}&end_date={last}"
                   f"&latitude={','.join(str(a) for a, _ in part)}&longitude={','.join(str(b) for _, b in part)}")
            for _ in range(8):
                try:
                    with urllib.request.urlopen(url, timeout=100) as reply:
                        answers = json.load(reply)
                    break
                except urllib.error.HTTPError as error:
                    if error.code != 429:
                        raise
                    time.sleep(61)  # the free service counts calls by the minute
            for (lat, lon), answer in zip(part, answers, strict=True):
                hourly = answer["hourly"]
                frames.append(pl.DataFrame({"at": hourly["time"], "mm": hourly["precipitation"]}, schema_overrides={"mm": pl.Float32})
                              .with_columns(pl.col("at").str.to_datetime("%Y-%m-%dT%H:%M").dt.offset_by("-3h"), lat=pl.lit(lat), lon=pl.lit(lon)))
            print(year, start, flush=True)
            pl.concat(frames).write_parquet("data/ecmwf.parquet")


if __name__ == "__main__":
    main()
