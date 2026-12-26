"""How floods, warnings and false alarms are counted, the same way for every model.

Levels, alarms and the flood line are hour by hour and in the same unit. Hours without a reading are NaN.
"""
import numpy as np

QUIET = 72  # hours below the line that separate two floods
FAR = 24  # a warning is never credited with more than this
SOON = 36  # an alarm is right if the flood comes within these hours
AGAIN = 72  # an alarm that never stops counts again every three days
HEARD = 12  # readings needed after an alarm to say that it was false


def starts(flags: np.ndarray, gap: int) -> list[int]:
    """First hour of each run of true hours, joining runs closer than the gap."""
    hits = np.flatnonzero(flags)
    return [int(h) for i, h in enumerate(hits) if i == 0 or h - hits[i - 1] > gap]


def floods(truth: np.ndarray, line: float) -> tuple[list[int], int]:
    """The start of each flood, and how many came with the gauge silent, when no model can warn."""
    hits = starts(np.nan_to_num(truth, nan=-np.inf) >= line, QUIET)
    heard = [h for h in hits if np.isfinite(truth[max(0, h - 12):h]).any()]
    return heard, len(hits) - len(heard)


def leads(alarm: np.ndarray, hits: list[int], far: int = FAR) -> list[int]:
    """Hours of warning before each flood, zero when nothing was said."""
    out = []
    for hour in hits:
        before = np.flatnonzero(alarm[max(0, hour - far):hour])
        out.append(min(far, hour) - int(before[0]) if len(before) else 0)
    return out


def wrong(truth: np.ndarray, alarm: np.ndarray, line: float, near: float) -> tuple[int, int, int]:
    """False alarms, how many of them came within `near` of the line, and alarms nobody can judge."""
    level = np.nan_to_num(truth, nan=-np.inf)
    false = close = unknown = 0
    last = judged = -10**6
    for hour in np.flatnonzero(alarm):
        fresh, last = hour - last > 24, hour
        if not fresh and hour - judged < AGAIN:
            continue
        judged = hour
        top = level[max(0, hour - 24):hour + SOON].max()
        if top >= line:
            continue
        if np.isfinite(truth[hour:hour + SOON]).sum() < HEARD:
            unknown += 1
            continue
        false, close = false + 1, close + int(top >= line - near)
    return false, close, unknown
