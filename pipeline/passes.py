"""What the radar saw the last time it passed over each place: the real water, through the clouds, beside the water that the map draws.

Sentinel-1 (Copernicus, free, no key) passes over each place every 6 to 12 days and its images are out a few hours later. `look` runs after the
live runs: one question tells if there is a new pass, and only then it is downloaded. The water of the flood is what is water now and was not
in the passes of the weeks before with the river low: so the river, the dams and the rice fields that are full on purpose do not count.
The radar does not see water between houses or under trees, and on a day of wind it sees nothing: every row says how much of the ground it could judge.
`pack` keeps what this needs to know of each place, made from the terrain: run it again when the drawn water changes.
Run: python -m pipeline.passes pack <folder> | look <folder> [a place ...]
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import psycopg
import rasterio
import shapely
from rasterio import features
from scipy.ndimage import binary_dilation, gaussian_filter, label, uniform_filter
from shapely.geometry import mapping, shape

from pipeline import radar
from pipeline.around import SPOTS, box_of
from pipeline.shapes import METRE, packed, smooth
from pipeline.store import TABLES, address

STATE = (-57.8, -33.9, -49.5, -26.9)
SPAN, KEPT = 75, 120  # days of passes that are asked for; days that a pass is kept
USUAL = 4  # passes with the river low that say which water is always there
SPECK = 12  # pieces of ground of thirty metres: less water than this by itself is noise
CELL = 0.0309 * 0.0269  # square kilometres
NEAR, WHOLE = timedelta(hours=3), 0.65  # from a reading to the pass; share of the place that a pass has to cover
ALL = np.ones((3, 3))
EDGE = 12  # pieces of ground
SMOOTH = -17  # dB of open water on a calm day
OFF = 150  # centimetres that the drawn water may be wrong by: higher ground gets wet from the rain or for the rice, unless its water touches the river
RIO = timedelta(hours=3)


def pack(slug: str, folder: Path) -> str:
    """The level at which each piece of ground gets wet, as the map draws it, and where the radar is blind: houses and woods."""
    from pipeline.plain import CLOSE, buildings, cells, levels, reached, share_out
    from pipeline.plain import WHOLE as CORE

    built = shapely.centroid(buildings(slug))
    level, river, frame, plain = reached(slug, built)
    at, count = cells(built, frame, level.shape), np.zeros(level.shape, "float32")
    np.add.at(count, at, 1)
    town = binary_dilation(gaussian_filter(count, 5) * 2 * np.pi * 25 > CLOSE, ALL, 4)
    # From the photos of pipeline/photo.py: woods, and the dams and fields that are full with the river low.
    trees = sum((one[name] > 0 for name in ("trees", "full") if name in one), np.zeros(level.shape, bool)) > 0 if (path := radar.PHOTOS / f"{slug}.npz").exists() and (one := np.load(path)) else np.zeros(level.shape, bool)
    top = levels(slug)[-1]
    small = lambda one: ((np.clip(one, SPOTS[slug]["flood"] - 600, top + 4) / 4).round() * 4).astype("int16")  # what never floods is all the same
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(folder / f"{slug}.npz", level=small(level), plain=small(plain), river=river, town=town, trees=trees, core=share_out(slug, level.shape, frame) <= CORE, frame=np.array(frame[:6]), top=top, box=np.array(box_of(slug)), flood=SPOTS[slug]["flood"])
    return f"{slug}: {level.shape}, {(folder / f'{slug}.npz').stat().st_size // 1000} kB"


def found(since: datetime) -> list[tuple[datetime, int, shapely.Geometry, str]]:
    """Every pass over the state, in the hours of Rio Grande do Sul: when, on which orbit, over what, and where the image is."""
    ask = {"collections": ["sentinel-1-rtc"], "bbox": STATE, "datetime": f"{since:%Y-%m-%dT%H:%M:%SZ}/..", "limit": 1000}
    every = ((datetime.fromisoformat(one["properties"]["datetime"]).replace(tzinfo=None) - RIO, one["properties"]["sat:relative_orbit"], shape(one["geometry"]), one["assets"]["vv"]["href"])
                  for one in radar.ask(radar.SEARCH, ask)["features"] if "vv" in one["assets"])
    return sorted(every, key=lambda one: one[0])


def over(box: tuple, passes: list) -> list[tuple[datetime, int, tuple[str, ...], float]]:
    """The passes over a place, and the share of it that each one covers. The images of one pass are cut every half a minute of flight, and a town may be on the cut."""
    town, out = shapely.box(*box), []
    for at, orbit, ground, url in passes:
        if ground.intersects(town):
            if out and out[-1][1] == orbit and at - out[-1][0] < timedelta(minutes=10):
                out[-1] = (*out[-1][:2], (*out[-1][2], url), out[-1][3].union(ground))
            else:
                out.append((at, orbit, (url,), ground))
    return [(at, orbit, urls, ground.intersection(town).area / town.area) for at, orbit, urls, ground in out]


def whole(mine: list) -> list:
    """The passes that show enough of the place to say something of it."""
    return [one for one in mine if one[3] >= WHOLE]


def picture(urls: tuple[str, ...], token: str, size: tuple, frame: rasterio.Affine) -> np.ndarray:
    """One pass over a place. The images fade to black at their edge, which looks like water: that strip is left out."""
    out = np.full(size, np.nan, "float32")
    for url in urls:
        one = radar.picture(url, token, size, frame)
        out = np.where(np.isnan(out) & ~binary_dilation(np.isnan(one), ALL, EDGE), one, out)
    return out


def coming(mine: list[tuple], now: datetime) -> datetime | None:
    """The satellite comes back over the same ground on a fixed number of days."""
    ahead = []
    for orbit in {one[1] for one in mine}:
        days = [at for at, other, *_ in mine if other == orbit]
        if len(days) > 1:
            step = min(b - a for a, b in pairwise(days))
            ahead.append(days[-1] + step * max(1, int(np.ceil((now - days[-1]) / step))))
    return min(ahead, default=None)


def judge(place: dict[str, np.ndarray], shot: np.ndarray, before: list[np.ndarray], cm: float | None) -> tuple[dict, np.ndarray]:
    """The water of the flood in one pass, and how much of it the map draws at the level that the river had at that hour."""
    dry, last = np.nanmedian(np.stack(before), 0), before[-1]
    empty = np.isnan(shot) | np.isnan(dry)
    even = lambda one: uniform_filter(np.where(empty | np.isnan(one), 0, one), 3)
    shot, dry, last = even(shot), even(dry), even(last)
    # A field may have been filled for the rice since the first of them: the last one with the river low counts by itself.
    river, always = place["river"], ((dry < radar.WATER) | (last < radar.WATER)) & ~empty
    # Only where a flood of the river can get to: a full field on a hill is not one.
    low = (np.minimum(place["level"], place["plain"]) <= int(place["top"])) & ~river & ~always & place["core"]
    see = low & ~(empty | place["town"] | place["trees"] | (uniform_filter(dry, 5) > radar.TREES))
    sees = round(float(see.sum() / max(1, low.sum())), 2)
    # A field of rice that was a sheet of water a month ago is green by now, and that is not wind: only the river and the smoothest water tell.
    smooth_ones = always & (dry < radar.WATER) & river, (dry < SMOOTH) & (last < SMOOTH) & ~empty
    if any(one.sum() > 50 and (shot[one] < radar.MAYBE).mean() < radar.CALM for one in smooth_ones):
        return {"wind": True, "sees": sees, "km2": None, "drawn": None, "shared": None, "apart": None}, np.zeros_like(river)
    wet = ((shot < radar.WATER) | ((shot < radar.MAYBE) & (dry - shot > radar.FELL))) & ~empty
    spots, _ = label(wet | river, structure=ALL)
    wet &= (np.bincount(spots.ravel()) > SPECK)[spots] & see
    ours = np.isin(spots, np.unique(spots[river]))
    if cm is not None:
        ours |= np.minimum(place["level"], place["plain"]) <= cm + OFF
    apart, wet = wet & ~ours, wet & ours
    area = lambda one: round(float(one.sum() * CELL), 1)
    if cm is None:
        return {"wind": False, "sees": sees, "km2": area(wet), "drawn": None, "shared": None, "apart": area(apart)}, wet
    way = label((place["level"] <= cm) | (place["plain"] <= cm) | river, structure=ALL)[0]
    drawn = np.isin(way, np.unique(way[river])) & (place["level"] <= cm) & see
    return {"wind": False, "sees": sees, "km2": area(wet), "drawn": area(drawn), "shared": area(wet & drawn), "apart": area(apart)}, wet


def outline(wet: np.ndarray, frame: rasterio.Affine) -> str:
    """The water as a shape for the map, packed like the other files of it."""
    water = shapely.union_all([shape(g) for g, _ in features.shapes(wet.astype("uint8"), mask=wet, transform=frame)] or [shapely.Polygon()])
    water = shapely.set_precision(shapely.simplify(smooth(water, 14 * METRE), 8 * METRE), 1e-5) if not water.is_empty else water
    rows = [] if water.is_empty else [[{"l": "seen"}, water.geom_type, packed(mapping(water), 1e-5)]]
    return json.dumps({"grid": 5, "packed": rows}, separators=(",", ":"))


def look(folder: Path, link: psycopg.Connection, only: list[str]) -> None:
    """Judges what passed since the last time, for each place, and puts it in the database."""
    now = datetime.now(UTC).replace(tzinfo=None) - RIO
    link.execute(f"create table if not exists passes ({TABLES['passes']})")
    link.commit()
    places = {path.stem: dict(np.load(path)) for path in sorted(folder.glob("*.npz")) if not only or path.stem in only}
    kept, passes = dict(link.execute("select slug, max(at) from passes group by slug").fetchall()), found(now - timedelta(days=SPAN))
    gauge, levels = dict(link.execute("select slug, gauge from places").fetchall()), {}
    for code, at, cm in link.execute("select code, at, cm from readings where cm is not null and code = any(%s)", (list(gauge.values()),)):
        levels.setdefault(code, []).append((at, cm))

    def level(slug: str, at: datetime) -> float | None:
        near = min(((abs(one - at), cm) for one, cm in levels.get(gauge[slug], [])), default=None)
        return near[1] if near and near[0] <= NEAR else None

    def one(slug: str) -> list[tuple]:
        place, rows = places[slug], []
        mine, flood, frame = over(place["box"], passes), float(place["flood"]), rasterio.Affine(*place["frame"])
        for at, orbit, urls, _ in [p for p in whole(mine) if slug not in kept or p[0] > kept[slug] + timedelta(minutes=10)][-2 if slug in kept else -1:]:
            before = [older for day, other, older, _ in mine if other == orbit and day < at - timedelta(days=1) and not ((cm := level(slug, day)) and cm > flood - radar.LOW)][-USUAL:]
            if len(before) < 2:
                continue
            shot, *others = [picture(one, token, place["level"].shape, frame) for one in (urls, *before)]
            told, wet = judge(place, shot, others, level(slug, at))
            rows.append((slug, at.replace(microsecond=0), level(slug, at), *(told[k] for k in ("km2", "drawn", "shared", "apart", "sees", "wind")), outline(wet, frame)))
        return rows

    due = [s for s, place in places.items() if (mine := whole(over(place["box"], passes))) and (s not in kept or mine[-1][0] > kept[s] + timedelta(minutes=10))]
    token = radar.ask(radar.TOKEN)["token"] if due else ""
    with ThreadPoolExecutor(6) as pool:
        # One place that fails is asked again in the next run, and does not take the others with it.
        for slug, job in [(s, pool.submit(one, s)) for s in due]:
            try:
                rows = job.result()
            except (OSError, rasterio.errors.RasterioError) as wrong:
                print(f"{slug}: {type(wrong).__name__}")
                continue
            for row in rows:
                link.execute(f"insert into passes (slug, at, cm, km2, drawn, shared, apart, sees, wind, shape) values ({', '.join(['%s'] * 10)}) on conflict (slug, at) do nothing", row)
                print(*row[:-1], f"{len(row[-1]) // 1000} kB", flush=True)
            link.commit()
    for slug, place in places.items():
        link.execute("update passes set next = %s where slug = %s and at = (select max(at) from passes where slug = %s)", (coming(whole(over(place["box"], passes)), now), slug, slug))
    link.execute("delete from passes where at < %s", (now - timedelta(days=KEPT),))
    link.commit()
    print(f"{len(passes)} images in {SPAN} days, {len(due)} places with a new one")


def main(what: str, folder: Path, only: list[str]) -> None:
    if what == "pack":
        with ProcessPoolExecutor(6, mp_context=get_context("spawn")) as pool:
            for job in [pool.submit(pack, s, folder) for s in SPOTS if not only or s in only]:
                print(job.result(), flush=True)
        return
    with psycopg.connect(address(), connect_timeout=30) as link:
        look(folder, link, only)


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]), sys.argv[3:])
