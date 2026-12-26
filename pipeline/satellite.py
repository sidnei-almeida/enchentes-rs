"""Hourly rain over Rio Grande do Sul from MERGE (INPE), satellite corrected by gauges.

One file per month in data/satellite: hours by cells of 0.1 degree, in tenths of a millimetre.
MERGE is published about four and a half hours late, which a forecast has to respect.
"""
import http.client
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import eccodes
import numpy as np

HOST = "ftp.cptec.inpe.br"
SOURCE = "/modelos/tempo/MERGE/GPM/HOURLY/{0:%Y/%m/%d}/MERGE_CPTEC_{0:%Y%m%d%H}.grib2"
FOLDER = Path("data/satellite")
SOUTH, NORTH, WEST, EAST = -34.0, -27.0, -58.0, -49.0
FIRST = (2018, 6)
MISSING = 65535
HIGHEST = 200  # mm in an hour; the files have 500 and more where something went wrong


def read(message: bytes) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """Rain (mm) of the cells of the state, with their latitudes and longitudes."""
    grib = eccodes.codes_new_from_message(message)
    try:
        lat, lon = eccodes.codes_get_array(grib, "latitudes"), eccodes.codes_get_array(grib, "longitudes")
        lon = np.where(lon > 180, lon - 360, lon)
        inside = (lat >= SOUTH) & (lat <= NORTH) & (lon >= WEST) & (lon <= EAST)
        return eccodes.codes_get_array(grib, "values")[inside], lat[inside], lon[inside]
    finally:
        eccodes.codes_release(grib)


def tenths(rain: np.ndarray) -> np.ndarray:
    return np.where((rain >= 0) & (rain <= HIGHEST), np.round(rain * 10), MISSING).astype(np.uint16)


def month(when: tuple[int, int]) -> str:
    year, number = when
    path = FOLDER / f"{year}-{number:02}.npz"
    now = datetime.now(UTC).replace(tzinfo=None)
    last = datetime(year + number // 12, number % 12 + 1, 1)
    if path.exists() and last < now - timedelta(days=2):
        return f"{path.stem} ready"
    hours = [datetime(year, number, 1) + timedelta(hours=h) for h in range(int((min(last, now) - datetime(year, number, 1)).total_seconds() // 3600))]
    rows, lat, lon = [], None, None
    link = http.client.HTTPSConnection(HOST, timeout=40)
    for hour in hours:
        rain = None
        for _ in range(4):
            try:
                link.request("GET", SOURCE.format(hour))
                reply = link.getresponse()
                body = reply.read()
                if reply.status == 200:
                    # The first message of the file is the rain; the second counts the gauges used.
                    rain, lat, lon = read(body)
                break
            except (OSError, http.client.HTTPException, eccodes.CodesInternalError):
                link.close()
        rows.append(rain)
    if lat is None:
        return f"{path.stem} empty"
    known = [r is not None for r in rows]
    table = np.full((len(rows), len(lat)), MISSING, np.uint16)
    rain = np.stack([r for r in rows if r is not None])
    table[known] = tenths(rain)
    np.savez_compressed(path.with_suffix(".part.npz"), rain=table, lat=lat, lon=lon, hours=np.array(hours, "datetime64[h]"))
    path.with_suffix(".part.npz").rename(path)
    return f"{path.stem} {sum(known)} of {len(hours)} hours"


def main() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    today = datetime.now(UTC)
    months = [(y, m) for y in range(FIRST[0], today.year + 1) for m in range(1, 13)
              if FIRST <= (y, m) <= (today.year, today.month)]
    months = [tuple(map(int, a.split("-"))) for a in sys.argv[1:]] or months[::-1]
    with ProcessPoolExecutor(5) as pool:
        for line in pool.map(month, months):
            print(line, flush=True)


if __name__ == "__main__":
    main()
