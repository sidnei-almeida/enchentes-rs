"""Downloads river level, flow and rain readings from ANA's telemetry service.

Every 15 minutes, one file per gauge and year in data/raw. Finished years are
downloaded once. The service refuses many requests at a time, so only two run.
"""
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import polars as pl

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


def fetch(code: str, first: date, last: date) -> pl.DataFrame:
    url = f"{SERVICE}?codEstacao={code}&dataInicio={first:%d/%m/%Y}&dataFim={last:%d/%m/%Y}"
    for attempt in range(6):
        try:
            with urllib.request.urlopen(url, timeout=120) as reply:
                root = ET.fromstring(reply.read())
            break
        except (OSError, ET.ParseError):
            if attempt == 5:
                raise
            time.sleep(2 * 2**attempt)
    number = lambda row, tag: float(text) if (text := (row.findtext(tag) or "").strip()) else None  # noqa: E731
    rows = [
        {"at": row.findtext("DataHora").strip(), "level": number(row, "Nivel"),
         "flow": number(row, "Vazao"), "rain": number(row, "Chuva")}
        for row in root.iter("DadosHidrometereologicos") if row.findtext("DataHora")
    ]
    return pl.DataFrame(rows, schema=SCHEMA).with_columns(pl.col("at").str.to_datetime("%Y-%m-%d %H:%M:%S")).sort("at")


def save(job: tuple[str, int]) -> str:
    code, year = job
    path = RAW / f"{code}-{year}.parquet"
    today = date.today()
    if path.exists() and year < today.year:
        return ""
    frame = fetch(code, date(year, 1, 1), min(date(year, 12, 31), today))
    frame.write_parquet(path)
    return f"{code} {year}: {frame.height}"


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    codes = sys.argv[1:] or [*TAQUARI, *CAI]
    jobs = [(code, year) for code in codes for year in range(FIRST_YEAR, date.today().year + 1)]
    failed = []
    with ThreadPoolExecutor(2) as pool:
        for job, future in [(job, pool.submit(save, job)) for job in jobs]:
            try:
                future.result()
            except (OSError, ET.ParseError) as error:
                failed.append(f"{job}: {error}")
    print(f"{len(jobs) - len(failed)} of {len(jobs)} files ready", *failed, sep="\n")


if __name__ == "__main__":
    main()
