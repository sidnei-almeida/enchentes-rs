"""The active river gauges of Rio Grande do Sul, from ANA's inventory."""
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import polars as pl

INVENTORY = "http://telemetriaws1.ana.gov.br/ServiceANA.asmx/ListaEstacoesTelemetricas?statusEstacoes=0&origem="
STATIONS = Path("data/stations.parquet")


def stations(xml: bytes) -> pl.DataFrame:
    rows = {}
    for row in ET.fromstring(xml).iter("Table"):
        text = {field.tag: (field.text or "").strip() for field in row}
        code, place = text.get("CodEstacao", ""), text.get("Municipio-UF", "")
        # River gauges have eight digits and start with the basin: 7 Uruguay, 8 Atlantic. The others only see rain.
        if place.endswith("-RS") and text.get("StatusEstacao") == "Ativo" and re.fullmatch(r"[78]\d{7}", code):
            rows[code] = {
                "code": code, "name": text["NomeEstacao"], "river": text.get("NomeRio", ""),
                "town": place.removesuffix("-RS"), "source": text.get("Origem", ""),
                "lat": float(text["Latitude"]), "lon": float(text["Longitude"]),
            }
    return pl.DataFrame(list(rows.values())).sort("code")


def main() -> None:
    with urllib.request.urlopen(INVENTORY, timeout=120) as reply:
        frame = stations(reply.read())
    frame.write_parquet(STATIONS)
    print(f"{frame.height} river gauges, {frame['river'].n_unique()} rivers, {frame['town'].n_unique()} towns")


if __name__ == "__main__":
    main()
