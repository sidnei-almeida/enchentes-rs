"""Air over and around the basins, hour by hour: heat, moisture, pressure and wind, from the ERA5 reanalysis.

Used to test whether the air says anything about the rain of the next hours that the forecast does not.
Writes data/air.parquet. Run: python -m pipeline.air
"""
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import polars as pl

# North of the basins, where the wet air comes from; the basins; and the south and west, where the fronts come from.
PLACES = {"north": (-27.5, -53.0), "antas": (-28.8, -51.2), "valley": (-29.4, -52.0), "south": (-31.0, -53.5), "west": (-29.7, -56.0)}
FIELDS = ("temperature_2m", "dew_point_2m", "pressure_msl", "wind_speed_100m", "wind_direction_100m", "cloud_cover",
          "total_column_integrated_water_vapour", "soil_moisture_0_to_7cm", "soil_moisture_28_to_100cm")


def one(place: str) -> pl.DataFrame:
    lat, lon = PLACES[place]
    url = (f"https://archive-api.open-meteo.com/v1/archive?latitude={lat}&longitude={lon}&start_date=2018-01-01&end_date=2026-12-20"
           f"&hourly={','.join(FIELDS)}&timezone=America/Sao_Paulo&models=era5")
    for wait in (5, 20, 60):
        try:
            with urllib.request.urlopen(url, timeout=100) as reply:
                hourly = json.load(reply)["hourly"]
            break
        except OSError as error:
            print(place, error, flush=True)
            time.sleep(wait)
    return pl.DataFrame({"at": hourly["time"]}).select(
        pl.lit(place).alias("place"), pl.col("at").str.to_datetime("%Y-%m-%dT%H:%M"), *[pl.Series(f, hourly[f], dtype=pl.Float64) for f in FIELDS])


def main() -> None:
    with ThreadPoolExecutor(2) as pool:
        frame = pl.concat(pool.map(one, PLACES))
    frame.write_parquet("data/air.parquet")
    print(frame.height, "rows;", frame.group_by("place").agg(pl.col(FIELDS).is_not_null().mean().round(2)))


if __name__ == "__main__":
    main()
