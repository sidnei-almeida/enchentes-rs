"""Rain that the Japanese weather model had really forecast one day before, since 2018.

The archive in data/ecmwf.parquet joins the first hours of every run, so a test that looks a day ahead in it hears
runs that did not exist yet. The other models keep their real runs only since February 2024 (data/issued-rain.parquet).
On the same days this one was as good as the European and better than the American.
Writes data/older-jma.parquet (lat, lon, at in local time, mm).
"""
import json
import time
import urllib.error
import urllib.request

import polars as pl

from pipeline.forecast_rain import POINTS

SOURCE = "https://previous-runs-api.open-meteo.com/v1/forecast?hourly=precipitation_previous_day1&models=jma_seamless&timezone=America/Sao_Paulo"


def ask(url: str) -> list[dict]:
    for _ in range(6):
        try:
            with urllib.request.urlopen(url, timeout=100) as reply:
                return json.load(reply)
        except urllib.error.HTTPError as error:
            if error.code != 429:
                raise
            time.sleep(61)  # the free service counts by the minute
        except OSError:  # the connection dropped
            time.sleep(5)
    raise RuntimeError(f"no answer: {url}")


def main() -> None:
    frames = []
    for year in range(2018, 2027):
        for some in (POINTS[:10], POINTS[10:]):
            place = f"&latitude={','.join(str(a) for a, _ in some)}&longitude={','.join(str(b) for _, b in some)}"
            answers = ask(f"{SOURCE}{place}&start_date={year}-01-01&end_date={'2026-12-24' if year == 2026 else f'{year}-12-31'}")
            for (lat, lon), answer in zip(some, answers, strict=True):
                hourly = answer["hourly"]
                frames.append(pl.DataFrame({"at": hourly["time"], "mm": pl.Series(hourly["precipitation_previous_day1"], dtype=pl.Float64)}).select(
                    pl.lit(lat).alias("lat"), pl.lit(lon).alias("lon"), pl.col("at").str.to_datetime("%Y-%m-%dT%H:%M"), "mm"))
    frame = pl.concat(frames).drop_nulls("mm")
    frame.write_parquet("data/older-jma.parquet")
    print(frame.height, "rows since", frame["at"].min())


if __name__ == "__main__":
    main()
