"""Downloads the outlines of flooded land at each level of the river, published by the Geological Survey (SGB).

One file per level in data/risco/manchas/<gauge>-<town>/<cm>.json with its rings, lon and lat; the level is of that gauge.
São Sebastião do Caí and Montenegro are SGB's own models; Lajeado is by IPH-UFRGS (Parma, 2025).
What is already there is not asked again. Run: python -m pipeline.outlines
"""
import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SERVICE = "https://geoportal.sgb.gov.br/server/rest/services/hidrologia/BACIA_DO_CAI_MONTENEGRO/MapServer"
OUT = Path("data/risco/manchas")
GAUGE = {"MONTENEGRO": "87270000", "SÃO SEBASTIÃO DO CAI": "87170000", "LAJEADO": "86879300"}


def ask(path: str, **options: str) -> dict:
    link = f"{SERVICE}{path}?{urllib.parse.urlencode({'f': 'json', **options})}"
    for wait in (5, 20, 60, None):  # the service has slow hours
        try:
            with urllib.request.urlopen(urllib.request.Request(link, headers={"User-Agent": "Mozilla/5.0"}), timeout=240) as reply:
                answer = json.load(reply)
            break
        except (OSError, ValueError):
            if wait is None:
                raise
            time.sleep(wait)
    if "error" in answer or answer.get("exceededTransferLimit"):
        raise OSError(f"{path}: {answer.get('error', 'cut short')}")
    return answer


def keep(layer: int, path: Path) -> str:
    """Two metres of tolerance: the terrain under these outlines is not known better than that."""
    if not path.exists():
        found = ask(f"/{layer}/query", where="1=1", outSR="4674", returnGeometry="true", geometryPrecision="6", maxAllowableOffset="0.00002")
        path.write_text(json.dumps([[point[:2] for point in ring] for shape in found["features"] for ring in shape["geometry"]["rings"]]))
    return f"{path.name} {path.stat().st_size // 1000} kB"


def main() -> None:
    layers, jobs = {layer["id"]: layer for layer in ask("")["layers"]}, []
    for town, gauge in GAUGE.items():
        group = next(i for i, layer in layers.items() if layer["name"] == town)
        folder = OUT / f"{gauge}-{town.split()[0].lower()}"
        folder.mkdir(parents=True, exist_ok=True)
        for part in layers[group]["subLayerIds"]:
            for i in (layers[part]["subLayerIds"] or []) if layers[part]["name"] == "MODELAGEM" else []:
                if m := re.fullmatch(r"cota[ _](\d+) ?cm", layers[i]["name"], re.IGNORECASE):
                    jobs.append((i, folder / f"{int(m[1])}.json"))
    with ThreadPoolExecutor(1) as pool:
        for said in pool.map(keep, *zip(*jobs, strict=True)):
            print(said, flush=True)


if __name__ == "__main__":
    main()
