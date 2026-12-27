"""Gathers what the simulation needs around each place: terrain, buildings, streets, services and the border of its municipality.

Everything is open: ANADEM (UFRGS and ANA), Microsoft and Google building outlines, OpenStreetMap and IBGE. A file that is there is not asked again.
data/places/spots.json has the places, from the database. Run: python -m pipeline.around [spots | names | ground | streets | borders | buildings]
The borders come in a format that needs one more library: uv run --with pyshp python -m pipeline.around borders
The buildings of the western border come from a set that needs two more libraries: uv run --with duckdb --with s2sphere python -m pipeline.around west
"""
import csv
import gzip
import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
import polars as pl
import shapely
from shapely.geometry import shape

ROOT, PLACES_FILE = Path("data/risco"), Path("data/places/spots.json")
SPOTS: dict[str, dict] = json.loads(PLACES_FILE.read_text()) if PLACES_FILE.exists() else {}
SIDE, UPDOWN, CELL = 0.085, 0.07, 1 / 3600
BEYOND = 0.165, 0.135  # degrees to each side in which the water is worked out: past the town it goes back into its bed before the end
AGENT = {"User-Agent": "river-map-build/1.0"}
IBGE = "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2024/UFs/RS/RS_Municipios_2024.zip"
TERRAIN = "/vsicurl/https://metadados.snirh.gov.br/files/anadem_v1_tiles/anadem_v1_{}.tif"
MICROSOFT = "https://minedbuildings.z5.web.core.windows.net/global-buildings/dataset-links.csv"
JOINED = "https://data.source.coop/vida/google-microsoft-osm-open-buildings/geoparquet/by_country_s2/country_iso=BRA/{}.parquet"
ASK = """[out:json][timeout:90];(way["highway"~"^(motorway|trunk|primary|secondary|tertiary|residential|unclassified|living_street)(_link)?$"]{b};
nwr["amenity"~"^(school|kindergarten|college|university|hospital|clinic|doctors|fire_station|police)$"]{b};way["natural"="water"]{b};
relation["natural"="water"]{b};way["waterway"~"^(river|riverbank)$"]{b};);out geom;"""
NAMED = {"Rio Uruguai": ("uruguai", "uruguay"), "Guaíba": ("jacuí", "guaíba")}


def box_of(slug: str) -> tuple[float, float, float, float]:
    lon, lat = SPOTS[slug]["lon"], SPOTS[slug]["lat"]
    return lon - SIDE, lat - UPDOWN, lon + SIDE, lat + UPDOWN


def wide_box_of(slug: str) -> tuple[float, float, float, float]:
    lon, lat = SPOTS[slug]["lon"], SPOTS[slug]["lat"]
    return lon - BEYOND[0], lat - BEYOND[1], lon + BEYOND[0], lat + BEYOND[1]


def elements(slug: str) -> list[dict]:
    return json.loads((ROOT / f"lugares/osm/{slug}.json").read_text())["elements"]


def _area(e: dict) -> object:
    spots = lambda line: [(p["lon"], p["lat"]) for p in line]
    if e["type"] == "way":
        return shapely.make_valid(shapely.Polygon(spots(e["geometry"]))) if len(e["geometry"]) > 3 else None
    sides = {role: shapely.union_all(shapely.polygonize([shapely.LineString(spots(m["geometry"])) for m in e.get("members", []) if m.get("role") == role and len(m.get("geometry", [])) > 1]).geoms) for role in ("outer", "inner")}
    return shapely.make_valid(shapely.difference(sides["outer"], sides["inner"]))


def water_of(slug: str) -> tuple[list, list]:
    """The line of the river of the gauge, and every piece of water drawn in its width."""
    names = NAMED.get(SPOTS[slug]["river"], (SPOTS[slug]["river"].replace("Rio ", "").lower(),))
    frame, lines, areas = shapely.box(*box_of(slug)), [], []
    for e in elements(slug):
        tags = e.get("tags", {})
        if e["type"] == "way" and tags.get("waterway") == "river" and any(n in tags.get("name", "").lower() for n in names) and len(e["geometry"]) > 1:
            lines.append(shapely.LineString([(p["lon"], p["lat"]) for p in e["geometry"]]))
        elif (tags.get("natural") == "water" or tags.get("waterway") == "riverbank") and (one := _area(e)) is not None:
            areas.append(shapely.intersection(one, frame))
    return lines, [a for a in areas if not a.is_empty]


def ask(url: str, path: Path, data: bytes | None = None) -> str:
    if path.exists() and path.stat().st_size > 50:
        return f"{path.name}: there"
    path.parent.mkdir(parents=True, exist_ok=True)
    for turn in range(4):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, data=data, headers=AGENT), timeout=200).read()
            raw = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" and path.suffix != ".gz" else raw
            if data and b'"elements"' not in raw:
                raise ValueError("no answer")
            path.write_bytes(raw)
            return f"{path.name}: {len(raw) // 1000} kB"
        except Exception as error:  # noqa: BLE001 - the servers refuse in many ways, and the answer to all is to wait
            said = error
            time.sleep(6 * (turn + 1))
    return f"{path.name}: FAILED, {said}"


def spots() -> None:
    import psycopg

    with psycopg.connect(os.environ["NEON_URL"]) as base:
        rows = base.execute("select slug, name, lon, lat, river, flood, usual, code, (select max(peak_cm) from floods f where f.slug = p.slug) from places p order by place_order").fetchall()
    towns = [(shapely.make_valid(shape(f["geometry"])), f["properties"]["codarea"]) for f in json.loads(Path("data/places/borders-mid.geojson").read_text())["features"]]
    names = {m["nome"]: str(m["id"]) for m in json.loads(_plain("https://servicodados.ibge.gov.br/api/v1/localidades/estados/43/municipios"))}
    # A gauge stands on the bank, which may be the neighbour's: the name of the place comes first.
    found = {slug: {"name": name, "lon": lon, "lat": lat, "town": names.get(name) or next(c for g, c in towns if g.buffer(0.002).contains(shapely.Point(lon, lat))), "river": river, "flood": flood, "usual": usual, "top": top or 0, "gauge": code} for slug, name, lon, lat, river, flood, usual, code, top in rows}
    PLACES_FILE.write_text(json.dumps(found, indent=1, ensure_ascii=False))
    print(f"{len(found)} places")


def _plain(url: str) -> bytes:
    raw = urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=60).read()
    return gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw


def ground(slug: str) -> str:
    import rasterio
    from rasterio.warp import Resampling, reproject

    out, box = ROOT / f"anadem/wide/{slug}.tif", wide_box_of(slug)
    if out.exists():
        return f"{slug}: there"
    out.parent.mkdir(parents=True, exist_ok=True)
    size = round(2 * BEYOND[1] / CELL), round(2 * BEYOND[0] / CELL)
    frame, grid = rasterio.transform.from_bounds(*box, size[1], size[0]), np.full(size, np.nan, "float32")
    with rasterio.Env(GDAL_HTTP_USERAGENT=AGENT["User-Agent"], GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3"):
        for tile in {("21" if x < -54 else "22") + ("J" if y > -32 else "H") for x in box[::2] for y in box[1::2]}:
            part = np.full(size, np.nan, "float32")
            with rasterio.open(TERRAIN.format(tile)) as source:
                reproject(rasterio.band(source, 1), part, dst_transform=frame, dst_crs="EPSG:4326", resampling=Resampling.bilinear, src_nodata=source.nodata, dst_nodata=np.nan)
            grid = np.where(np.isfinite(grid), grid, part)
    with rasterio.open(out, "w", driver="GTiff", height=size[0], width=size[1], count=1, dtype="float32", crs="EPSG:4326", transform=frame, nodata=np.nan, compress="deflate") as file:
        file.write(grid, 1)
    return f"{slug}: {np.nanmin(grid):.0f} to {np.nanmax(grid):.0f} m, {np.isnan(grid).mean():.1%} missing"


def square(lon: float, lat: float, deep: int = 9) -> str:
    x, s = int((lon + 180) / 360 * 2**deep), math.sin(math.radians(lat))
    y = int((0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * 2**deep)
    return "".join(str(((x >> i) & 1) + 2 * ((y >> i) & 1)) for i in range(deep - 1, -1, -1))


def squares(slug: str) -> set[str]:
    west, south, east, north = box_of(slug)
    return {square(x, y) for x in (west, east) for y in (south, north)}


def cut(one: str) -> str:
    """One tile of Microsoft, cut into a file for each place in it."""
    mine, number = [s for s in SPOTS if one in squares(s)], re.compile(rb"-?\d+\.\d+")
    got: dict[str, list] = {s: [] for s in mine}
    with gzip.open(ROOT / f"casas/gz/{one}.csv.gz") as file:
        for line in file:
            start = line.find(b"coordinates")
            if len(first := number.findall(line[start : start + 80])) > 1:
                x, y = float(first[0]), float(first[1])
                for slug in mine:
                    west, south, east, north = box_of(slug)
                    if west < x < east and south < y < north:
                        got[slug].append(shapely.to_wkb(shape(json.loads(line)["geometry"])))
    (ROOT / "casas/parte").mkdir(exist_ok=True)
    for slug, rows in got.items():
        pl.DataFrame({"wkb": rows}, schema={"wkb": pl.Binary}).write_parquet(ROOT / f"casas/parte/{slug}-{one}.parquet")
    return f"{one}: " + ", ".join(f"{s} {len(r)}" for s, r in got.items())


def buildings() -> None:
    links = {r["QuadKey"]: r["Url"] for r in csv.DictReader(_plain(MICROSOFT).decode().splitlines()) if r["Location"] == "Brazil"}
    wanted = sorted({q for s in SPOTS if not (ROOT / f"casas/vida/{s}.parquet").exists() for q in squares(s)} & set(links))
    with ThreadPoolExecutor(6) as pool:
        for said in pool.map(lambda q: ask(links[q], ROOT / f"casas/gz/{q}.csv.gz"), wanted):
            print(said, flush=True)
    with ProcessPoolExecutor(6) as pool:
        for said in pool.map(cut, wanted):
            print(said, flush=True)


def west() -> None:
    """Where Microsoft has nothing, the set that joins it with Google and OpenStreetMap."""
    import duckdb
    import s2sphere

    listed = _plain("https://data.source.coop/vida/?list-type=2&prefix=google-microsoft-osm-open-buildings/geoparquet/by_country_s2/country_iso=BRA/&max-keys=1000").decode()
    known = set(re.findall(r"BRA/(\d+)\.parquet", listed))
    base = duckdb.connect()
    base.execute("install spatial; load spatial; install httpfs; load httpfs")
    (ROOT / "casas/vida").mkdir(parents=True, exist_ok=True)
    for slug, spot in SPOTS.items():
        out, (a, b, c, d) = ROOT / f"casas/vida/{slug}.parquet", box_of(slug)
        if spot["lon"] > -53 or out.exists():
            continue
        found = {str(s2sphere.CellId.from_lat_lng(s2sphere.LatLng.from_degrees(y, x)).parent(deep).id()) for x in (a, c) for y in (b, d) for deep in range(3, 9)} & known
        base.execute(f"copy (select ST_AsWKB(geometry) as wkb, area_in_meters as area, bf_source as src, confidence as sure from read_parquet({[JOINED.format(f) for f in found]}) where bbox.xmin < {c} and bbox.xmax > {a} and bbox.ymin < {d} and bbox.ymax > {b}) to '{out}' (format parquet)")
        print(slug, base.execute(f"select count(*) from '{out}'").fetchone(), flush=True)


def names() -> None:
    """Every municipality of the state with its middle, so that a search always has an answer: the ones with no forecast show the nearest places that have one."""
    called = {str(m["id"]): m["nome"] for m in json.loads(_plain("https://servicodados.ibge.gov.br/api/v1/localidades/estados/43/municipios"))}
    middle = {f["properties"]["codarea"]: shapely.make_valid(shape(f["geometry"])).centroid for f in json.loads(Path("data/places/borders-mid.geojson").read_text())["features"]}
    rows = sorted([called[code], code, round(at.y, 2), round(at.x, 2)] for code, at in middle.items() if code in called)
    Path("web/src/lib/towns.json").write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
    print(f"{len(rows)} municipalities")


def borders() -> None:
    """The border of each municipality in full detail: the service of IBGE only gives a rough one."""
    import shapefile

    path = Path("data/places/malha/RS_Municipios_2024.zip")
    path.parent.mkdir(parents=True, exist_ok=True)
    ask(IBGE, path)
    wanted, out = {str(s["town"]) for s in SPOTS.values()}, Path("data/places/limites")
    out.mkdir(parents=True, exist_ok=True)
    with shapefile.Reader(str(path)) as rows:
        for row in rows.iterShapeRecords():
            code = str(row.record["CD_MUN"])
            if code in wanted:
                (out / f"{code}.json").write_text(json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"codarea": code}, "geometry": row.shape.__geo_interface__}]}))
    print(len(wanted), "borders")


def main(only: list[str]) -> None:
    if "spots" in only or not SPOTS:
        spots()
    if "west" in only:
        west()
    if not only or "ground" in only:
        with ThreadPoolExecutor(3) as pool:
            print(*pool.map(ground, SPOTS), sep="\n")
    if not only or "borders" in only:
        borders()
    if not only or "names" in only:
        names()
    if not only or "streets" in only:
        # One at a time: the server is a volunteer's.
        for slug in SPOTS:
            west_, south, east, north = box_of(slug)
            print(ask("https://overpass-api.de/api/interpreter", ROOT / f"lugares/osm/{slug}.json", urllib.parse.urlencode({"data": ASK.format(b=f"({south},{west_},{north},{east})")}).encode()), flush=True)
    if not only or "buildings" in only:
        buildings()


if __name__ == "__main__":
    main(sys.argv[1:])
