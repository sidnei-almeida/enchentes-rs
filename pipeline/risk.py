"""How many homes, schools and health units the water reaches at each level of the river, one table per town.

Where the Geological Survey has drawn the flooded land for each level, the addresses inside it are counted. Where it has not, the count
comes from the terrain (Copernicus), held at both ends by facts: the official flood level and the great flood of May 2024. This second way
is also run in the towns of the first, where the answer is known: how far it misses there is the range given everywhere else.
Only counts leave this file. Run: python -m pipeline.risk [exam]
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

import numpy as np
import polars as pl
import rasterio
import shapely
from rasterio.features import rasterize
from rasterio.warp import Resampling, reproject
from scipy.ndimage import binary_erosion, map_coordinates
from sklearn.neighbors import KNeighborsRegressor

ROOT, STEP = Path("data/risco"), 1 / 3600
KINDS = ("home", "school", "health")
FIRST = 10  # homes wet at the official flood level: what the outlines show in the three towns that have them
RANGE = (-0.10, 0.20)  # from the exam
# gauge, municipality, box, official flood level, peak of May 2024 (cm), folder of outlines, how many of the survey's flood marks (column of the height)
TOWNS = {
    "Muçum": ("86510000", "4312609", (-51.92, -29.20, -51.82, -29.12), 1800, 2600, None, ("MCM", -3)),
    "Encantado": ("86720000", "4306809", (-51.92, -29.28, -51.82, -29.18), 1200, 2314, None, ("MCE", -3)),
    "Estrela": ("86879300", "4307807", (-52.00, -29.55, -51.88, -29.42), 1900, 3367, None, None),
    "Lajeado": ("86879300", "4311403", (-52.05, -29.55, -51.93, -29.42), 1900, 3367, "86879300-lajeado", None),
    "São Sebastião do Caí": ("87170000", "4319505", (-51.44, -29.65, -51.32, -29.53), 1050, 1760, "87170000-são", None),
    "Montenegro": ("87270000", "4312401", (-51.52, -29.76, -51.40, -29.64), 600, 1002, "87270000-montenegro", None),
}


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


def seen(box: tuple) -> list:
    """The land under water in May 2024, seen from satellites (UFRGS)."""
    base, shapes = sqlite3.connect(f"file:{ROOT}/zenodo/cheias_v12.gpkg?mode=ro", uri=True), []
    for (blob,) in base.execute('select geom from "rhguaiba_planet-skysat_inundacao_obs_20240506"'):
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


def over(name: str) -> tuple[np.ndarray, int]:
    """Height of each address over the water of May 2024, and how many homes that water reached."""
    _, town, box, _, _, _, survey = TOWNS[name]
    table = addresses(town)
    lon, lat, home = table["lon"].to_numpy(), table["lat"].to_numpy(), (table["kind"] == "home").to_numpy()
    grid, frame = ground(box)
    height = at(grid, frame, lon, lat)
    if survey:
        known = marks(*survey, box)
        water = KNeighborsRegressor(3, weights="distance").fit(known[:, :2] * (0.87, 1), known[:, 2]).predict(np.c_[lon * 0.87, lat])
        rise = height - water - np.median(at(grid, frame, known[:, 0], known[:, 1]) - known[:, 2])
        reached = rise <= 0
    else:
        shapes = seen(box)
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
        reached = np.zeros(len(lon), bool)
        reached[np.unique(shapely.STRtree(shapely.points(lon, lat)).query(shapes, predicate="intersects")[1])] = True
    out = (lon < box[0]) | (lon > box[2]) | (lat < box[1]) | (lat > box[3])
    return np.where(out, np.inf, rise), int((reached & home & ~out).sum())


def reckoned(name: str):
    """From the terrain: the first homes at the official flood level, the homes of May 2024 at its peak, the terrain in between."""
    _, town, _, flood, peak, _, _ = TOWNS[name]
    rise, reached = over(name)
    order = np.sort(rise[(addresses(town)["kind"] == "home").to_numpy()])
    low, high = order[FIRST - 1], order[reached - 1]
    return lambda level: rise <= low + (high - low) * (level - flood) / (peak - flood)


def misses(name: str) -> dict[int, float]:
    """In a town with outlines: how much higher the terrain has to put the river to reach the homes really reached, as part of the way
    from the flood level to the peak of 2024."""
    _, town, _, flood, peak, _, _ = TOWNS[name]
    home, wet, tries = (addresses(town)["kind"] == "home").to_numpy(), reckoned(name), np.arange(flood - 200, peak + 1200, 10)
    curve = np.array([(wet(level) & home).sum() for level in tries])
    return {k: (np.interp(int((real & home).sum()), curve + np.arange(len(curve)) * 1e-6, tries) - k) / (peak - flood) for k, real in drawn(name).items() if flood < k <= peak}


def table(name: str) -> pl.DataFrame:
    gauge, town, _, flood, peak, folder, _ = TOWNS[name]
    kind, row = addresses(town)["kind"].to_numpy(), {"town": name, "gauge": gauge}
    count = lambda wet, what: int((wet & (kind == what)).sum())
    if folder:
        return pl.DataFrame([row | {"level": level, "source": "outline", **{f"{k}{side}": count(wet, k) for k in KINDS for side in ("", "_low", "_high")}} for level, wet in drawn(name).items()])
    wet, way = reckoned(name), peak - flood
    return pl.DataFrame([row | {"level": level, "source": "terrain", **{f"{k}{side}": count(wet(level + shift * way), k) for k in KINDS for side, shift in (("", 0), ("_low", RANGE[0]), ("_high", RANGE[1]))}} for level in range(flood, peak + 100, 50)])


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
        whole = pl.concat([table(name) for name in TOWNS])
        whole.write_csv("data/risk.csv")
        for name in ("Muçum", "Encantado", "Estrela"):
            print(name, [(r["level"], r["home_low"], r["home"], r["home_high"]) for r in whole.filter(pl.col("town") == name).iter_rows(named=True)][::2])
