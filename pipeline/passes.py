"""What the radar saw the last time it passed over each place: the real water, through the clouds, beside the water that the map draws.

Sentinel-1 (Copernicus, free, no key) passes over each place every 6 to 12 days and its images are out a few hours later. `look` runs after the
live runs: one question tells if there is a new pass, and only then it is downloaded. The water of the flood is what is water now and was not
in the passes of the weeks before with the river low: so the river, the dams and the rice fields that are full on purpose do not count.
The radar does not see water between houses or under trees, and on a day of wind it sees nothing: every row says how much of the ground it could judge.
`pack` keeps what this needs to know of each place, made from the terrain: run it again when the drawn water changes.
Run: python -m pipeline.passes pack <folder> | look <folder>
"""
import json
from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path

import numpy as np
import rasterio
import shapely
from rasterio import features
from scipy.ndimage import binary_dilation, gaussian_filter, label, uniform_filter
from shapely.geometry import mapping, shape

from pipeline import radar
from pipeline.around import SPOTS, box_of
from pipeline.shapes import METRE, packed, smooth

STATE = (-57.8, -33.9, -49.5, -26.9)
SPAN, KEPT = 75, 120  # days of passes that are asked for; days that a pass is kept
USUAL = 4  # passes with the river low that say which water is always there
SPECK = 12  # pieces of ground of thirty metres: less water than this by itself is noise
CELL = 0.0309 * 0.0269  # square kilometres
RIO = timedelta(hours=3)


def pack(slug: str, folder: Path) -> str:
    """The level at which each piece of ground gets wet, as the map draws it, and where the radar is blind: houses and woods."""
    from pipeline.plain import ALL, CLOSE, WHOLE, buildings, cells, levels, reached, share_out

    built = shapely.centroid(buildings(slug))
    level, river, frame, plain = reached(slug, built)
    at, count = cells(built, frame, level.shape), np.zeros(level.shape, "float32")
    np.add.at(count, at, 1)
    town = binary_dilation(gaussian_filter(count, 5) * 2 * np.pi * 25 > CLOSE, ALL, 4)
    trees = np.load(path)["trees"] > 0 if (path := radar.PHOTOS / f"{slug}.npz").exists() and "trees" in np.load(path) else np.zeros(level.shape, bool)
    top = levels(slug)[-1]
    small = lambda one: ((np.clip(one, SPOTS[slug]["flood"] - 600, top + 4) / 4).round() * 4).astype("int16")  # what never floods is all the same
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(folder / f"{slug}.npz", level=small(level), plain=small(plain), river=river, town=town, trees=trees, core=share_out(slug, level.shape, frame) <= WHOLE, frame=np.array(frame[:6]), top=top)
    return f"{slug}: {level.shape}, {(folder / f'{slug}.npz').stat().st_size // 1000} kB"


def found(since: datetime) -> list[tuple[datetime, int, tuple, str]]:
    """Every pass over the state, in the hours of Rio Grande do Sul: when, on which orbit, over what, and where the image is."""
    ask = {"collections": ["sentinel-1-rtc"], "bbox": STATE, "datetime": f"{since:%Y-%m-%dT%H:%M:%SZ}/..", "limit": 1000}
    return sorted((datetime.fromisoformat(one["properties"]["datetime"]).replace(tzinfo=None) - RIO, one["properties"]["sat:relative_orbit"], tuple(one["bbox"]), one["assets"]["vv"]["href"])
                  for one in radar.ask(radar.SEARCH, ask)["features"] if "vv" in one["assets"])


def over(slug: str, passes: list) -> list[tuple[datetime, int, str]]:
    """The ones that cover the whole place. Two images of one pass are cut a minute apart: one is enough."""
    w, s, e, n = box_of(slug)
    whole = [(at, orbit, url) for at, orbit, box, url in passes if box[0] < w and box[1] < s and box[2] > e and box[3] > n]
    return [one for i, one in enumerate(whole) if not i or one[0] - whole[i - 1][0] > timedelta(minutes=10)]


def coming(mine: list[tuple[datetime, int, str]], now: datetime) -> datetime | None:
    """The satellite comes back over the same ground on a fixed number of days."""
    ahead = []
    for orbit in {one[1] for one in mine}:
        days = [at for at, other, _ in mine if other == orbit]
        if len(days) > 1:
            step = min(b - a for a, b in pairwise(days))
            ahead.append(days[-1] + step * max(1, int(np.ceil((now - days[-1]) / step))))
    return min(ahead, default=None)


def judge(place: dict[str, np.ndarray], shot: np.ndarray, before: list[np.ndarray], cm: float | None) -> dict:
    """The water of the flood in one pass, and how much of it the map draws at the level that the river had at that hour."""
    dry = np.nanmedian(np.stack(before), 0)
    empty = np.isnan(shot) | np.isnan(dry)
    shot, dry = uniform_filter(np.where(empty, 0, shot), 3), uniform_filter(np.where(empty, 0, dry), 3)
    always = ((dry < radar.WATER) | place["river"]) & ~empty
    blind = empty | place["town"] | place["trees"] | (uniform_filter(dry, 5) > radar.TREES)
    out = {"wind": bool((shot[(dry < radar.WATER) & ~empty] < radar.MAYBE).mean() < radar.CALM) if (dry < radar.WATER).sum() > 50 else False}
    wet = ((shot < radar.WATER) | ((shot < radar.MAYBE) & (dry - shot > radar.FELL))) & ~empty
    # Only where a flood of the river can get to: a full field on a hill is not one.
    low = (np.minimum(place["level"], place["plain"]) <= int(place["top"])) | place["river"]
    wet &= low
    spots, _ = label(wet | place["river"], structure=np.ones((3, 3)))
    wet &= (np.bincount(spots.ravel()) > SPECK)[spots]
    new, see = wet & ~always, ~blind & ~always & low & place["core"]
    out |= {"km2": round(float((new & place["core"]).sum() * CELL), 1), "sees": round(float(see.sum() / max(1, (low & ~always & place["core"]).sum())), 2), "wet": wet}
    if cm is not None:
        joined = lambda one: (np.isin(spots := label(one | place["river"], structure=np.ones((3, 3)))[0], np.unique(spots[place["river"]])) & (one | place["river"]))
        drawn = joined((place["level"] <= cm) | (place["plain"] <= cm)) & ((place["level"] <= cm) | place["river"])
        a, b = drawn & see, new & see
        out |= {"drawn": round(float(a.sum() * CELL), 1), "real": round(float(b.sum() * CELL), 1), "both": round(float((a & b).sum() * CELL), 1)}
    return out


def outline(wet: np.ndarray, frame: rasterio.Affine) -> str:
    """The water as a shape for the map, packed like the other files of it."""
    water = shapely.union_all([shape(g) for g, _ in features.shapes(wet.astype("uint8"), mask=wet, transform=frame)] or [shapely.Polygon()])
    water = shapely.set_precision(shapely.simplify(smooth(water, 14 * METRE), 8 * METRE), 1e-5) if not water.is_empty else water
    rows = [] if water.is_empty else [[{"l": "seen"}, water.geom_type, packed(mapping(water), 1e-5)]]
    return json.dumps({"grid": 5, "packed": rows}, separators=(",", ":"))
