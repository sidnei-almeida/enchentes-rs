"""Downloads the bulletins of the Brazilian Geological Survey (SGB) and reads the forecasts written in them.

The survey keeps every bulletin of the Taquari and Caí warning systems, zipped by month, in its public repository
(rigeo.sgb.gov.br). They say the level of each town 4, 6 or 10 hours ahead. Writes data/official.parquet, one line
per town and bulletin: the hour of the readings used, when the file was made, how far ahead, the level at that hour
and who read it, and the level forecast, in cm. Needs pdftotext (poppler). Run: python -m pipeline.official
"""
import io
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl

API = "https://rigeo.sgb.gov.br/server/api"
KEPT = Path("data/official")
TITLE = re.compile(r"Operação do sistema de alerta hidrológico da bacia do rio (Taquari|Caí) (20\d\d)", re.IGNORECASE)
# The name of each town in the sentences, of its gauge in the table, and of the place written before the numbers.
TOWNS = {
    "86510000": ("Taquari", "Muçum", r"Muçum\b", "Muçum"),
    "86720000": ("Taquari", "Encantado", r"Encantado\b", "Encantado"),
    "86879300": ("Taquari", "Estrela", r"Estrela\b", "(?:Estrela|Lajeado)"),
    "87170000": ("Caí", "São Sebastião do Caí", r"Barca do Ca", "São Sebastião do Caí"),
    "87270000": ("Caí", "Montenegro", r"(?:Passo Montenegro|Régua do Cais)", "(?:Montenegro|Capela de Santana)"),
}


def ask(address: str) -> bytes:
    for wait in (2, 5, 10, 0):
        try:
            request = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=300) as reply:
                return reply.read()
        except OSError:
            if not wait:
                raise
            time.sleep(wait)
    raise AssertionError


def archives() -> Iterator[tuple[str, str]]:
    """The name and address of each monthly file of the two rivers."""
    items = {}
    for river in ("Taquari", "Caí"):
        for year in range(2022, datetime.now().year + 1):
            query = urllib.parse.quote(f"operação do sistema de alerta hidrológico da bacia do rio {river} {year}")
            found = json.loads(ask(f"{API}/discover/search/objects?dsoType=item&size=20&query={query}"))
            for entry in found["_embedded"]["searchResult"]["_embedded"]["objects"]:
                item = entry["_embedded"]["indexableObject"]
                if title := TITLE.fullmatch(item["name"].strip()):
                    items[item["uuid"]] = f"{title[1].title()}-{title[2]}"
    for item, name in items.items():
        for bundle in json.loads(ask(f"{API}/core/items/{item}/bundles"))["_embedded"]["bundles"]:
            if bundle["name"] == "ORIGINAL":
                for file in json.loads(ask(f"{API}/core/bundles/{bundle['uuid']}/bitstreams?size=100"))["_embedded"]["bitstreams"]:
                    if file["name"].endswith(".zip"):
                        yield f"{name}-{file['name'][:-4]}".replace(" ", "_"), f"{API}/core/bitstreams/{file['uuid']}/content"


def unpack(job: tuple[str, str]) -> None:
    """Keeps only the text of each bulletin."""
    name, address = job
    folder = KEPT / name
    if folder.exists():
        return
    texts = {}
    with zipfile.ZipFile(io.BytesIO(ask(address))) as pack:
        for entry in pack.infolist():
            if entry.filename.lower().endswith(".pdf"):
                said = subprocess.run(["pdftotext", "-layout", "-", "-"], input=pack.read(entry), capture_output=True, check=True)
                texts[Path(entry.filename).stem + ".txt"] = said.stdout
    folder.mkdir(parents=True)
    for file, text in texts.items():
        (folder / file).write_bytes(text)


def centimetres(number: str, unit: str) -> float:
    return float(number.replace(".", "").replace(",", ".")) * (100 if unit == "m" else 1)


def hour(name: str, flat: str) -> datetime:
    """The hour of the readings: the one in the name of the file when the text also has it, or the first in the text."""
    found = re.search(r"referência[^:]{0,80}: ?(\d\d)/(\d\d)/(\d{4}),? (\d\d):(\d\d)", flat) or re.search(r"(\d\d)/(\d\d)/(\d{4}) (\d\d):(\d\d)", flat)
    named = re.search(r"(20\d\d)[.\-]?(\d\d)[.\-]?(\d\d)[_ \-]+(\d\d)(?:\.(\d\d))?(?=\D)", name)
    other = datetime(int(named[1]), int(named[2]), int(named[3]), int(named[4]) % 24, int(named[5] or 0)) if named else None
    if not found:
        return other
    day, month, year, at, minute = (int(part) for part in found.groups())
    told = datetime(year, month, day, at % 24, minute)
    if not other:
        return told
    stamps = {(int(s[2] or year), int(s[1]), int(s[0]), int(s[3]) % 24) for s in re.findall(r"(\d\d)/(\d\d)(?:/(\d{4}))?[ -]+(\d\d):\d\d", flat)}
    return other if (other.year, other.month, other.day, other.hour) in stamps else told


def read(file: Path) -> list[dict]:
    text = file.read_text(errors="ignore")
    flat, river = re.sub(r"\s+", " ", text), file.parent.name.split("-")[0]
    at, rows = hour(file.stem, flat), []
    made = re.search(r"-(20\d{6}) - (\d{6})", file.stem)
    # Marks beside a level: what each one means is written under the table, and it changed over the years.
    legend = dict(re.findall(r"(?<![*+])(\*{1,3}|\+) ?(Valor (?:informado|[Ee]stimado))", flat))
    for code, (mine, town, gauge, place) in TOWNS.items():
        if mine != river:
            continue
        line = next((" ".join(row.split()) for row in text.splitlines() if re.match(r"[\W#]*" + gauge, row.strip())), "")
        # After the place come the rain of the day, or a dash, and the level, or a dash when the gauge is silent.
        found = re.match(r".*" + place + r"\s+(?:-|\d+(?:,\d+)?)\s+(-|\d{2,4})(?![\d,])\s*(\*{1,3}|\+(?!\d))?", line)
        now, mark = (found[1], found[2]) if found and found[1] != "-" else (None, None)
        how = None if now is None else "another gauge" if "Régua" in line else "gauge" if not mark else "observer" if legend.get(mark) == "Valor informado" else "estimate"
        told = [(int(s[3]), centimetres(s[1], s[2])) for s in re.finditer(
            r"(?:Em|No município de|Nos municípios de) " + town + r"[^.:]{0,40}?,? o nível do rio \w+ provavelmente atingirá a cota de ([\d.,]+) ?(cm|m) nas próximas (\d+) ?h", flat)]
        single, ahead = re.search(town + r": O nível, provavelmente ?, atingirá: ?([\d.,]+) ?(m|cm)", flat), re.search(r"próximas (\d+) horas \(", flat)
        if single and ahead:
            told.append((int(ahead[1]), centimetres(single[1], single[2])))
        rows += [{"code": code, "at": at, "made": datetime.strptime(" ".join(made.groups()), "%Y%m%d %H%M%S") if made else None, "ahead": hours,
                  "now": float(now) if now else None, "how": how, "forecast": level, "file": f"{file.parent.name}/{file.stem}"} for hours, level in told or [(None, None)]]
    return rows


def main() -> None:
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(unpack, archives()))
    files = sorted(KEPT.glob("*/*.txt"))
    schema = {"code": pl.String, "at": pl.Datetime, "made": pl.Datetime, "ahead": pl.Int64, "now": pl.Float64, "how": pl.String, "forecast": pl.Float64, "file": pl.String}
    found = pl.DataFrame([row for file in files for row in read(file)], schema=schema)
    # The same bulletin is sometimes sent twice: the last one counts.
    found = found.sort("at", "file").unique(["code", "at", "ahead"], keep="last", maintain_order=True)
    found.write_parquet("data/official.parquet")
    said = found.drop_nulls("forecast")
    print(f"{len(files)} bulletins, {said['file'].n_unique()} with a forecast; {len(said)} forecasts of a town, {said['at'].min()} to {said['at'].max()}")
    late = (pl.col("made") - pl.col("at")).dt.total_minutes()
    print("minutes from the readings to the file:", said.filter(late.is_between(0, timedelta(hours=8).total_seconds() / 60)).select(middle=late.median(), n=late.count()).row(0))


if __name__ == "__main__":
    main()
