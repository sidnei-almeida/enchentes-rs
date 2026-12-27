"""Downloads river level, flow and rain readings from ANA's telemetry service.

Every 15 minutes, one file per gauge and year in data/raw. Finished years are
downloaded once. The service refuses many requests at a time, so only two run.
Each gauge is read from this year backwards, until two years in a row are empty.
"""
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

import polars as pl

from pipeline.stations import STATIONS

SERVICE = "http://telemetriaws1.ana.gov.br/ServiceANA.asmx/DadosHidrometeorologicos"
RAW = Path("data/raw")
FIRST_YEAR = 2013

# Upstream to downstream, so the order alone says who warns whom.
TAQUARI = {
    "86160000": "Passo Tainhas", "86329001": "Nova Roma do Sul", "86470800": "14 de Julho dam", "86472000": "Linha José Júlio",
    "86472600": "Santa Tereza", "86500000": "Passo Carreiro", "86507220": "Cotiporã",
    "86510000": "Muçum", "86560000": "Linha Colombo", "86581000": "Guaporé mouth",
    "86720000": "Encantado", "86733330": "Roca Sales", "86780000": "Barra do Fão",
    "86878700": "Arroio do Meio", "86879300": "Estrela", "86881000": "Bom Retiro do Sul",
    "86895000": "Porto Mariante", "86950000": "Taquari",
}
CAI = {
    "87168000": "São Vendelino", "87150000": "Linha Gonzaga", "87159600": "Nova Petrópolis", "87160000": "Nova Palmira",
    "87163000": "Vale Real", "87165001": "Feliz", "87168590": "Bom Princípio",
    "87170000": "São Sebastião do Caí", "87230000": "Costa do Cadeia", "87270000": "Montenegro",
}
SCHEMA = {"at": pl.String, "level": pl.Float64, "flow": pl.Float64, "rain": pl.Float64}


def fetch(code: str, first: date, last: date, tries: int = 6, wait: int = 120) -> pl.DataFrame:
    url = f"{SERVICE}?codEstacao={code}&dataInicio={first:%d/%m/%Y}&dataFim={last:%d/%m/%Y}"
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=wait) as reply:
                root = ET.fromstring(reply.read())
            break
        except (OSError, ET.ParseError):
            if attempt == tries - 1:
                raise
            time.sleep(2 * 2**attempt)
    number = lambda row, tag: float(text) if (text := (row.findtext(tag) or "").strip()) else None
    rows = [
        {"at": row.findtext("DataHora").strip(), "level": number(row, "Nivel"),
         "flow": number(row, "Vazao"), "rain": number(row, "Chuva")}
        for row in root.iter("DadosHidrometereologicos") if row.findtext("DataHora")
    ]
    return pl.DataFrame(rows, schema=SCHEMA).with_columns(pl.col("at").str.to_datetime("%Y-%m-%d %H:%M:%S")).sort("at")


def save(code: str) -> int:
    """Brings one gauge up to date and returns how many readings were new."""
    today, new, empty = date.today(), 0, 0
    for year in range(today.year, FIRST_YEAR - 1, -1):
        path = RAW / f"{code}-{year}.parquet"
        # A year is complete only in a file that was written when it was over.
        if path.exists() and date.fromtimestamp(path.stat().st_mtime) > date(year + 1, 1, 2):
            height = pl.scan_parquet(path).select(pl.len()).collect().item()
        else:
            frame = fetch(code, date(year, 1, 1), min(date(year, 12, 31), today))
            # Written aside and then renamed, so a stopped download never leaves half a file.
            frame.write_parquet(path.with_suffix(".part"))
            path.with_suffix(".part").rename(path)
            height = frame.height
            new += height
        empty = 0 if height else empty + 1
        if empty == 2:
            break
    return new


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    # The valleys tested first come first (86 Taquari-Antas, 87 Caí and Guaíba), so work on them does not wait.
    everything = {*TAQUARI, *CAI, *pl.read_parquet(STATIONS)["code"]}
    codes = sys.argv[1:] or sorted(everything, key=lambda code: (code[:2] not in ("86", "87"), code))
    failed = 0
    with ThreadPoolExecutor(2) as pool:
        jobs = {pool.submit(save, code): code for code in codes}
        for done, job in enumerate(as_completed(jobs), 1):
            try:
                print(f"{done}/{len(codes)} {jobs[job]}: {job.result()}", flush=True)
            except (OSError, ET.ParseError) as error:
                failed += 1
                print(f"{done}/{len(codes)} {jobs[job]}: FAILED {error}", flush=True)
    print(f"finished, {failed} failed")


if __name__ == "__main__":
    main()
