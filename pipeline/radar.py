"""What the radar saw: real floods of each place, photographed through the clouds, against the water that the terrain alone would draw.

The terrain fills a flat plain like a bath. Sentinel-1 (Copernicus, free, no key) passes over the state every few days, day or night, and open
water is dark to it. `gather` keeps the passes made with the river near or over its flood level, on the grid of the terrain. `learn` corrects
the level at which each piece of ground gets wet, with them and with the photos of pipeline/photo.py. The radar does not see water between houses or under trees: there the terrain decides, so
the count of homes in town never falls because of it. `exam` judges each flood with a correction that never saw it: reports/metrics/radar.csv.
Run: python -m pipeline.radar gather | exam [a place ...], and then pipeline.plain and pipeline.depth.
"""
import json
import sys
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, datetime, timedelta
from multiprocessing import get_context

import numpy as np
import polars as pl
import psycopg
import rasterio
from rasterio.transform import array_bounds
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import from_bounds
from scipy.ndimage import (
    binary_dilation,
    gaussian_filter,
    label,
    map_coordinates,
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

SEEN, PHOTOS = ROOT / "radar", ROOT / "photo"
SEARCH = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
TOKEN = "https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel-1-rtc"
WATER, MAYBE, FELL = -14.5, -12, 4  # dB: open water; water if it also got this much darker than on dry days
TREES, REEDS = -7.5, 3  # dB: woods and houses, where the radar is blind; brighter than on dry days is water among plants
UNDER, LOW, FLOODS, DRY = 60, 200, 4, 3  # cm under the flood level that still count; cm under it that a dry day needs; pictures of each
SPAN, USUAL = 75, 4  # days before a flood, and passes in them with the river low, that say which fields were already full: in summer the rice is a sheet of water
CALM = 0.6  # share of the water of dry days that has to look like water: on a day of wind the radar sees waves and not a river
HOURS = 12  # a field seen dry while the river climbs may still get wet: only the level held for these hours counts for dry land
STEPS = ((12, 25, 0.02), (2, 50, 0.2))  # how far around it looks, in pieces of ground of thirty metres; cm between moves; how much a move costs
APART, ENOUGH = 15, 2  # days between two floods; floods that are needed to correct the terrain
FAR, MISS = 300, 1.5  # cm that the level can move at most; how much worse it is to miss water than to draw it on dry land
LOOKS, OVER = 3, 25  # floods in which a piece of ground was seen dry, and never wet, to believe it; cm over the highest of them from where it may get wet
PUDDLE = 30  # pieces of ground of thirty metres: less water than this, apart from the river, is not drawn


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


def record(code: str) -> pl.DataFrame:
    """Every level of a gauge. The file of the past is only made again before a training: the days after it come from the database of the dashboard."""
    from pipeline.store import address

    past = pl.read_parquet("data/hourly.parquet", columns=["code", "at", "level"]).filter(pl.col("code").cast(pl.String) == code).select("at", pl.col("level").cast(pl.Float64)).drop_nulls().sort("at")
    with psycopg.connect(address(), connect_timeout=30) as link:
        rows = link.execute("select at, cm from readings where code = %s and cm is not null and at > %s order by at", (code, past["at"].max() or datetime(2000, 1, 1))).fetchall()
    return pl.concat([past, pl.DataFrame(rows, schema=past.schema, orient="row")]).sort("at")


def passes(slug: str, code: str) -> pl.DataFrame:
    """Every pass over the place at an hour whose level we know."""
    river = record(code)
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
    river = river.with_columns(held=pl.col("level").rolling_min_by("at", f"{HOURS}h"))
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


def lately(table: pl.DataFrame, at: datetime, orbit: int, flood: float, look: Callable[[str], np.ndarray]) -> np.ndarray | None:
    """How each piece of ground looked in the weeks before a flood, with the river low, at its wettest: the usual of those passes or the last one."""
    low = table.filter((pl.col("orbit") == orbit) & pl.col("at").is_between(at - timedelta(days=SPAN), at - timedelta(days=1)) & (pl.col("level") < flood - LOW)).sort("at").tail(USUAL)
    shots = [look(url) for url in low["url"]]
    return np.fmin(np.nanmedian(shots, 0), shots[-1]) if shots else None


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
            late = lately(table, at, orbit, flood, lambda one: picture(one, token, size, frame))
            kept[f"{at:%Y-%m-%d} {level:.0f} {held:.0f}"] = np.stack([shot, np.median(before[orbit], 0), *([] if late is None else [late])]).astype("float16")
    if kept:
        SEEN.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(SEEN / f"{slug}.npz", **kept)
    return f"{slug}: {table.height} passes, kept {', '.join(kept) or 'none'}"


def scenes(slug: str) -> list[tuple[str, float, float, np.ndarray, np.ndarray]]:
    """Day, level, level held for hours, where there was water and where that day cannot say: the passes of the radar and the photos of
    pipeline/photo.py. Trees hide the water from both, and a dam or a rice field that is full with the river low says nothing about it."""
    shots = dict(np.load(path)) if (path := PHOTOS / f"{slug}.npz").exists() else {}
    trees, full = shots.pop("trees", False), shots.pop("full", False)
    found = [(name.split()[0], *map(float, name.split()[1:]), shot == 1, shot == 2) for name, shot in shots.items()]
    if not (path := SEEN / f"{slug}.npz").exists():
        return found
    for name, (shot, dry, *late) in np.load(path).items():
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
        soaked = uniform_filter(np.nan_to_num(late[0].astype("float32")), 3) < WATER if late else False
        found.append((day, float(level), float(held), wet, empty | (uniform_filter(dry, 5) > TREES) | ((shot - dry > REEDS) & (dry > WATER)) | trees | (wet & (full | soaked))))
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


def floods(days: Iterable[str]) -> int:
    """How many different floods: two pictures of the same fortnight are of one."""
    days = sorted(date.fromisoformat(day) for day in days)
    return sum(i == 0 or (day - days[i - 1]).days > APART for i, day in enumerate(days))


def learn(level: np.ndarray, seen: list, town: np.ndarray, known: float | None = None) -> np.ndarray:
    """The level at which each piece of ground gets wet, moved to where it errs the least against everything that was seen: first by the
    region, as a slope that the coarse terrain got wrong, and then by the spot. One flood alone does not decide, and a flood that nobody saw
    is drawn better this way than by copying the ones that were: tried with each flood left out. `known` is a flood so great and so well
    checked that from it on the terrain is right as it is: over the highest flood seen the correction goes away until there."""
    bare = level
    for reach, moves, pull in STEPS if floods(one[0] for one in seen) >= ENOUGH else ():
        level = np.where(town, level, level + shift(level, seen, town, reach, np.arange(-FAR, FAR + 1, moves), pull))
    if level is not bare:
        level = np.where(town, level, np.maximum(level, spared(seen)))
    if known and level is not bare:
        top = max(one[1] for one in seen)
        level = bare + (level - bare) * np.clip((known - bare) / max(known - top, 1), 0, 1)
        level = np.where(bare <= known, np.minimum(level, known), level)
    return level


def spared(seen: list) -> np.ndarray:
    """The level until which each piece of ground is known to stay dry: seen dry in several floods, and never wet, not even beside it.
    On a plain the water stands in patches, and the corrections by region are too wide to go around them."""
    size = seen[0][3].shape
    times, top, wet, last = np.zeros(size, "int16"), np.full(size, -np.inf, "float32"), np.zeros(size, bool), None
    for day, _, held, water, dark in sorted(seen, key=lambda one: one[0]):
        dry = ~dark & ~water
        if last is None or (date.fromisoformat(day) - date.fromisoformat(last)).days > APART:
            new = np.ones(size, bool)
        times += dry & new
        new, last = new & ~dry, day
        top = np.where(dry, np.maximum(top, held), top)
        wet |= binary_dilation(water & ~dark, np.ones((3, 3)))
    return np.where((times >= LOOKS) & ~wet, top + OVER, -np.inf)


def shift(level: np.ndarray, seen: list, town: np.ndarray, reach: int, moves: np.ndarray, pull: float) -> np.ndarray:
    """How many cm to add to the level around each piece of ground. For each move it counts, in small blocks, the water that would be missed
    and the dry land that would be drawn wet, and weighs them with the blocks around."""
    side = max(2, reach // 2)
    size, many = tuple(-(-n // side) for n in level.shape), len(moves)
    block = np.add.outer(np.arange(level.shape[0]) // side * size[1], np.arange(level.shape[1]) // side)
    missed, extra, looks = np.zeros((*size, many + 1)), np.zeros((*size, many + 1)), np.zeros(size)
    for _, cm, held, wet, dark in seen:
        see = ~dark & ~town
        looks += np.bincount(block[see], minlength=looks.size).reshape(size)
        for total, cells, height in ((missed, see & wet, cm), (extra, see & ~wet, held)):
            total += np.bincount(block[cells] * (many + 1) + np.searchsorted(moves, height - level[cells], side="right"), minlength=total.size).reshape(total.shape)
    around = lambda one: gaussian_filter(one, (reach / side, reach / side, 0)[: one.ndim], truncate=3)
    wrong = around(np.cumsum(missed, 2)[..., :many] * MISS + extra.sum(2, keepdims=True) - np.cumsum(extra, 2)[..., :many])
    wrong += np.abs(moves) / 100 * pull * np.maximum(around(looks), 0.2 * side**2)[..., None]
    best = gaussian_filter(moves[wrong.argmin(2)].astype("float32"), reach / side / 2)
    at = [np.clip((np.arange(n) + 0.5) / side - 0.5, 0, most - 1) for n, most in zip(level.shape, size, strict=True)]
    return map_coordinates(best, np.meshgrid(*at, indexing="ij"), order=1)


def main(what: str, only: list[str]) -> None:
    if what == "gather":
        token = ask(TOKEN)["token"]
        with ThreadPoolExecutor(16) as pool:
            for line in pool.map(lambda one: gather(*one, token), [(p.slug, code) for code, p in STATE.items() if p.slug in SPOTS and (not only or p.slug in only)]):
                print(line, flush=True)
        return
    from pipeline.plain import exam_radar  # it draws with the correction of this file

    with ProcessPoolExecutor(6, mp_context=get_context("spawn")) as pool:
        table = pl.DataFrame([row for rows in pool.map(exam_radar, [s for s in SPOTS if (not only or s in only) and scenes(s)]) for row in rows])
    table.write_csv("reports/metrics/radar.csv")
    short = table.group_by("place", maintain_order=True).agg(pl.col("days").first(), pl.col("alike_before", "alike", "got_before", "got", "times_before", "times").mean().round(2))
    print("\n".join(" ".join(f"{v!s:>14}" for v in row) for row in [short.columns, *short.rows()]))
    print(table.select(pl.col("alike_before", "alike", "got_before", "got").mean().round(3)).row(0), table.select(pl.col("times_before", "times").median()).row(0))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
