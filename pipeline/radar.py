"""What the radar saw: real floods of each place, photographed through the clouds, against the water that the terrain alone would draw.

The terrain fills a flat plain like a bath. Sentinel-1 (Copernicus, free, no key) passes over the state every few days, day or night, and open
water is dark to it. `gather` keeps the passes made with the river near or over its flood level, on the grid of the terrain. `learn` corrects
the level at which each piece of ground gets wet. The radar does not see water between houses or under trees: there the terrain decides, so
the count of homes in town never falls because of it. `exam` judges each flood with a correction that never saw it: reports/metrics/radar.csv.
Run: python -m pipeline.radar gather | exam [a place ...], and then pipeline.plain and pipeline.depth.
"""
import json
import sys
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timedelta
from multiprocessing import get_context

import numpy as np
import polars as pl
import rasterio
from rasterio.transform import array_bounds
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import from_bounds
from scipy.ndimage import (
    binary_closing,
    binary_opening,
    label,
    median_filter,
    minimum_filter,
    minimum_position,
    uniform_filter,
)
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

from pipeline.around import SPOTS, box_of
from pipeline.risk import ROOT
from pipeline.state import PLACES as STATE

SEEN = ROOT / "radar"
SEARCH = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
TOKEN = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-1-rtc"
WATER, MAYBE, FELL = -14.5, -12, 4  # dB: open water; water if it also got this much darker than on dry days
TREES, REEDS = -7.5, 3  # dB: woods and houses, where the radar is blind; brighter than on dry days is water among plants
UNDER, LOW, FLOODS, DRY = 60, 200, 4, 3  # cm under the flood level that still count; cm under it that a dry day needs; pictures of each
CALM = 0.6  # share of the water of dry days that has to look like water: on a day of wind the radar sees waves and not a river
HOURS = 12  # a field seen dry while the river climbs may still get wet: only the level held for these hours counts for dry land
GAPS = 3  # pieces of ground of thirty metres: dry land narrower than twice this, between two waters, is taken as wet
PUDDLE = 30  # pieces of ground of thirty metres: less water than this, apart from the river, is not drawn
HILL = 200  # cm over the river, by the terrain: water seen higher than this is a dam or a field full of rain
LATE, FADE = 200, 300  # cm: how much later than the terrain says at most, and over how many it is forgotten above the highest flood seen


def ask(url: str, body: dict | None = None) -> dict:
    head = {"Content-Type": "application/json", "User-Agent": "river-map-build/1.0"}
    for turn in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode() if body else None, head), timeout=60) as answer:
                return json.load(answer)
        except OSError:
            if turn == 3:
                raise
    return {}


def grid_of(slug: str) -> tuple[tuple[int, int], rasterio.Affine]:
    with rasterio.open(ROOT / f"anadem/wide/{slug}.tif") as source:
        return source.shape, source.transform


def passes(slug: str, code: str) -> pl.DataFrame:
    """Every pass over the place at an hour whose level we know."""
    river = pl.read_parquet("data/hourly.parquet", columns=["code", "at", "level"]).filter(pl.col("code").cast(pl.String) == code).drop_nulls("level").sort("at")
    box, found = box_of(slug), []
    for year in range(max(2015, river["at"].min().year), datetime.now().year + 1) if river.height else []:
        for one in ask(SEARCH, {"collections": ["sentinel-1-rtc"], "bbox": box, "datetime": f"{year}-01-01T00:00:00Z/{year}-12-31T23:59:59Z", "limit": 500})["features"]:
            w, s, e, n = one["bbox"]
            if "vv" in one["assets"] and w < box[0] and s < box[1] and e > box[2] and n > box[3]:
                at = datetime.fromisoformat(one["properties"]["datetime"]).replace(tzinfo=None) - timedelta(hours=3)
                found.append((at, one["properties"]["sat:relative_orbit"], one["assets"]["vv"]["href"]))
    if not found:
        return pl.DataFrame(schema={"at": pl.Datetime, "orbit": pl.Int64, "url": pl.String, "level": pl.Float64, "held": pl.Float64})
    table = pl.DataFrame(found, schema=["at", "orbit", "url"], orient="row").sort("at")
    river = river.select("at", pl.col("level").cast(pl.Float64), held=pl.col("level").cast(pl.Float64).rolling_min_by("at", f"{HOURS}h"))
    return table.join_asof(river, on="at", strategy="nearest", tolerance="3h").drop_nulls("level")


def picture(url: str, token: str, size: tuple, frame: rasterio.Affine) -> np.ndarray:
    """One pass in dB on the grid of the terrain; empty where it did not pass."""
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_USERAGENT="river-map-build/1.0", GDAL_HTTP_MAX_RETRY=4, GDAL_HTTP_RETRY_DELAY=1), rasterio.open(f"/vsicurl/{url}?{token}") as source:
        window = from_bounds(*transform_bounds("EPSG:4326", source.crs, *array_bounds(*size, frame)), source.transform).round_offsets().round_lengths()
        raw = source.read(1, window=window, boundless=True, fill_value=0).astype("float32")
        raw[raw <= 0] = np.nan
        out = np.full(size, np.nan, "float32")
        reproject(raw, out, src_transform=source.window_transform(window), src_crs=source.crs, dst_transform=frame, dst_crs="EPSG:4326", resampling=Resampling.average, src_nodata=np.nan, dst_nodata=np.nan)
    empty = np.isnan(out)
    out = 10 * np.log10(np.maximum(median_filter(np.nan_to_num(out, nan=1), 3), 1e-5))
    out[empty] = np.nan
    return out


def gather(slug: str, code: str, token: str) -> str:
    table, flood = passes(slug, code), SPOTS[slug]["flood"]
    size, frame = grid_of(slug)
    whole = lambda one: np.isnan(one).mean() < 0.35
    kept, before, days = {}, {}, set()
    for at, orbit, url, level, held in table.sort("level", descending=True).iter_rows():
        if level < flood - UNDER or len(kept) == FLOODS:
            break
        if any(abs(at - other) < timedelta(days=2) for other in days):
            continue
        if orbit not in before:
            before[orbit] = []
            for (one, low) in table.filter((pl.col("orbit") == orbit) & pl.col("at").dt.month().is_between(5, 10)).sort("level").select("url", "level").head(12).iter_rows():
                if low < flood - LOW and len(before[orbit]) < DRY and whole(shot := picture(one, token, size, frame)):
                    before[orbit].append(shot)
        if before[orbit] and whole(shot := picture(url, token, size, frame)):
            days.add(at)
            kept[f"{at:%Y-%m-%d} {level:.0f} {held:.0f}"] = np.stack([shot, np.median(before[orbit], 0)]).astype("float16")
    if kept:
        SEEN.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(SEEN / f"{slug}.npz", **kept)
    return f"{slug}: {table.height} passes, kept {', '.join(kept) or 'none'}"


def scenes(slug: str) -> list[tuple[str, float, float, np.ndarray, np.ndarray]]:
    """Day, level, level held for hours, where there was water and where the radar cannot say."""
    if not (path := SEEN / f"{slug}.npz").exists():
        return []
    found = []
    for name, (shot, dry) in np.load(path).items():
        day, level, held = name.split()
        shot, dry = shot.astype("float32"), dry.astype("float32")
        empty = np.isnan(shot) | np.isnan(dry)
        shot, dry = uniform_filter(np.where(empty, 0, shot), 3), np.where(empty, 0, dry)
        wet = ((shot < WATER) | ((shot < MAYBE) & (dry - shot > FELL))) & ~empty
        always = (dry < WATER) & ~empty
        if always.any() and (shot[always] < MAYBE).mean() < CALM:
            continue
        spots, _ = label(wet)
        wet &= np.bincount(spots.ravel())[spots] > 5
        found.append((day, float(level), float(held), wet, empty | (uniform_filter(dry, 5) > TREES) | ((shot - dry > REEDS) & (dry > WATER))))
    return found


def ditches(level: np.ndarray, river: np.ndarray, cms: list[int]) -> tuple[np.ndarray, np.ndarray]:
    """Water that stands away from the river got there by some way that the terrain is too coarse to show: the lowest one is opened for it.
    So every flood grows out of the river, and nothing gets wet in the middle of a field by itself.
    Gives the levels, and the level of each ditch where there is one."""
    tall, wide = level.shape
    ids, rough = np.arange(tall * wide).reshape(tall, wide), 1 + (np.clip(level - cms[0] + 200, 0, 3000) / 60) ** 2
    rough[river] = 0.01
    ends = [(ids[:, :-1], ids[:, 1:], 1.0), (ids[:-1], ids[1:], 1.0), (ids[:-1, :-1], ids[1:, 1:], 1.414), (ids[:-1, 1:], ids[1:, :-1], 1.414)]
    flat = rough.ravel()
    a, b = np.concatenate([e[0].ravel() for e in ends]), np.concatenate([e[1].ravel() for e in ends])
    cost = np.concatenate([far * (flat[e.ravel()] + flat[f.ravel()]) / 2 for e, f, far in ends])
    far, back, _ = dijkstra(coo_matrix((cost, (a, b)), shape=(tall * wide, tall * wide)).tocsr(), directed=False, indices=ids[river], return_predecessors=True, min_only=True)
    far, out, way = far.reshape(tall, wide), level.copy(), np.full(level.shape, np.inf, "float32")
    for cm in cms:
        spots, many = label((out <= cm) | river, structure=np.ones((3, 3)))
        sizes, mine = np.bincount(spots.ravel()), np.zeros(many + 1, bool)
        mine[np.unique(spots[river])] = True
        mine[0] = True
        out[(~mine & (sizes <= PUDDLE))[spots]] = cm + 1
        apart = np.flatnonzero(~mine & (sizes > PUDDLE))
        for row, col in minimum_position(far, spots, apart) if len(apart) else []:
            at = ids[row, col]
            while at >= 0 and not river.flat[at] and way.flat[at] > cm:
                way.flat[at] = cm
                at = back[at]
        out = np.minimum(out, way)
    # Two pieces wide, or it would be lost when the shore is made smooth.
    way = minimum_filter(way, size=2)
    return np.minimum(out, way), way


def learn(level: np.ndarray, seen: list, town: np.ndarray, known: float | None = None) -> np.ndarray:
    """Land seen under water gets wet at that level at the latest; land seen dry does not get wet before it. `known` is a flood so great and so
    well checked that from it on the terrain is right as it is."""
    if not seen:
        return level
    new = level.copy()
    _, _, top, wide, dark = max(seen, key=lambda s: s[2])
    see = ~dark & ~town
    # How much later than the terrain says the water covered as much land as was seen.
    order = np.sort(level[see])
    late = float(np.clip(top - order[min(len(order) - 1, int((binary_closing(wide, iterations=GAPS) & see).sum()))], 0, LATE))
    end = max(top + 50, known) if known else top + FADE
    for _, _, cm, wet, dark in sorted(seen, key=lambda s: s[2]):
        dry = ~binary_closing(wet, iterations=GAPS) & ~dark & ~town
        new = np.where(dry & (level <= cm), np.maximum(new, np.maximum(cm + 5, level + late)), new)
    above = see & (level > top)
    new = np.where(above, level + late * np.clip(1 - (level - top) / (end - top), 0, 1), new)
    if known:
        new = np.where(level <= known, np.minimum(new, max(known, top + 5)), new)
    for _, cm, _, wet, dark in sorted(seen, key=lambda s: -s[1]):
        # A dam on the hills is dark to the radar too, and no river got there.
        new = np.where(binary_opening(binary_closing(wet, iterations=2)) & ~dark & ~town & (new > cm) & (level < cm + HILL), cm, new)
    return new


def main(what: str, only: list[str]) -> None:
    if what == "gather":
        token = ask(TOKEN)["token"]
        with ThreadPoolExecutor(16) as pool:
            for line in pool.map(lambda one: gather(*one, token), [(p.slug, code) for code, p in STATE.items() if p.slug in SPOTS and (not only or p.slug in only)]):
                print(line, flush=True)
        return
    from pipeline.plain import exam_radar  # it draws with the correction of this file

    with ProcessPoolExecutor(8, mp_context=get_context("spawn")) as pool:
        table = pl.DataFrame([row for rows in pool.map(exam_radar, [s for s in SPOTS if (not only or s in only) and (SEEN / f"{s}.npz").exists()]) for row in rows])
    table.write_csv("reports/metrics/radar.csv")
    short = table.group_by("place", maintain_order=True).agg(pl.col("days").first(), pl.col("alike_before", "alike", "times_before", "times").mean().round(2))
    print("\n".join(" ".join(f"{v!s:>14}" for v in row) for row in [short.columns, *short.rows()]))
    print(table.select(pl.col("alike_before", "alike", "times_before", "times").mean().round(3)).row(0), table.select(pl.col("times_before", "times").median()).row(0))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
