"""What the optical photos saw: the same floods as pipeline/radar.py, on the days without clouds.

Sentinel-2 (Copernicus, free, no key) sees colours, so wind on the water does not fool it as it does the radar, and it knows a flooded field
from a wet one. It sees nothing under clouds or trees. Rice fields are filled on purpose, and dams are always full: water that is also there
with the river low did not come from the river, so there the photos cannot say. Each photo is kept with the level of its hour.
Run: python -m pipeline.photo [a place ...], and then pipeline.plain, pipeline.depth and pipeline.plain limits.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import numpy as np
import polars as pl
import rasterio
from rasterio.transform import array_bounds
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import from_bounds
from scipy.ndimage import binary_dilation

from pipeline.around import SPOTS, box_of
from pipeline.radar import HOURS, LOW, SEARCH, UNDER, ask, grid_of
from pipeline.risk import ROOT
from pipeline.state import PLACES as STATE

KEPT = ROOT / "photo"
TOKEN = "https://planetarycomputer.microsoft.com/api/sas/v1/token/{}"
CLOUDS, CLEAR = (3, 8, 9, 10), 0.4  # classes of the photo: shadow, clouds and haze; share of the town and its land that has to be in sight
WET, DAMP, ROSE = 0, -0.15, 0.3  # index of water: open water; water if it also rose this much from the days of low river
PHOTOS, LOWS, REST = 6, 8, 10  # of high river; of low river; days without a high river before one of low river
RICE = (10, 11, 12, 1)  # months in which the fields are full
FIELDS = {"include": ["id", "bbox", "properties", "assets.B03.href", "assets.B11.href", "assets.SCL.href"], "exclude": ["links", "geometry"]}
SHIFT = 1000  # added to every photo since the version 4.00 of the processing
OPEN = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_USERAGENT": "river-map-build/1.0", "GDAL_HTTP_MAX_RETRY": 4, "GDAL_HTTP_RETRY_DELAY": 1}


def band(url: str, token: str, size: tuple, frame: rasterio.Affine, how: Resampling = Resampling.average) -> np.ndarray:
    """One band on the grid of the terrain. The pieces of ground are of thirty metres: twenty are enough to read."""
    with rasterio.Env(**OPEN), rasterio.open(f"/vsicurl/{url}?{token}") as source:
        window = from_bounds(*transform_bounds("EPSG:4326", source.crs, *array_bounds(*size, frame)), source.transform).round_offsets().round_lengths()
        part = 2 if source.res[0] < 15 and how == Resampling.average else 1
        raw = source.read(1, window=window, out_shape=(int(window.height) // part, int(window.width) // part), boundless=True, fill_value=0).astype("float32")
        place = source.window_transform(window) * rasterio.Affine.scale(window.width / raw.shape[1], window.height / raw.shape[0])
        out = np.zeros(size, "float32")
        reproject(raw, out, src_transform=place, src_crs=source.crs, dst_transform=frame, dst_crs="EPSG:4326", resampling=how, src_nodata=0, dst_nodata=0)
    return out


def index(item: dict, token: str, size: tuple, frame: rasterio.Affine) -> tuple[np.ndarray, np.ndarray]:
    """How much each piece of ground looks like water, from -1 to 1, and where nothing is seen."""
    shift = SHIFT if float(item["properties"].get("s2:processing_baseline", 2)) >= 4 else 0
    with ThreadPoolExecutor(3) as pool:
        green, short, kind = pool.map(lambda n: band(item["assets"][n]["href"], token, size, frame, Resampling.nearest if n == "SCL" else Resampling.average), ("B03", "B11", "SCL"))
    blind = (green == 0) | (short == 0) | binary_dilation(np.isin(kind, CLOUDS), iterations=5)
    green, short = np.maximum(green - shift, 1), np.maximum(short - shift, 1)
    return (green - short) / (green + short), blind


def photos(slug: str, code: str) -> pl.DataFrame:
    """Every photo of the place at an hour whose level we know."""
    river = pl.read_parquet("data/hourly.parquet", columns=["code", "at", "level"]).filter(pl.col("code").cast(pl.String) == code).drop_nulls("level").sort("at")
    box, found = box_of(slug), []
    for year in range(max(2016, river["at"].min().year), datetime.now().year + 1) if river.height else []:
        for one in ask(SEARCH, {"collections": ["sentinel-2-l2a"], "bbox": box, "datetime": f"{year}-01-01T00:00:00Z/{year}-12-31T23:59:59Z", "limit": 500, "query": {"eo:cloud_cover": {"lt": 60}}, "fields": FIELDS})["features"]:
            w, s, e, n = one["bbox"]
            if w < box[0] and s < box[1] and e > box[2] and n > box[3]:
                about = one["properties"]
                found.append((datetime.fromisoformat(about["datetime"]).replace(tzinfo=None) - timedelta(hours=3), about["eo:cloud_cover"], about.get("s2:nodata_pixel_percentage", 0.0), one["id"], one))
    if not found:
        return pl.DataFrame()
    table = pl.DataFrame([f[:4] + (i,) for i, f in enumerate(found)], schema=["at", "cloud", "none", "id", "item"], orient="row").with_columns(pl.col("none").cast(pl.Float64)).sort("none").unique(pl.col("at").dt.date(), keep="first").sort("at")
    level = pl.col("level").cast(pl.Float64)
    river = river.select("at", level, held=level.rolling_min_by("at", f"{HOURS}h"), before=level.rolling_max_by("at", f"{REST}d"))
    # Many of these gauges were read by a person at 7:00 and at 17:00: the level of the photo is between the two.
    table = table.join_asof(river.with_columns(last=pl.col("at")), on="at", strategy="backward").join_asof(river.select("at", next="at", then="level"), on="at", strategy="forward")
    gap, part = pl.col("next") - pl.col("last"), (pl.col("at") - pl.col("last")) / (pl.col("next") - pl.col("last"))
    table = table.filter(gap <= pl.duration(hours=HOURS)).with_columns(level=pl.col("level") + part.fill_nan(0) * (pl.col("then") - pl.col("level"))).with_columns(held=pl.min_horizontal("held", "level"))
    return table.with_columns(pl.Series("item", [found[i][4] for i in table["item"]], dtype=pl.Object))


def gather(slug: str, code: str, token: str, woods: str) -> str:
    table, flood = photos(slug, code), SPOTS[slug]["flood"]
    high = table.filter(pl.col("level") >= flood - UNDER).sort("level", descending=True) if table.height else table
    if not high.height:
        return f"{slug}: no photo of a high river"
    size, frame = grid_of(slug)
    west, north, tall, wide = frame.c, frame.f, *size
    middle = np.zeros(size, bool)
    w, s, e, n = box_of(slug)
    middle[int((n - north) / frame.e) : int((s - north) / frame.e), int((w - west) / frame.a) : int((e - west) / frame.a)] = True
    quiet = table.filter(pl.col("before") < flood - LOW, pl.col("cloud") < 5).sort("at", descending=True)
    rice = pl.col("at").dt.month().is_in(RICE)
    quiet = pl.concat([quiet.filter(rice).head(LOWS // 2), quiet.filter(~rice).head(LOWS // 2)])
    if quiet.height < 3:
        return f"{slug}: no photos of a low river to compare with"
    with ThreadPoolExecutor(4) as pool:
        lows = list(pool.map(lambda item: index(item, token, size, frame), quiet["item"]))
        usual = np.nanmedian([np.where(blind, np.nan, one) for one, blind in lows], 0)
        full = np.any([(one > WET) & ~blind for one, blind in lows], 0)
        cover = [band(one["assets"]["map"]["href"], woods, size, frame, Resampling.mode) for one in ask(SEARCH, {"collections": ["esa-worldcover"], "bbox": [west, north + tall * frame.e, west + wide * frame.a, north], "datetime": "2021-01-01T00:00:00Z/2021-12-31T23:59:59Z"})["features"]]
        trees = np.max(cover, 0) == 10 if len(cover) == 1 else np.any([c == 10 for c in cover], 0)
        kept, floods, high = {}, [], high.head(PHOTOS * 3)
        for (at, level, held), (one, blind) in zip(high.select("at", "level", "held").iter_rows(), pool.map(lambda item: index(item, token, size, frame), high["item"]), strict=True):
            if len(kept) == PHOTOS:
                break
            if blind[middle].mean() > 1 - CLEAR or sum(abs(at - other) < timedelta(days=15) for other in floods) > 1:
                continue
            wet = (one > WET) | ((one > DAMP) & (one - usual > ROSE))
            floods.append(at)
            kept[f"{at:%Y-%m-%d} {level:.0f} {held:.0f}"] = np.where(blind | trees | (wet & full), 2, wet).astype("uint8")
    KEPT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(KEPT / f"{slug}.npz", trees=trees, full=full, **kept)
    return f"{slug}: {high.height} photos of a high river, {quiet.height} of a low one, kept {', '.join(kept) or 'none'}"


def main(only: list[str]) -> None:
    token, woods = (ask(TOKEN.format(name))["token"] for name in ("sentinel-2-l2a", "esa-worldcover"))
    with ThreadPoolExecutor(5) as pool:
        for line in pool.map(lambda one: gather(*one, token, woods), [(p.slug, code) for code, p in STATE.items() if p.slug in SPOTS and (not only or p.slug in only)]):
            print(line, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
