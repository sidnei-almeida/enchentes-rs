"""One recipe for the slower rivers: what the river did, what the gauges above did, the rain that fell and the rain announced.

A straight line on all of it says most, and goes on beyond the biggest flood seen; trees correct it. The high side is learned from
mistakes made on years left out. Used in the same way by the exam (research/state.py) and by the live forecast (pipeline/state_live.py).
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

from pipeline.state import BANDS, PLACES

LEADS = (6, 12, 24, 48)
HELD = 12  # hours that a reading counts as the level of now
LATE = 5  # hours that the satellite takes
GAUGES = 8
FROZEN = 72  # hours with the same number


def held(level: np.ndarray, hours: int = HELD) -> tuple[np.ndarray, np.ndarray]:
    """The last reading, and how old it is."""
    seen = np.where(np.isfinite(level), np.arange(len(level)), -1)
    last = np.maximum.accumulate(seen)
    age = np.where(last >= 0, np.arange(len(level)) - last, 10**6)
    return np.where(age <= hours, level[np.maximum(last, 0)], np.nan), np.minimum(age, hours + 1).astype(float)


def before(x: np.ndarray, hours: int) -> np.ndarray:
    return np.concatenate([np.full(hours, np.nan), x[:-hours]]) if hours else x


def after(x: np.ndarray, hours: int) -> np.ndarray:
    return np.concatenate([x[hours:], np.full(hours, np.nan)])


def total(x: np.ndarray, hours: int) -> np.ndarray:
    """Sum of the last hours, a missing one being dry; missing if most of them are."""
    fill, there = np.nan_to_num(x), np.isfinite(x).astype(float)
    run = lambda v: np.cumsum(v) - np.concatenate([np.zeros(hours), np.cumsum(v)[:-hours]])
    return np.where(run(there) >= hours / 2, run(fill), np.nan)


@dataclass
class World:
    """Everything on one clock, hour by hour: levels known at the moment and checked afterwards, rain of the gauges, of the basins and announced."""

    at: np.ndarray
    level: dict[str, np.ndarray]
    truth: dict[str, np.ndarray]
    rain: dict[str, np.ndarray]
    land: dict[str, dict[str, np.ndarray]]
    told: dict[str, tuple[np.ndarray, np.ndarray]]  # by place: announced a day before, and two
    above: dict[str, dict[str, int]]
    cache: dict = field(default_factory=dict)

    def now(self, code: str) -> tuple[np.ndarray, np.ndarray]:
        if code not in self.cache:
            self.cache[code] = tuple(v.astype(np.float32) for v in held(self.level[code]))
        return self.cache[code]


def frozen(level: np.ndarray, hours: int = FROZEN) -> np.ndarray:
    """Hours of a gauge that repeats one number for days, well above its usual low water."""
    ok = np.flatnonzero(np.isfinite(level))
    out = np.zeros(len(level), bool)
    if not len(ok):
        return out
    v = level[ok]
    cut = np.flatnonzero(np.diff(v) != 0) + 1
    low = np.quantile(v, 0.6)
    for a, b in zip(np.append(0, cut), np.append(cut, len(v)), strict=True):
        if ok[b - 1] - ok[a] >= hours and v[a] > low:
            out[ok[a]:ok[b - 1] + 1] = True
    return out


def choose(world: World, code: str, use: np.ndarray, recent: np.ndarray) -> list[str]:
    """The gauges that best say what this one will do: judged on the years of training, and still speaking at the end of them."""
    now = world.now(code)[0]
    then = after(world.truth[code], 24) - now
    wet = use & np.isfinite(then) & (np.abs(then) > np.nanquantile(np.abs(then[use]), 0.6))
    found = []
    for other in world.above[code]:
        if other not in world.level:
            continue
        x = world.now(other)[0]
        rise = x - before(x, 24)
        both = wet & np.isfinite(rise)
        if both.sum() < 0.5 * wet.sum() or np.isfinite(x[recent]).mean() < 0.5 or np.std(rise[both]) < 1:
            continue
        found.append((abs(np.corrcoef(rise[both], then[both])[0, 1]), other, rise))
    found.sort(key=lambda f: -f[0])
    kept: list = []
    for strength, other, rise in found:  # not two that say the same
        if len(kept) == GAUGES:
            break
        if all(abs(_like(rise, k[2], wet)) < 0.97 for k in kept):
            kept.append((strength, other, rise))
    return [k[1] for k in kept]


def _like(a: np.ndarray, b: np.ndarray, use: np.ndarray) -> float:
    both = use & np.isfinite(a) & np.isfinite(b)
    return float(np.corrcoef(a[both], b[both])[0, 1]) if both.sum() > 50 else 0.0


def table(world: World, code: str, gauges: list[str]) -> tuple[np.ndarray, list[str]]:
    now, age = world.now(code)
    cols = {"now": now, "age": age}
    for h in (1, 3, 6, 12, 24, 48, 96):
        cols[f"rise{h}"] = now - before(now, h)
    for g in gauges:
        x = world.now(g)[0]
        cols[f"{g}"] = x
        for h in (3, 12, 24, 48):
            cols[f"{g} rise{h}"] = x - before(x, h)
        cols[f"{g} earlier"] = before(x, 24) - before(x, 48)
    for band in BANDS:
        fell = world.land[code].get(band)
        if fell is None:
            continue
        fell = before(fell, LATE)
        for a, b in ((0, 6), (6, 24), (24, 72), (72, 168), (168, 720)):
            cols[f"{band} {a}-{b}"] = total(before(fell, a), b - a)
    here = [world.rain[g] for g in [code, *gauges] if g in world.rain]
    if here:
        seen = np.stack(here)
        there = np.isfinite(seen).sum(0)
        mean = np.where(there > 0, np.nansum(np.nan_to_num(seen), 0) / np.maximum(there, 1), np.nan)
        cols |= {"gauge rain 6": total(mean, 6), "gauge rain 24": total(mean, 24)}
    one, two = world.told[code]
    many = len(now)  # what was announced goes on for two days after the last hour
    cols |= {"told 0-12": total(one, 12)[12:12 + many], "told 12-24": total(one, 12)[24:24 + many], "told 24-48": total(two, 24)[48:48 + many]}
    return np.column_stack(list(cols.values())), list(cols)


def trees(loss: str, seed: int = 0, **more) -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(loss=loss, max_iter=160, learning_rate=0.07, max_leaf_nodes=15, min_samples_leaf=60, l2_regularization=20, random_state=seed, **more)


class Middle:
    def fit(self, x: np.ndarray, y: np.ndarray, w: np.ndarray) -> "Middle":
        self.mean, self.std = np.nan_to_num(np.nanmean(x, 0)), np.nan_to_num(np.nanstd(x, 0)) + 1e-6
        self.line = Ridge(alpha=300).fit(self.flat(x), y, w)
        self.tree = trees("absolute_error").fit(x, y - self.line.predict(self.flat(x)), w)
        return self

    def flat(self, x: np.ndarray) -> np.ndarray:
        return np.clip(np.nan_to_num((x - self.mean) / self.std), -12, 12)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        return self.line.predict(self.flat(x)) + self.tree.predict(x)


@dataclass
class Fitted:
    gauges: list[str]
    names: list[str]  # of the columns, in order
    leads: dict[int, tuple[Middle, HistGradientBoostingRegressor]]

    def __call__(self, x: np.ndarray, now: np.ndarray) -> dict[int, tuple[np.ndarray, np.ndarray]]:
        out = {}
        for h, (middle, high) in self.leads.items():
            said = now + middle(x)
            out[h] = said, said + np.maximum(0, high.predict(np.column_stack([x, said - now])))
        return out


def widen(now: np.ndarray, said: dict[int, tuple[np.ndarray, np.ndarray]], usual: float, line: float, missed: dict[int, np.ndarray | float]) -> dict[int, tuple[np.ndarray, np.ndarray]]:
    """The high side is never closer to the likely level than the place has really missed with the river high."""
    out = {}
    for h, (middle, high) in said.items():
        near = np.clip((np.fmax(now, middle) - usual) / (line - usual), 0, 1)
        out[h] = middle, np.maximum(high, middle + near * missed[h])
    return out


def fit(world: World, code: str, use: np.ndarray, recent: np.ndarray, seed: int = 0) -> Fitted:
    """`use` says which hours may be learned from: nothing later than them is looked at, not even by the hours next to the end."""
    gauges = choose(world, code, use, recent)
    x, names = table(world, code, gauges)
    now, year, line = world.now(code)[0], world.at.astype("datetime64[Y]").astype(int), PLACES[code].levels[2]
    usual, leads, rng = np.nanmedian(now[use]), {}, np.random.default_rng(seed)
    for h in LEADS:
        then = after(world.truth[code], h)
        ok = use & np.append(use[h:], np.zeros(h, bool)) & np.isfinite(now) & np.isfinite(then)
        high = np.clip((np.maximum(np.nan_to_num(then), np.nan_to_num(now)) - usual) / (line - usual), 0, 1.5)
        moves = np.abs(np.nan_to_num(then - now)) / (line - usual)
        ok &= (rng.random(len(ok)) < 0.2) | (high > 0.25) | (moves > 0.05)  # calm hours all say the same
        i = np.flatnonzero(ok)
        y, w = then[i] - now[i], 1 + 4 * high[i] ** 2
        # Years left out in turn; a gauge of a year or two leaves out blocks of six weeks.
        block = year[i] if len(np.unique(year[i])) >= 3 else i // (24 * 45)
        part = np.searchsorted(np.unique(block), block) % 4
        out = np.full(len(i), np.nan)
        for k in np.unique(part):
            out[part == k] = Middle().fit(x[i][part != k], y[part != k], w[part != k])(x[i][part == k])
        told = np.isfinite(out)
        wide = trees("quantile", quantile=0.9).fit(np.column_stack([x[i], out])[told], (y - out)[told], w[told])
        leads[h] = Middle().fit(x[i], y, w), wide
    return Fitted(gauges, names, leads)


def world(hourly: pl.DataFrame, land: pl.DataFrame, told: dict, above: dict, first: str, last: np.datetime64) -> World:
    at = np.arange(np.datetime64(first, "h"), last.astype("datetime64[h]") + 1)
    spot = {t: i for i, t in enumerate(at.astype("datetime64[us]").tolist())}

    def on(rows: pl.DataFrame, name: str) -> np.ndarray:
        out = np.full(len(at), np.nan, np.float32)
        out[[spot[t] for t in rows["at"].to_list()]] = rows[name].fill_null(np.nan).to_numpy()
        return out

    lo, hi = at[0].astype("datetime64[us]").item(), at[-1].astype("datetime64[us]").item()
    level, truth, rain = {}, {}, {}
    for (code,), rows in hourly.filter(pl.col("at").is_between(lo, hi)).group_by(["code"]):
        level[code], truth[code], rain[code] = (on(rows, n).astype(float) for n in ("level", "truth", "rain"))
        if code in PLACES:
            truth[code][frozen(truth[code])] = np.nan
    lands = {}
    for (code,), rows in land.filter(pl.col("at").is_between(lo, hi)).group_by(["code"]):
        lands[code] = {b: v for b in BANDS if np.nansum(v := on(rows, b).astype(float)) > 0}
    return World(at, level, truth, rain, lands, {c: tuple(told[c]) if c in told else (np.full(len(at) + 48, np.nan),) * 2 for c in PLACES}, above)


def above() -> dict:
    return json.loads(Path("data/state-above.json").read_text())
