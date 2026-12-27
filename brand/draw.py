"""Draws the marks of the panel from the real border of the state: brand/*.svg, the tab icon and web/src/lib/emblem.json.

name.svg and name-light.svg   the name in dots
mark.svg                      the short mark, a point between brackets
lockup.svg, lockup-light.svg  the mark and the name in one line
emblem.svg                    the state filling up with water, and the place that is watched
icon.svg                      the mark on its plate, for tabs and phones
Run: python brand/draw.py
"""
import json
import math
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import shape

HERE = Path(__file__).parent
WEB = HERE.parent / "web"
HOME = -57.75, -33.8, -49.6, -27.02  # the frame of the map when it shows the whole state: the emblem opens on the same spot
INK, RED, GROUND, SOFT, DIM = "#fbfcfe", "#ff3244", "#0b0d0f", "#a5a7a9", "#454649"
LETTERS = {
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"], "N": ["10001", "10001", "11001", "10101", "10011", "10001", "10001"], "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"], "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"], "S": ["01110", "10001", "10000", "01110", "00001", "10001", "01110"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
}


def dots(word: str, left: float, step: float, radius: float) -> tuple[str, float]:
    out = []
    for letter in word:
        if letter == " ":
            left += 3 * step
            continue
        for y, row in enumerate(LETTERS[letter]):
            out += [f'<circle cx="{left + x * step + radius:g}" cy="{y * step + radius:g}" r="{radius:g}"/>' for x, on in enumerate(row) if on == "1"]
        left += 6 * step
    return "".join(out), left


def solid(word: str, left: float, top: float, step: float) -> tuple[str, float]:
    """The same letters in one piece, for small sizes."""
    shapes = []
    for letter in word:
        if letter != " ":
            # A hair of overlap where two squares meet at a corner, so that the diagonals hold together.
            shapes += [shapely.box(left + x * step - 0.12 * step, top + y * step - 0.12 * step, left + (x + 1) * step + 0.12 * step, top + (y + 1) * step + 0.12 * step) for y, row in enumerate(LETTERS[letter]) for x, on in enumerate(row) if on == "1"]
        left += (6 if letter != " " else 3) * step
    return "".join("M" + "L".join(f"{x:.2f} {y:.2f}" for x, y in ring.coords[:-1]) + "Z" for part in shapely.get_parts(shapely.union_all(shapes)) for ring in [part.exterior, *part.interiors]), left - step


def svg(wide: float, tall: float, body: str, x: float = 0, y: float = 0) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x:g} {y:g} {wide:g} {tall:g}" role="img" aria-label="Flood Watch RS">{body}</svg>\n'


def mark(left: float, top: float, tall: float, ink: str) -> str:
    """Brackets and the point. Everything is measured in sixteenths of the height."""
    u = tall / 16
    arm = lambda x, way: f"M{left + x * u:g} {top + u:g}h{way * 4.4 * u:g}v{14 * u:g}h{-way * 4.4 * u:g}"
    return f'<path d="{arm(5.4, -1)}{arm(15.6, 1)}" fill="none" stroke="{ink}" stroke-width="{2 * u:g}"/><circle cx="{left + 10.5 * u:g}" cy="{top + 8 * u:g}" r="{3.5 * u:g}" fill="{RED}"/>'


def flat(points: np.ndarray) -> np.ndarray:
    """On the flat, as the map does it: its frame 400 wide, y downwards."""
    up = lambda lat: np.degrees(np.log(np.tan(np.pi / 4 + np.radians(lat) / 2)))
    k = 400 / (HOME[2] - HOME[0])
    return np.column_stack([(points[:, 0] - HOME[0]) * k, (up(HOME[3]) - up(points[:, 1])) * k])


def outline(fine: bool) -> tuple[object, list, tuple]:
    """The state and its lagoons. Fine, the border is the one of the map; if not, it is smoothed for small sizes."""
    found = json.loads((WEB / "public/map/state.json").read_text())["features"]
    pick = lambda kind: [shapely.make_valid(shape(f["geometry"])) for f in found if f["properties"]["t"] == kind]
    whole = shapely.union_all(pick("state"))
    lakes = shapely.get_parts(shapely.union_all(pick("lake")))
    put = lambda one: shapely.transform(one, flat)
    even = lambda one, by: shapely.simplify(put(one), 0.22) if fine else shapely.simplify(shapely.buffer(shapely.buffer(put(one), by), -by), 0.9)
    state = max(shapely.get_parts(even(whole, 1.4)), key=lambda p: p.area)
    great = [even(one, 1) for one in lakes if put(one).area > (60 if fine else 700)]
    muçum = put(shapely.Point(-51.87, -29.16))
    return state, great, (muçum.x, muçum.y)


def path(one) -> str:
    return "".join("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in line.coords) for line in shapely.get_parts(one) if line.geom_type == "LineString" and line.length > 2)


def ring(one) -> str:
    return "".join("M" + "L".join(f"{x:.2f} {y:.2f}" for x, y in part.exterior.coords[:-1]) + "Z" for part in shapely.get_parts(one) if part.geom_type == "Polygon")


def wave(n: int, of: int, across: np.ndarray) -> np.ndarray:
    """The surface of a river in flood: a crest, a trough and a smaller crest, that lie down with depth."""
    hill = lambda at, wide, tall: tall * np.exp(-(((across - at) / wide) ** 2))
    return 176 + n * 9.4 - (hill(156, 26, 24) + hill(118, 20, 4) + hill(312, 26, 10) - hill(222, 34, 11)) * (1 - n / of) ** 0.8


def emblem(fine: bool = False) -> dict:
    state, lakes, (x, y) = outline(fine)
    land = shapely.difference(state, shapely.union_all(lakes))
    across, tall, many = np.arange(-4, 405, 4.0), round(float(flat(np.array([[HOME[0], HOME[1]]]))[0, 1]), 2), 15
    # Fine, the squares are the ones of the map.
    down = flat(np.array([(v, -30) for v in np.arange(-57.6, -49.6, 0.2)]))[:, 0] if fine else np.arange(8, 400, 8)
    along = flat(np.array([(-55, v) for v in np.arange(-33.8, -27, 0.2 * math.cos(math.radians(30)))]))[:, 1] if fine else np.arange(8, tall, 8)
    grid = shapely.MultiLineString([[(v, 0), (v, tall)] for v in down] + [[(0, v), (400, v)] for v in along])
    surface = shapely.Polygon([*zip(across, wave(0, many, across)), (404, 0), (-4, 0)])
    waves = [{"d": path(shapely.intersection(shapely.simplify(shapely.LineString(np.column_stack([across, wave(n, many, across)])), 0.08), land)), "c": (look := tone(n, many))[0], "o": look[1]} for n in range(many)]
    return {"tall": tall, "state": ring(state), "lakes": "".join(ring(one) for one in lakes), "grid": path(shapely.intersection(grid, land if fine else shapely.intersection(land, surface))), "waves": waves, "at": [round(x, 1), round(y, 1)]}


def tone(n: int, of: int) -> tuple[str, float]:
    """White at the surface, red under it, gone at the bottom."""
    t = n / (of - 1)
    mix = min(1, max(0, (t - 0.18) / 0.3))
    colour = "#" + "".join(f"{round(int(INK[i:i + 2], 16) * (1 - mix) + int(RED[i:i + 2], 16) * mix):02x}" for i in (1, 3, 5))
    return colour, round(1 - 0.35 * t if t < 0.55 else max(0.08, 0.81 - 1.65 * (t - 0.55)), 2)


def target(x: float, y: float, size: float) -> str:
    ticks = "".join(f"M{x + a * size * 1.5:.1f} {y + b * size * 1.5:.1f}L{x + a * size * 2.3:.1f} {y + b * size * 2.3:.1f}" for a, b in ((0, -1), (1, 0), (0, 1), (-1, 0)))
    return f'<circle cx="{x}" cy="{y}" r="{size * 0.62:.1f}" fill="{RED}"/><circle cx="{x}" cy="{y}" r="{size * 1.3:.1f}" fill="none" stroke="{RED}" stroke-width="1" stroke-dasharray="1.6 1.6"/><path d="{ticks}" stroke="{RED}" stroke-width="1.6"/>'


def picture(e: dict) -> str:
    lines = "".join(f'<path d="{w["d"]}" stroke="{w["c"]}" stroke-opacity="{w["o"]}"/>' for w in e["waves"])
    return (f'<path d="{e["grid"]}" fill="none" stroke="{SOFT}" stroke-opacity=".2" stroke-width=".6"/><g fill="none" stroke-width="1.5" stroke-linejoin="round">{lines}</g>'
            f'<path d="{e["state"]}{e["lakes"]}" fill="none" stroke="{SOFT}" stroke-width="1.7" stroke-linejoin="round"/>{target(*e["at"], 7)}')


def squares() -> None:
    """The grid of the map: a line each fifth of a degree, over the land only."""
    found = json.loads((WEB / "public/map/state.json").read_text())["features"]
    pick = lambda kind: shapely.union_all([shapely.make_valid(shape(f["geometry"])) for f in found if f["properties"]["t"] == kind])
    land = shapely.difference(pick("state"), pick("lake"))
    lines = [[(x, -34), (x, -27)] for x in np.arange(-57.8, -49.6, 0.2)] + [[(-58, y), (-49, y)] for y in np.arange(-33.8, -27, 0.2 * math.cos(math.radians(30)))]
    grid = shapely.intersection(shapely.MultiLineString(lines), land)
    parts = [[[round(v, 4) for v in p] for p in line.coords] for line in shapely.get_parts(grid)]
    (WEB / "public/map/grid.json").write_text(json.dumps({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": {"type": "MultiLineString", "coordinates": parts}}]}, separators=(",", ":")))


def main() -> None:
    squares()
    for name, ink in (("", INK), ("-light", GROUND)):
        word, end = dots("FLOOD WATCH", 0, 10, 5.4)
        last, close = dots("RS", end + 14, 10, 5.4)
        (HERE / f"name{name}.svg").write_text(svg(close + 30, 116, f'<g fill="{ink}">{word}</g><g fill="{RED}">{last}<circle cx="{close + 4:g}" cy="-6" r="9"/></g>', -10, -28))
        line, wide = solid("FLOOD WATCH RS", 40, 8.35, 1.9)
        (HERE / f"lockup{name}.svg").write_text(svg(wide + 4, 32, mark(2, 3, 24, ink) + f'<path d="{line}" fill="{ink}" fill-rule="evenodd"/>', 0, -1))
    (HERE / "mark.svg").write_text(svg(24, 18, mark(1.5, 1, 16, INK)))
    (HERE / "mark-light.svg").write_text(svg(24, 18, mark(1.5, 1, 16, GROUND)))
    icon = svg(64, 64, f'<rect width="64" height="64" rx="14" fill="{GROUND}"/>' + mark(11, 16, 32, INK))
    (HERE / "icon.svg").write_text(icon)
    (WEB / "src/app/icon.svg").write_text(icon)
    e = emblem()
    (HERE / "emblem.svg").write_text(svg(424, math.ceil(e["tall"]) + 24, picture(e), -12, -12))
    letters, wide = solid("FLOOD WATCH RS", 0, 0, 1)
    (WEB / "src/lib/emblem.json").write_text(json.dumps({**emblem(True), "name": letters, "wide": round(wide, 2)}, separators=(",", ":")) + "\n")
    for old in ("wordmark.svg", "wordmark-light.svg", "wordmark.png", "wordmark-light.png"):
        (HERE / old).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
