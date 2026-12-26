"""The final exam of research/search.py read fairly: every model at the same number of false alarms.

The rule "the river is already high" takes the exam too; a model that does not beat it is worth nothing.
Rivers and years are kept apart by what the choice of recipe looked at. The last table sets the alarm
line of each year with the years before it only, as it would be in real life.
Run: uv run python research/judge.py [file]   (reads data/said.npz, written by research/said.py)
"""
import sys

import numpy as np
import polars as pl
from counting import floods, leads, wrong

UNSEEN = {"86472600", "86780000", "86881000", "86895000", "86950000", "87160000", "87230000"}
LINES, LIMITS, FLOOD = np.arange(0.3, 2.51, 0.02), (0.25, 0.5, 1.0), 1.0


def carried(level: np.ndarray) -> np.ndarray:
    """The last reading, up to two hours old."""
    out = level.astype(float)
    for _ in range(2):
        gone = np.isnan(out[1:])
        out[1:][gone] = out[:-1][gone]
    return out


def best(table: np.ndarray, rivers: int, limit: float) -> int:
    """The lowest alarm line that respects a limit of false alarms per river per year."""
    fits = np.flatnonzero(table[:, 3] <= limit * rivers)
    return int(fits[0]) if len(fits) else len(LINES) - 1


def main() -> None:
    with np.load(sys.argv[1] if len(sys.argv) > 1 else "data/said.npz") as saved:
        d = dict(saved)
    # A reading that pipeline/clean.py throws away today judges nobody, whatever the networks were given.
    good = pl.read_parquet("data/hourly.parquet", columns=["code", "at", "truth"]).drop_nulls("truth")
    for r, code in enumerate(d["codes"]):
        d["truth"][~np.isin(d["at"].astype("datetime64[h]"), good.filter(pl.col("code") == str(code))["at"].to_numpy().astype("datetime64[h]")), r] = np.nan
    year, codes = d["at"].astype("datetime64[Y]").astype(int) + 1970, [str(c) for c in d["codes"]]
    said = {name: d[f"past|{name}"] for name in ("before", "best1", "best2")}
    said["all three"] = (said["before"] + said["best1"] + said["best2"]) / 3
    tops = {name: np.nan_to_num(s[:, :, :, 0], nan=-9).max(2) for name, s in said.items()}
    tops |= {f"{name}, high side": np.nan_to_num(s, nan=-9).max((2, 3)) for name, s in said.items() if name == "all three"}
    tops["river already high"] = np.nan_to_num(carried(d["level"]), nan=-9)
    tables: dict[tuple, np.ndarray] = {}  # floods, caught, hours, false, for each line
    for y in range(2021, 2027):
        rows = year == y
        for r, code in enumerate(codes):
            if np.isfinite(said["best1"][rows, r, 0, 0]).sum() < 2000:
                continue
            truth = d["truth"][rows, r]
            hits, _ = floods(truth, FLOOD)
            for name, top in tops.items():
                t = np.zeros((len(LINES), 4))
                for i, line in enumerate(LINES):
                    hours = leads(top[rows, r] >= line, hits)
                    t[i] = len(hits), sum(h >= 3 for h in hours), sum(hours), wrong(truth, top[rows, r] >= line, FLOOD, 0.25)[0]
                tables[name, y, code] = t
    sets = {"rivers and years of the choice (2023, 2024)": lambda y, c: y in (2023, 2024) and c not in UNSEEN,
            "same rivers, other years": lambda y, c: y not in (2023, 2024) and c not in UNSEEN,
            "same rivers, 2025 and 2026, rain forecast as issued": lambda y, c: y > 2024 and c not in UNSEEN,
            "towns never looked at, all years": lambda y, c: c in UNSEEN}
    for title, belongs in sets.items():
        mine = [(y, c) for n, y, c in tables if n == "best1" and belongs(y, c)]
        print(f"== {title}: {sum(tables['best1', *k][0, 0] for k in mine):.0f} floods, {len(mine)} river-years; at 0.25, 0.5 and 1 false per river per year")
        for name in tops:
            t = sum(tables[name, *k] for k in mine)
            told = [t[best(t, len(mine), limit)] for limit in LIMITS]
            print(f"   {name:24}" + " | ".join(f"{a[1]:3.0f} caught, {a[2] / a[0]:4.1f} h, {a[3]:3.0f} false" for a in told))
    print("== line set by the years before only, 2022 to 2026, all rivers")
    for name in tops:
        told = []
        for limit in LIMITS:
            total, count = np.zeros(4), 0
            for y in range(2022, 2027):
                old, now = ([k for k in tables if k[0] == name and test(k[1])] for test in (lambda x, y=y: x < y, lambda x, y=y: x == y))
                total += sum(tables[k] for k in now)[best(sum(tables[k] for k in old), len(old), limit)]
                count += len(now)
            told.append(f"{total[1]:3.0f}/{total[0]:.0f}, {total[2] / total[0]:4.1f} h, {total[3] / count:.2f} false")
        print(f"   {name:24}" + " | ".join(told))
    print("== memorised? error of 12 h ahead on rises, in river sizes: years it never saw | the same years after learning them")
    then = np.vstack([d["truth"][12:], np.full((12, len(codes)), np.nan)])
    big = (then - d["level"] > 0.3) & (year < 2026)[:, None]
    for name in ("before", "best1", "best2"):
        a, b = (np.abs(d[f"{k}|{name}"][:, :, 1, 0] - then) for k in ("past", "seen"))
        both = big & np.isfinite(a) & np.isfinite(b)
        print(f"   {name:24}{a[both].mean():.3f} | {b[both].mean():.3f}   ({both.sum()} hours)")


if __name__ == "__main__":
    main()
