"""A physical model whose water runs faster in a bigger flood, and that corrects itself by the river.

It replaces the fixed travel time of pipeline/watershed.py, which made every large flood arrive late and low.
The land is a chain of bands. Rain fills the soil of each band; what does not fit goes down the hill and
into a channel made of stretches of about 40 km. Flow and level are linked by the official curve of ANA.
At the hour of a forecast the water in the channel is scaled to agree with the reading of the town.
"""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import polars as pl
from numba import njit
from scipy.optimize import differential_evolution

AHEAD = 24
STEPS = 4  # parts of an hour
USUAL = 0.1  # m3/s per km2 at which the water runs at the speed being fitted
STRETCH = 40  # km
NAMES = ("room", "bend", "dry", "hard", "hill", "speed", "faster", "seep", "days", "reach", "trust", "gain", "least")
# soil room (mm), how sharply runoff grows as it fills, evaporation (mm/h), rain that runs off dry soil (mm/h, log),
# hours down the hill, km/h of the water, how much faster it runs in a flood, share that seeps, days until it comes out,
# km upstream corrected by the reading, share of the hill corrected, scale of the rain, floor of runoff
LIMITS = [(30, 400), (0.3, 8), (0.02, 0.4), (1, 6), (1, 40), (1, 25), (-0.3, 0.55), (0.02, 0.8), (1, 30), (5, 500), (0, 1), (0.7, 1.4), (0, 0.3)]


@njit(cache=True, fastmath=True)
def _hour(rain, soil, hill, ground, cell, size, above, band_of, first, area, p):
    """One hour of rain over the land; changes the water stored and returns the mean flow at the town."""
    room, bend, dry, hard, fall, _, faster, seep, days, _, _, gain, least = p
    count = len(area)
    enter = np.empty(count)
    for b in range(count):
        wet = rain[b] * gain
        share = least + (1 - least) * (soil[b] / room) ** bend
        share = 1 - (1 - share) * np.exp(-wet / np.exp(hard))
        quick = wet * share
        soil[b] = min(room, max(0.0, soil[b] + wet - quick - dry * soil[b] / room))
        hill[b] += quick * (1 - seep)
        ground[b] += quick * seep
        down = hill[b] * (1 - np.exp(-1 / fall))
        out = ground[b] * (1 - np.exp(-1 / (24 * days)))
        hill[b] -= down
        ground[b] -= out
        enter[b] = (down + out) * area[b] / 3.6
    power, total, flow = 1 / (1 - faster), 0.0, 0.0
    for _ in range(STEPS):
        flow = 0.0
        for i in range(len(cell)):
            if first[i]:
                flow += enter[band_of[i]]
            cell[i] += flow / STEPS
            flow = min((cell[i] / size[i]) ** power, cell[i] * STEPS * 0.9)
            cell[i] -= flow / STEPS
        total += flow / STEPS
    return total


@njit(cache=True, fastmath=True)
def _run(rain, after, seen, asked, area, length, away, above, band_of, first, p):
    """Flow at every hour, and for the hours asked the flow of the next hours after agreeing with the river.

    `after` is the rain still to fall, one mean for the land at each hour ahead; empty takes the rain that fell.
    """
    hours, count = rain.shape
    speed, faster, reach, trust = p[5], p[6], p[9], p[10]
    size = length / speed * (USUAL * above) ** faster
    soil, hill, ground, cell = np.full(count, p[0] * 0.5), np.zeros(count), np.zeros(count), np.full(len(length), 1.0)
    now = np.empty(hours)
    ahead = np.full((len(asked), AHEAD), np.nan)
    k = 0
    given = after.shape[0] > 0
    mean = np.empty(count)
    for t in range(hours):
        now[t] = _hour(rain[t], soil, hill, ground, cell, size, above, band_of, first, area, p)
        if k < len(asked) and asked[k] == t:
            a, b, c, d = soil.copy(), hill.copy(), ground.copy(), cell.copy()
            if seen[t] > 0:
                ratio = min(6.0, max(1 / 6, seen[t] / max(now[t], 1e-3)))
                for i in range(len(d)):
                    d[i] *= ratio ** ((1 - faster) * np.exp(-away[i] / reach))
                for j in range(count):
                    b[j] *= ratio**trust
                    c[j] *= ratio**trust
            for h in range(AHEAD):
                if given:
                    mean[:] = after[k, h]
                elif t + 1 + h < hours:
                    mean[:] = rain[t + 1 + h]
                else:
                    mean[:] = 0
                ahead[k, h] = _hour(mean, a, b, c, d, size, above, band_of, first, area, p)
            k += 1
    return now, ahead


class Curve:
    """Level to flow and back, from the pairs that ANA published in some years, going on beyond the last one."""

    def __init__(self, code: str, years: range, area: float, since: datetime | None = None) -> None:
        files = [f for y in years if (f := Path(f"data/raw/{code}-{y}.parquet")).exists()]
        read = pl.concat([pl.read_parquet(f, columns=["at", "level", "flow"]) for f in files]).filter(pl.col("level") > 0)
        if since:  # only the bed of today
            read = read.filter(pl.col("at") >= since)
        pairs = read.drop_nulls().filter(pl.col("flow") > 0)
        table = pairs.with_columns(level=(pl.col("level") / 10).round() * 10).group_by("level").agg(pl.col("flow").median(), n=pl.len()).filter(pl.col("n") > 1).sort("level")
        self.level, self.flow = table["level"].to_numpy(), np.maximum.accumulate(table["flow"].to_numpy())
        self.flow = self.flow + np.arange(len(self.flow)) * 1e-6
        low = float(read["level"].quantile(0.05))
        if self.level[0] > low + 50:  # Estrela only has the curve of floods: a river at rest gives the other end
            self.level, self.flow = np.append(low, self.level), np.append(0.01 * area, self.flow)
        # Beyond the record the curve keeps the slope of its last three metres, in logs.
        far = self.level > self.level[-1] - 300
        self.bend, self.start = np.polyfit(np.log(self.level[far]), np.log(self.flow[far]), 1)

    def to_flow(self, level: np.ndarray) -> np.ndarray:
        level = np.asarray(level, float)
        out = np.interp(level, self.level, self.flow)
        return np.where(level > self.level[-1], np.exp(self.start + self.bend * np.log(np.maximum(level, 1))), out)

    def to_level(self, flow: np.ndarray) -> np.ndarray:
        flow = np.asarray(flow, float)
        out = np.interp(flow, self.flow, self.level)
        return np.where(flow > self.flow[-1], np.maximum(self.level[-1], np.exp((np.log(np.maximum(flow, 1e-3)) - self.start) / self.bend)), out)


@dataclass
class River:
    """Rain by band from near to far (hours by bands, mm), km2 and km to the town of each band."""

    rain: np.ndarray
    area: np.ndarray
    distance: np.ndarray

    def __post_init__(self) -> None:
        self.rain = np.ascontiguousarray(np.nan_to_num(self.rain), dtype=float)
        length, away, above, band_of, first = [], [], [], [], []
        for b in range(len(self.area))[::-1]:  # from the far end down to the town
            start, stop = self.distance[b], self.distance[b - 1] if b else 0
            parts = max(1, round((start - stop) / STRETCH))
            for i in range(parts):
                length.append((start - stop) / parts)
                away.append(start - (i + 0.5) * (start - stop) / parts)
                above.append(self.area[b:].sum())
                band_of.append(b)
                first.append(i == 0)
        self.chain = tuple(np.array(v) for v in (length, away, above, band_of, first))

    def run(self, p: np.ndarray, seen: np.ndarray, asked: np.ndarray, after: np.ndarray | None = None, upto: int | None = None) -> tuple[np.ndarray, np.ndarray]:
        after = np.empty((0, AHEAD)) if after is None else after
        return _run(self.rain[:upto], after, np.nan_to_num(seen), asked, self.area, *self.chain, np.asarray(p, float))

    def fit(self, level: np.ndarray, use: np.ndarray, curve: Curve, seed: int = 0, tries: int = 45, asks: int = 1500) -> tuple[np.ndarray, float]:
        """Best numbers for the forecasts 3, 6, 12 and 18 hours ahead, given the rain that fell, on hours of storm."""
        hours, leads = len(level), np.array([3, 6, 12, 18])
        then = np.stack([np.append(level[h:], np.full(h, np.nan)) for h in leads], 1)
        ok = use & np.isfinite(level) & np.isfinite(then).all(1)
        ok[:24 * 60] = ok[hours - 24:] = False
        ok &= np.append(use[18:], np.zeros(18, bool))  # nothing of the year in test
        usual, big = np.nanmedian(level[use]), np.nanquantile(level[use], 0.995)
        chance = np.where(ok, 0.01 + np.clip((np.nan_to_num(then).max(1) - usual) / (big - usual), 0, 2) ** 2 + np.clip((np.nan_to_num(then) - np.nan_to_num(level)[:, None]).max(1) / (big - usual), 0, 2) ** 2, 0)
        asked = np.sort(np.random.default_rng(seed).choice(hours, min(asks, int(ok.sum())), replace=False, p=chance / chance.sum()))
        seen, truth, upto = curve.to_flow(level), then[asked], int(asked[-1]) + AHEAD + 1
        seen[~np.isfinite(level)] = 0
        open_loop = asked + 1

        def miss(p: np.ndarray) -> float:
            now, ahead = self.run(p, seen, asked, upto=upto)
            said = curve.to_level(ahead[:, leads - 1])
            alone = np.abs(curve.to_level(now[open_loop - 1]) - level[asked])
            return float(np.abs(said - truth).mean() + 0.25 * alone.mean())

        best = differential_evolution(miss, LIMITS, seed=seed, popsize=6, maxiter=tries, tol=1e-4, polish=False)
        return best.x, best.fun
