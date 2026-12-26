"""A small physical model of the land above a town: soil fills, water runs off and travels down.

It has ten numbers to fit instead of thousands, and it obeys the balance of water, so it can
answer for a storm larger than any in the record. Rain falling after the forecast is made is
not known, and counts as zero unless it is given.
"""
from dataclasses import dataclass

import numpy as np
from numba import njit
from scipy.optimize import differential_evolution
from scipy.signal import fftconvolve

LATE = 5  # hours until the satellite rain is published
LONGEST = 240  # hours that the water of a storm can take to pass
# soil room (mm), how sharply runoff grows, evaporation (mm/h), hours to reach a stream, speed (km/h),
# spread of the wave, share that seeps, days that it takes to come out, bend of the level curve, floor of runoff
LIMITS = [(40, 400), (0.3, 6), (0.03, 0.3), (1, 15), (3, 25), (1.2, 8), (0.02, 0.5), (2, 30), (0.35, 1.0), (0.0, 0.3)]


@njit(cache=True)
def runoff(rain: np.ndarray, other: np.ndarray, room: float, bend: float, dry: float, least: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Water that leaves the soil each hour, for the satellite rain, for the gauges, and for each mm still to fall."""
    out, live, shares = np.zeros_like(rain), np.zeros_like(rain), np.zeros_like(rain)
    past = np.zeros(rain.shape[0])
    for band in range(rain.shape[1]):
        soil = room * 0.5
        for hour in range(rain.shape[0]):
            past[hour] = soil
            share = least + (1 - least) * (soil / room) ** bend
            out[hour, band] = rain[hour, band] * share
            # The soil as it can be known now: satellite until it was published, gauges for the hours since.
            known = past[max(0, hour - LATE)]
            for then in range(max(0, hour - LATE), hour):
                part = least + (1 - least) * (known / room) ** bend
                known = min(room, max(0.0, known + other[then, band] * (1 - part) - dry * known / room))
            shares[hour, band] = least + (1 - least) * (known / room) ** bend
            live[hour, band] = other[hour, band] * shares[hour, band]
            soil = min(room, max(0.0, soil + rain[hour, band] - out[hour, band] - dry * soil / room))
    return out, live, shares


@dataclass
class Watershed:
    """Rain by band (hours by bands, mm), gauges in the same shape, km2 and km of each band."""

    rain: np.ndarray
    gauges: np.ndarray
    area: np.ndarray
    distance: np.ndarray
    coming: np.ndarray | None = None  # rain forecast over the basin for each hour, mm

    def flow(self, p: np.ndarray, ahead: int = 0, live: bool = False, forecast: bool = False) -> np.ndarray:
        """Flow (m3/s) some hours ahead with what is known at each hour; live respects the satellite delay."""
        room, bend, dry, start, speed, shape, seep, days, _, least = p
        water, now, share = runoff(self.rain, self.gauges, room, bend, dry, least)
        hours = np.arange(LONGEST) + 0.5
        slow = np.exp(-hours / (24 * days))
        slow *= seep / slow.sum()
        total = np.zeros(len(water))
        for band, (area, distance) in enumerate(zip(self.area, self.distance, strict=True)):
            lag = start + distance / speed
            wave = hours ** (shape - 1) * np.exp(-hours * shape / lag)
            kernel = (1 - seep) * wave / wave.sum() + slow
            coming = kernel[ahead:]
            if live:
                early = coming.copy()
                early[:LATE] = 0
                total += area / 3.6 * (fftconvolve(water[:, band], early)[: len(water)]
                                       + np.convolve(now[:, band], coming[:LATE])[: len(water)])
                if forecast:
                    for hour in range(1, ahead + 1):
                        total[:-hour] += area / 3.6 * kernel[ahead - hour] * self.coming[hour:] * share[:-hour, band]
            else:
                total += area / 3.6 * fftconvolve(water[:, band], coming)[: len(water)]
        return np.maximum(total, 0)

    def fit(self, level: np.ndarray, use: np.ndarray, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
        """Best numbers for the hours in use, and the line that turns flow into level."""
        rows = use & ~np.isnan(level)
        high = np.nanquantile(level[rows], 0.7)
        rows &= level > np.nanquantile(level[rows], 0.4)
        weight = 1 + 6 * np.clip((level[rows] - high) / (np.nanmax(level[rows]) - high), 0, 1)

        def line(p: np.ndarray) -> tuple[np.ndarray, float]:
            curve = self.flow(p)[rows] ** p[8]
            left = np.stack([curve, np.ones(len(curve))], 1) * weight[:, None]
            answer, *_ = np.linalg.lstsq(left, level[rows] * weight, rcond=None)
            return answer, float(np.mean((left @ answer - level[rows] * weight) ** 2)) ** 0.5

        best = differential_evolution(lambda p: line(p)[1], LIMITS, seed=seed, popsize=6, maxiter=45, tol=1e-4, polish=False)
        return best.x, line(best.x)[0]


def as_level(flow: np.ndarray, p: np.ndarray, line: np.ndarray) -> np.ndarray:
    """Level in centimetres of a flow."""
    return line[0] * flow ** p[8] + line[1]
