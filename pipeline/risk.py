"""How many homes, schools and health units the water reaches at each level of the river, one table per town.

Where the Geological Survey has drawn the flooded land for each level, the addresses inside it are counted. Where it has not, the count
comes from the terrain (Copernicus), held at both ends by facts: the official flood level and the great flood of May 2024. This second way
is also run in the towns of the first, where the answer is known: how far it misses there is the range given everywhere else.
What people are shown is the most (`_high`): too many is a smaller mistake than too few. The likely count goes beside it as a detail.
Only counts leave this file. Run: python -m pipeline.risk [exam]
"""
import json
import re
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import polars as pl
import rasterio
import shapely
from rasterio.features import rasterize
from rasterio.warp import Resampling, reproject
from scipy.ndimage import binary_erosion, map_coordinates, minimum_filter
from sklearn.neighbors import KNeighborsRegressor

ROOT, STEP = Path("data/risco"), 1 / 3600
KINDS = ("home", "school", "health")
FIRST = 10  # homes wet at the official flood level: what the outlines show in the three towns that have them
RANGE = (-0.10, 0.20)  # from the exam
REPORTED = {"Montenegro": 5340}  # homes the town declared damaged in May 2024, more than any map shows
DRAWN = 0.15  # how far an outline is from what the satellites saw at the peak of 2024, in the worst of the two towns that have both
SEEN, SIMULATED = "rhguaiba_planet-skysat_inundacao_obs_20240506", "rhguaiba_hecras_inundacao_simulada_550cm"
# gauge, municipality, box, official flood level, peak of May 2024 (cm, levelled by the Survey), folder of outlines, flood marks to use.
# The marks judge the satellites: in Encantado and Lajeado the edge they saw runs along the marks. In Muçum it falls short of 11 of 12, so
# there the marks give the water, the satellites the least and the simulation, which goes past all 12, the most.
TOWNS = {
    "Muçum": ("86510000", "4312609", (-51.92, -29.20, -51.82, -29.12), 1800, 2600, None, ("MCM", -3)),
    "Encantado": ("86720000", "4306809", (-51.92, -29.28, -51.82, -29.18), 1200, 2314, None, None),
    "Estrela": ("86879300", "4307807", (-52.00, -29.55, -51.88, -29.42), 1900, 3367, None, None),
    "Lajeado": ("86879300", "4311403", (-52.05, -29.55, -51.93, -29.42), 1900, 3367, "86879300-lajeado", None),
    "São Sebastião do Caí": ("87170000", "4319505", (-51.44, -29.65, -51.32, -29.53), 1050, 1751, "87170000-são", None),
    "Montenegro": ("87270000", "4312401", (-51.52, -29.76, -51.40, -29.64), 600, 1002, "87270000-montenegro", None),
}

# Nova Palmira is countryside: nothing was drawn or seen there, so the homes within REACH km of the gauge are held against the river beside them.
RURAL = ("Nova Palmira", "87160000", (-51.24, -29.39, -51.14, -29.28), (-51.18889, -29.33556), 470, 1078, 21)
REACH, DOUBT = 3, 300  # km; cm, what the terrain missed at the marks of the other valley


def addresses(town: str) -> pl.DataFrame:
    return pl.read_parquet(ROOT / "homes.parquet").filter((pl.col("town") == town) & pl.col("kind").is_in(KINDS))


def inside(points: np.ndarray, path: Path) -> np.ndarray:
    """Outer rings run clockwise and holes the other way: a point is wet when it is in more of the first than of the second."""
    tree, net = shapely.STRtree(points), np.zeros(len(points), int)
    for ring in json.loads(path.read_text()):
        shape = shapely.make_valid(shapely.Polygon(ring))
        net[tree.query(shape, predicate="intersects")] += -1 if shapely.is_ccw(shapely.LinearRing(ring)) else 1
    return net > 0


def drawn(name: str) -> dict[int, np.ndarray]:
    """From the outlines: for each level, which addresses are wet. A higher level never dries what a lower one wets."""
    table, wet, out = addresses(TOWNS[name][1]), None, {}
    points = shapely.points(table["lon"].to_numpy(), table["lat"].to_numpy())
    for path in sorted((ROOT / "manchas" / TOWNS[name][5]).glob("*.json"), key=lambda p: int(p.stem)):
        now = inside(points, path)
        wet = now if wet is None else wet | now
        out[int(path.stem)] = wet
    return out


def ground(box: tuple) -> tuple[np.ndarray, rasterio.Affine]:
    west, south, east, north = box
    shape = round((north - south) / STEP), round((east - west) / STEP)
    out, frame = np.full(shape, np.nan, "float32"), rasterio.transform.from_bounds(west, south, east, north, shape[1], shape[0])
    for path in sorted(ROOT.glob("copernicus/*.tif")):
        with rasterio.open(path) as source:
            part = np.full(shape, np.nan, "float32")
            reproject(rasterio.band(source, 1), part, dst_transform=frame, dst_crs="EPSG:4326", resampling=Resampling.bilinear, src_nodata=source.nodata, dst_nodata=np.nan)
        out = np.where(np.isfinite(part), part, out)
    return out, frame


def at(grid: np.ndarray, frame: rasterio.Affine, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    return map_coordinates(grid, ((lat - frame.f) / frame.e - 0.5, (lon - frame.c) / frame.a - 0.5), order=1, mode="nearest")


def flooded(box: tuple, layer: str = SEEN) -> list:
    """The land under water in May 2024 (UFRGS), as seen from satellites or as simulated."""
    base, shapes = sqlite3.connect(f"file:{ROOT}/zenodo/cheias_v12.gpkg?mode=ro", uri=True), []
    for (blob,) in base.execute(f'select geom from "{layer}"'):
        shape = shapely.from_wkb(blob[8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(blob[3] >> 1) & 7]:])
        if shape.intersects(shapely.box(*box)):
            shapes.append(shapely.make_valid(shape))
    return shapes


def marks(prefix: str, column: int, box: tuple) -> np.ndarray:
    """Longitude, latitude and height of the highest water of May 2024, measured in the field by the Survey (note 24939.13)."""
    angle, found = r"-?(\d\d)°(\d\d)'(\d\d\.\d+)\"", []
    for line in (ROOT / "sgb/24939.13.txt").read_text().replace(",", ".").splitlines():
        if m := re.match(rf"\s*{prefix}[^°]*?\s+{angle}\s+{angle}(.*)", line):
            lat, lon = (-(int(m[i]) + int(m[i + 1]) / 60 + float(m[i + 2]) / 3600) for i in (1, 4))
            if box[0] < lon < box[2] and box[1] < lat < box[3]:
                found.append((lon, lat, float(re.findall(r"(?<![\d:.])-?\d+\.\d+(?![\d:.])", m[7])[column])))
    return np.array(found)


def under(lon: np.ndarray, lat: np.ndarray, shapes: list) -> np.ndarray:
    wet = np.zeros(len(lon), bool)
    wet[np.unique(shapely.STRtree(shapely.points(lon, lat)).query(shapes, predicate="intersects")[1])] = True
    return wet


def over(name: str, places: tuple[np.ndarray, np.ndarray] | None = None) -> tuple[np.ndarray, int]:
    """Height of each address over the water of May 2024, and how many homes that water reached. Or the height of other places."""
    _, town, box, _, _, _, survey = TOWNS[name]
    table = addresses(town)
    lon, lat, home = table["lon"].to_numpy(), table["lat"].to_numpy(), (table["kind"] == "home").to_numpy()
    if places:
        lon, lat, home = *places, np.zeros(len(places[0]), bool)
    grid, frame = ground(box)
    height = at(grid, frame, lon, lat)
    if survey:
        known = marks(*survey, box)
        water = KNeighborsRegressor(3, weights="distance").fit(known[:, :2] * (0.87, 1), known[:, 2]).predict(np.c_[lon * 0.87, lat])
        rise = height - water - np.median(at(grid, frame, known[:, 0], known[:, 1]) - known[:, 2])
        reached = rise <= 0
    else:
        shapes = flooded(box)
        wet = rasterize(shapes, out_shape=grid.shape, transform=frame) > 0
        slope = np.hypot(*np.gradient(grid))
        row, col = np.where(wet & ~binary_erosion(wet) & (slope < 4) & np.isfinite(grid))
        plane = lambda r, c: np.stack([np.ones_like(r, float), r / grid.shape[0] - 0.5, c / grid.shape[1] - 0.5], -1)
        weight, z = np.ones(len(row)), grid[row, col]
        for _ in range(30):
            fit = np.linalg.lstsq(plane(row, col) * weight[:, None], z * weight, rcond=None)[0]
            miss = np.abs(z - plane(row, col) @ fit)
            weight = np.sqrt(1 / np.maximum(1, miss / (1.3 * 1.48 * np.median(miss))))
        rise = height - plane((lat - frame.f) / frame.e - 0.5, (lon - frame.c) / frame.a - 0.5) @ fit
        reached = under(lon, lat, shapes)
    out = (lon < box[0]) | (lon > box[2]) | (lat < box[1]) | (lat > box[3])
    return np.where(out, np.inf, rise), int((reached & home & ~out).sum())


def reckoned(name: str):
    """From the terrain: the first homes at the official flood level, the homes of May 2024 at its peak, the terrain in between.
    Gives what is wet at a level: as reckoned, at least and at most."""
    _, town, box, flood, peak, _, survey = TOWNS[name]
    rise, reached = over(name)
    known, tops = addresses(town), [reached] * 3
    home = (known["kind"] == "home").to_numpy()
    if survey:
        lon, lat = known["lon"].to_numpy(), known["lat"].to_numpy()
        tops[1:] = [int((under(lon, lat, flooded(box, layer)) & home & np.isfinite(rise)).sum()) for layer in (SEEN, SIMULATED)]
    order = np.sort(rise[home])
    low, highs = order[FIRST - 1], [order[top - 1] for top in tops]

    def wet(level: float, side: int = 0) -> np.ndarray:
        moved = level + (0, *RANGE)[side] * (peak - flood)
        return rise <= low + (highs[side] - low) * (moved - flood) / (peak - flood)

    return wet


def level_at(name: str, lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """From the terrain: the level of the gauge, in cm, at which the water gets to each place."""
    _, town, _, flood, peak, _, _ = TOWNS[name]
    rise, reached = over(name)
    order = np.sort(rise[(addresses(town)["kind"] == "home").to_numpy()])
    return flood + (over(name, (lon, lat))[0] - order[FIRST - 1]) / (order[reached - 1] - order[FIRST - 1]) * (peak - flood)


def misses(name: str) -> dict[int, float]:
    """In a town with outlines: how much higher the terrain has to put the river to reach the homes really reached, as part of the way
    from the flood level to the peak of 2024."""
    _, town, _, flood, peak, _, _ = TOWNS[name]
    home, wet, tries = (addresses(town)["kind"] == "home").to_numpy(), reckoned(name), np.arange(flood - 200, peak + 1200, 10)
    curve = np.array([(wet(level) & home).sum() for level in tries])
    return {k: (np.interp(int((real & home).sum()), curve + np.arange(len(curve)) * 1e-6, tries) - k) / (peak - flood) for k, real in drawn(name).items() if flood < k <= peak}


def table(name: str) -> pl.DataFrame:
    gauge, town, box, flood, peak, folder, _ = TOWNS[name]
    known = addresses(town)
    kind, rows = known["kind"].to_numpy(), []

    def add(level: int, source: str, best: np.ndarray, least: np.ndarray | None = None, most: np.ndarray | None = None, excess: float = 1 + DRAWN) -> None:
        row = {"town": name, "gauge": gauge, "level": level, "source": source}
        for k in KINDS:
            n = int((best & (kind == k)).sum())
            row |= {k: n, f"{k}_low": round(n * (1 - DRAWN)) if least is None else int((least & (kind == k)).sum()), f"{k}_high": round(n * excess + 0.49) if most is None else int((most & (kind == k)).sum())}
        rows.append(row)

    if not folder:
        wet = reckoned(name)
        for level in range(flood, peak + 100, 50):
            add(level, "terrain", *(wet(level, side) for side in range(3)))
        return pl.DataFrame(rows)
    maps, lon, lat, home = drawn(name), known["lon"].to_numpy(), known["lat"].to_numpy(), kind == "home"
    # Where the simulation or the town itself counts more homes in May 2024 than the outline, the most grows towards that number.
    counted = max(int((under(lon, lat, flooded(box, SIMULATED)) & home).sum()), REPORTED.get(name, 0))
    excess = max(1 + DRAWN, counted / max(1, (maps[min(maps, key=lambda k: abs(k - peak))] & home).sum()))
    for level, wet in maps.items():
        add(level, "outline", wet, excess=1 + DRAWN + (excess - 1 - DRAWN) * min(1, max(0, (level - flood) / (peak - flood))))
    top = max(maps)
    if peak > top + 25:  # the outlines end below the peak of 2024: from there on, up to what the satellites saw
        seen, rise = under(lon, lat, flooded(box)), over(name)[0]
        more = seen & ~maps[top] & np.isfinite(rise)
        for level in range(top + 50, peak + 50, 50):
            add(level, "satellite", maps[top] | (more & (rise <= np.quantile(rise[more], min(1, (level - top) / (peak - top))))))
    return pl.DataFrame(rows)


def countryside() -> pl.DataFrame:
    name, gauge, box, (east, north), flood, peak, usual = RURAL
    known = pl.read_parquet(ROOT / "homes.parquet").filter(pl.col("kind").is_in(KINDS) & pl.col("lon").is_between(box[0], box[2]) & pl.col("lat").is_between(box[1], box[3]))
    known = known.filter(((pl.col("lon") - east) * 97.1).pow(2) + ((pl.col("lat") - north) * 111.3).pow(2) < REACH**2)
    grid, frame = ground(box)
    beside = minimum_filter(grid, 31)
    at_gauge = beside[int((north - frame.f) / frame.e), int((east - frame.c) / frame.a)]
    lon, lat, kind = known["lon"].to_numpy(), known["lat"].to_numpy(), known["kind"].to_numpy()
    river = at(beside, frame, lon, lat)
    rise = np.where(river < at_gauge + 8, at(grid, frame, lon, lat) - river, np.inf) * 100 + usual
    return pl.DataFrame([{"town": name, "gauge": gauge, "level": level, "source": "countryside", **{f"{k}{side}": int(((rise <= level + shift) & (kind == k)).sum()) for k in KINDS for side, shift in (("", 0), ("_low", -DOUBT), ("_high", DOUBT))}} for level in [flood, *range(500, peak + 100, 50)]])


def exam() -> None:
    known = {name: misses(name) for name, town in TOWNS.items() if town[5]}
    for name, miss in known.items():
        others = [m for other, values in known.items() if other != name for m in values.values()]
        low, high = min(others), max(others)
        print(f"{name}: needs {min(miss.values()):+.2f} to {max(miss.values()):+.2f}; the other two allow {low:+.2f} to {high:+.2f}; inside {sum(low <= m <= high for m in miss.values())} of {len(miss)}")
    every = [m for values in known.values() for m in values.values()]
    print(f"range to keep in RANGE: {min(every):+.2f} to {max(every):+.2f}")


if __name__ == "__main__":
    if sys.argv[1:] == ["exam"]:
        exam()
    else:
        with ProcessPoolExecutor(4, mp_context=get_context("spawn")) as pool:  # never fork after polars
            rural = pool.submit(countryside)
            whole = pl.concat([*pool.map(table, TOWNS), rural.result()])
        whole.write_csv("data/risk.csv")
        for name in ("Muçum", "Encantado", "Estrela", "São Sebastião do Caí", "Nova Palmira"):
            print(name, [(r["level"], r["home_low"], r["home"], r["home_high"]) for r in whole.filter(pl.col("town") == name).iter_rows(named=True)][::2])
