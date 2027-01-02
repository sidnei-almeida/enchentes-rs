"""A picture of each place from which the screen makes moving water: web/public/map/<slug>/depth.webp.

Red is the level of the river that first wets each spot, read between the outlines that are already drawn, so the water can rise without steps
and be darker where it is deeper: 0 is the river itself, 250 the last outline and more is dry. Green and blue are where the water goes there
and how fast, from the direction of the rivers (OpenStreetMap draws them downstream). A smaller grey picture, arrive.webp, says when the water
gets to each spot, from where the river comes in: along the bed first, then out over the low land. The numbers that go with them are in
web/src/lib/depth.json, and the shore at each level, drawn from the same picture, goes to web/public/map/<slug>/<level>.json. The bed has a picture of its own, bed.webp, finer than one spot, so that its banks are never steps.
Run after the outlines: python -m pipeline.depth [a place ...]
"""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import pairwise
from multiprocessing import get_context
from pathlib import Path

import contourpy
import numpy as np
import shapely
from PIL import Image
from rasterio import features
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject
from scipy.ndimage import binary_dilation, convolve1d, distance_transform_edt, gaussian_filter, label
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from shapely.geometry import shape

from pipeline.around import SPOTS, elements, water_of, wide_box_of
from pipeline.plain import buildings, reached
from pipeline.shapes import LEVELS, OUT, write
from pipeline.store import PLACES

FACTS = Path("web/src/lib/depth.json")
WIDE = 1536
SEAM = 70  # spots over which a study gives place to the terrain, before the line where the study ends
HILL = 600  # cm over the last outline: ground higher than that is all the same
UNDER = 150  # cm under the first outline from where the water leaves the bed
SPREAD = 260  # metres from the middle of the river where the water loses most of its speed


def parts(path: Path) -> list:
    return [shape(f["geometry"]) for f in json.loads(path.read_text())["features"] if f["geometry"]["type"].endswith("Polygon")]


def streams(slug: str) -> list[tuple[object, float]]:
    """The rivers with a name, the one of the gauge first; the others are slower."""
    own, _ = water_of(slug)
    known = {shapely.to_wkb(o) for o in own}
    others = [shapely.LineString([(p["lon"], p["lat"]) for p in e["geometry"]]) for e in elements(slug) if e["type"] == "way" and e.get("tags", {}).get("waterway") == "river" and len(e["geometry"]) > 1]
    return [(o, 1.0) for o in own] + [(o, 0.55) for o in others if shapely.to_wkb(o) not in known]


def arrival(red: np.ndarray, own: list, frame, inside) -> np.ndarray:
    """When the water gets to each spot, 0 to 255: quick down the bed, slower over land that floods, slowest over what stays dry."""
    small = red[: red.shape[0] // 4 * 4, : red.shape[1] // 4 * 4].reshape(red.shape[0] // 4, 4, red.shape[1] // 4, 4)
    bed, low = small.min((1, 3)) == 0, small.min((1, 3)) <= 250
    pace = np.where(bed, 1.0, np.where(low, 2.6, 7.0))
    rows, cols = pace.shape
    ids = np.arange(rows * cols).reshape(rows, cols)
    pairs = []
    for down, right, far in ((0, 1, 1), (1, 0, 1), (1, 1, 1.414), (1, -1, 1.414)):
        a = ids[: rows - down, max(0, -right) : cols - max(0, right)]
        b = ids[down:, max(0, right) : cols + min(0, right)]
        pairs.append((a.ravel(), b.ravel(), far * (pace.ravel()[a.ravel()] + pace.ravel()[b.ravel()]) / 2))
    a, b, cost = (np.concatenate(p) for p in zip(*pairs))
    graph = coo_matrix((cost, (a, b)), shape=(rows * cols, rows * cols)).tocsr()
    # Where the river comes in: the beginning of its longest stretch in the picture.
    joined = shapely.line_merge(shapely.MultiLineString(own), directed=True)
    runs = [r for line in shapely.get_parts(joined) for r in shapely.get_parts(shapely.intersection(line, inside)) if r.length > 0]
    lon, lat = max(runs, key=lambda r: r.length).coords[0]
    row, col = min(rows - 1, max(0, int((lat - frame.f) / frame.e / 4))), min(cols - 1, max(0, int((lon - frame.c) / frame.a / 4)))
    when = dijkstra(graph, directed=False, indices=ids[row, col]).reshape(rows, cols)
    when = gaussian_filter(when, 1.5)
    return np.clip((when - when.min()) / (np.percentile(when[low], 99) - when.min()), 0, 1) * 255


def place(slug: str, source: str, levels: list[int], lower: list[int]) -> tuple[str, dict]:
    """`lower` has the outlines under the flood level, where the terrain and the satellites say which land is the first to get wet.
    A study has none: there the picture only goes from the bed to its first outline, and the screen does not stop on the way."""
    spot = SPOTS[slug]
    box = wide_box_of(slug)
    metres = (box[2] - box[0]) * 111_320 * np.cos(np.radians(spot["lat"])) / WIDE
    size = round((box[3] - box[1]) * 110_900 / metres), WIDE
    frame = from_bounds(*box, size[1], size[0])
    inside = shapely.box(*box)
    paint = lambda shapes: features.rasterize(shapes, out_shape=size, transform=frame) > 0 if shapes else np.zeros(size, bool)
    bed = paint([b for b in parts(OUT / "beds.json") if b.intersects(inside)])
    lines = streams(slug)
    bed |= paint([shapely.buffer(one, 0.00012) for one, weight in lines if weight == 1])
    fine = from_bounds(*box, size[1] * 4, size[0] * 4)
    banks = features.rasterize([b for b in parts(OUT / "beds.json") if b.intersects(inside)] + [shapely.buffer(one, 0.00012) for one, weight in lines if weight == 1], out_shape=(size[0] * 4, size[1] * 4), transform=fine)
    banks = gaussian_filter(banks.reshape(size[0], 4, size[1], 4).mean((1, 3)).astype("float32"), 0.6)
    base, top = levels[0] - UNDER, levels[-1]
    level, below, low = np.full(size, np.nan, "float32"), bed, base
    for cm in lower + levels:
        wet = paint(parts(LEVELS / source / f"{cm}.json")) | below
        ring = wet & ~below
        if ring.any():
            near, far = distance_transform_edt(~below), distance_transform_edt(wet)
            level[ring] = low + (cm - low) * (near / (near + far))[ring]
        below, low = wet, cm
    if slug in PLACES:
        level, below = further(slug, level, below, bed, levels, size, frame)
    # Dry ground goes on rising from the last shore, so that the edge of the water is never a step.
    away = distance_transform_edt(~below)
    level[bed] = base
    level = np.where(below, level, 0)
    level = np.where(below, level, top + np.minimum(away * (top - base) / 90, (top - base) * 0.02))
    # Flat land leaves crumbs along the shore: smoothed out, always towards more water and never less.
    level = np.where(bed, base, np.minimum(gaussian_filter(level, 0.9), gaussian_filter(level, 2.4)))
    red = np.where(bed & (gaussian_filter(bed.astype("float32"), 0.7) > 0.6), 0, np.clip(1 + (level - base) / (top - base) * 249, 1, 255))
    # The way of the water: that of the nearest stretch of river, smoothed over the bends.
    east, north, weight = np.zeros(size, "float32"), np.zeros(size, "float32"), np.zeros(size, "float32")
    for one, strong in lines:
        steps = np.arange(0, one.length, 0.00012)
        if len(steps) < 2:
            continue
        spots = shapely.get_coordinates(shapely.line_interpolate_point(one, steps))
        way = np.gradient(spots, axis=0) * (0.875, 1)
        way /= np.maximum(np.hypot(*way.T), 1e-12)[:, None]
        col, row = ((spots[:, 0] - frame.c) / frame.a).astype(int), ((spots[:, 1] - frame.f) / frame.e).astype(int)
        ok = (col >= 0) & (row >= 0) & (col < size[1]) & (row < size[0])
        np.add.at(east, (row[ok], col[ok]), way[ok, 0] * strong)
        np.add.at(north, (row[ok], col[ok]), way[ok, 1] * strong)
        np.maximum.at(weight, (row[ok], col[ok]), strong)
    if weight.any():
        far, (row, col) = distance_transform_edt(weight == 0, return_indices=True)
        east, north = gaussian_filter(east[row, col], 5), gaussian_filter(north[row, col], 5)
        length = np.maximum(np.hypot(east, north), 1e-9)
        fast = np.where(red == 0, 0.8, 0) + np.where(red == 0, 0.2, 0.62) * np.exp(-far * metres / SPREAD) * weight[row, col] + np.where(red == 0, 0, 0.12)
        fast = gaussian_filter(np.clip(fast, 0, 1), 1.2)
        east, north = east / length * fast, north / length * fast
    picture = np.stack([np.round(red), np.round(127.5 + 127 * east), np.round(127.5 + 127 * north)], axis=-1).clip(0, 255).astype("uint8")
    picture[..., 0] = np.maximum(picture[..., 0], 1)
    Image.fromarray((banks * 255).round().astype("uint8")).save(OUT / slug / "bed.webp", lossless=True, method=4)
    path = OUT / slug / "depth.webp"
    Image.fromarray(picture).save(path, lossless=True, quality=70, method=4)
    Image.fromarray(arrival(np.round(red), [one for one, weight in lines if weight == 1], frame, inside).astype("uint8")).save(OUT / slug / "arrive.webp", quality=95, method=6)
    shores(slug, picture[..., 0], frame, base, lower + levels)
    print(f"{slug}: {size[1]} x {size[0]}, {metres:.0f} m a spot, {path.stat().st_size // 1000} kB", flush=True)
    return slug, {"box": [round(v, 5) for v in box], "base": base, "top": top, "size": [size[1], size[0]], "metres": round(metres, 2)} | ({"low": lower[0]} if lower else {})


def shores(slug: str, red: np.ndarray, frame, base: int, levels: list[int]) -> None:
    """The edge of the water at each level, on the same smooth surface that the screen fills, and never along the edge of the picture."""
    for old in (OUT / slug).glob("*.json"):
        if old.stem.isdigit() and old.stem != "2024":
            old.unlink()
    soft = np.array([1, 4, 1]) / 6
    land = convolve1d(convolve1d(red.astype("float32"), soft, 0, mode="nearest"), soft, 1, mode="nearest")
    rows, cols = red.shape
    lines = contourpy.contour_generator(frame.c + (np.arange(cols) + 0.5) * frame.a, frame.f + (np.arange(rows) + 0.5) * frame.e, land, fill_type="OuterOffset")
    room = shapely.box(frame.c + cols * frame.a * 0.015, frame.f + rows * frame.e * 0.985, frame.c + cols * frame.a * 0.985, frame.f + rows * frame.e * 0.015)
    crumb = 8 * frame.a * -frame.e
    for cm in levels:
        found = [shapely.Polygon(p[o[0] : o[1]], [p[a:b] for a, b in pairwise(o[1:])]) for p, o in zip(*lines.filled(-1, 1.4 + (cm - base) / (levels[-1] - base) * 249))]
        found = [shapely.Polygon(p.exterior, [h for h in p.interiors if shapely.Polygon(h).area > crumb]) for p in found if p.area > crumb]
        whole = shapely.make_valid(shapely.simplify(shapely.intersection(shapely.make_valid(shapely.union_all(found)), room), 0.00003))
        whole = shapely.union_all([p for p in shapely.get_parts(whole) if p.geom_type == "Polygon"])
        write(OUT / slug / f"{cm}.json", [(whole, {}), (shapely.difference(whole.boundary, shapely.buffer(room.boundary, 0.00002)), {"l": "shore"})], small=True)


def further(slug: str, level: np.ndarray, below: np.ndarray, bed: np.ndarray, levels: list[int], size: tuple, frame) -> tuple[np.ndarray, np.ndarray]:
    """A study of a town ends on a straight line, and the river does not. On the last stretch before that line the drawing goes over from the
    study to the terrain, little by little, and past it the terrain alone says where the water goes, until it is back in its bed."""
    low, base, top = np.argwhere(below & ~binary_dilation(bed, iterations=8)), levels[0] - UNDER, levels[-1]
    (north, west), (south, east) = low.min(0), low.max(0)
    rows, cols = np.indices(size)
    within = np.minimum(np.minimum(rows - north, south - rows), np.minimum(cols - west, east - cols)) - 3
    trust = np.clip(within / SEAM, 0, 1)
    trust = gaussian_filter((trust * trust * (3 - 2 * trust)).astype("float32"), 6)
    trust[within <= 0] = 0
    ground, _, old, _ = reached(slug, shapely.centroid(buildings(slug)))
    raw = np.full(size, top + HILL, "float32")
    reproject(np.clip(ground, base + 1, top + HILL).astype("float32"), raw, src_transform=old, src_crs="EPSG:4326", dst_transform=frame, dst_crs="EPSG:4326", resampling=Resampling.bilinear)
    study = np.where(below, np.nan_to_num(level, nan=base), top + np.minimum(distance_transform_edt(~below) * 25, HILL))
    out = trust * study + (1 - trust) * raw
    spots, _ = label((out <= top) | bed, structure=np.ones((3, 3)))
    wet = np.isin(spots, np.unique(spots[bed])) & (out <= top)
    return np.where(wet, out, np.nan), wet | bed


def main(only: list[str]) -> None:
    drawn = json.loads(Path("web/src/lib/drawn.json").read_text())
    jobs = [(slug, d["from"], d["levels"], d.get("lower", [])) for slug, d in drawn.items() if not only or slug in only]
    with ProcessPoolExecutor(8, mp_context=get_context("spawn")) as pool:
        found = dict(pool.map(place, *zip(*jobs)))
    known = json.loads(FACTS.read_text()) if FACTS.exists() else {}
    FACTS.write_text(json.dumps(known | found, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
