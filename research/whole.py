"""The forecast that never goes silent and the river as completely as it can be known, for the final count.

`said`: the model of the town while its gauge speaks, and the one of research/blind.py while it does not.
`known`: our readings, and in their gaps the ones that only the bulletins of the survey kept. The ruler on the quay of
Montenegro counts too: in the eight hours when both spoke, it said the same as the gauge.
Run: python -m research.whole   (prints the count of floods and writes reports/metrics/silent-gauge.csv)
"""
from itertools import pairwise

import numpy as np
import polars as pl

from pipeline.towns import LEVELS
from research.counting import floods, leads, wrong
from research.official import hours
from research.trial import TOWNS

GAP = 12  # hours between two readings that a straight line may cross


def said(code: str) -> dict[int, np.ndarray]:
    with np.load(f"data/hybrid-{code}-past.npz") as sees, np.load(f"data/blind-{code}.npz") as blind:
        return {h: np.where(np.isfinite(sees[f"together|{h}"][0]), sees[f"together|{h}"], blind[f"real|{h}"]) for h in (6, 12)}


def known(code: str) -> np.ndarray:
    clock, level = hours(code)
    level, place = level.copy(), {at: i for i, at in enumerate(clock)}
    kept = pl.read_parquet("data/official.parquet").filter(pl.col("code") == code, pl.col("how").is_in(["gauge", "observer", "another gauge"]), pl.col("at").dt.minute() == 0)
    new = {place[at]: now for at, now in kept.select("at", "now").iter_rows() if np.isnan(level[place[at]])}
    for i, now in new.items():
        level[i] = now
    here = np.flatnonzero(np.isfinite(level))
    for a, b in pairwise(here):
        if 1 < b - a <= GAP and (a in new or b in new):
            level[a:b + 1] = np.linspace(level[a], level[b], b - a + 1)
    return level


def main() -> None:
    whole, extra, table = {}, [], []
    for code, (town, *_) in TOWNS.items():
        clock, ours = hours(code)
        line, year = LEVELS[code][2], np.array([a.year for a in clock])
        with np.load(f"data/hybrid-{code}-past.npz") as sees:
            sighted = {h: sees[f"together|{h}"] for h in (6, 12)}
        tested = year >= year[np.isfinite(sighted[6][0])].min()
        truth, forecast = np.where(tested, known(code), np.nan), said(code)
        old, new = floods(np.where(tested, ours, np.nan), line)[0], floods(truth, line)[0]
        for name, pairs, level in (("as before", sighted, np.where(tested, ours, np.nan)), ("sees, every reading", sighted, truth), ("never silent", forecast, truth)):
            for side, which in enumerate(("alarm", "attention")):
                flags = np.logical_or.reduce([np.nan_to_num(pairs[h][s], nan=-1e9) >= line for h in (6, 12) for s in range(side + 1)]) & tested
                hits = old if name == "as before" else new
                false, _, unknown = wrong(level, flags, line, 100)
                whole.setdefault((name, which), []).append((leads(flags, hits, 48), false, unknown, len(np.unique(year[tested])), town))
                if name == "never silent" and side == 0:
                    lead = dict(zip(hits, leads(flags, hits, 48), strict=True))
                    extra += [(town, f"{clock[h]:%Y-%m-%d %Hh}", round(float(np.nanmax(truth[h:h + 72]))), line, lead[h]) for h in hits if not any(abs(h - o) < 24 for o in old)]
    for (name, which), rows in whole.items():
        lead = np.concatenate([r[0] for r in rows])
        table.append({"exam": name, "level": which, "floods": len(lead), "warned_3h_or_more": int((lead >= 3).sum()), "median_hours": float(np.median(lead)),
                      "false_warnings": sum(r[1] for r in rows), "false_per_town_year": round(sum(r[1] for r in rows) / sum(r[3] for r in rows), 2), "nobody_can_judge": sum(r[2] for r in rows)})
        print(f"{name:20} {which:9} {(lead >= 3).sum()}/{len(lead)} floods, median {np.median(lead):.1f} h, false {sum(r[1] for r in rows)} ({sum(r[1] for r in rows) / sum(r[3] for r in rows):.2f} a town a year), nobody can judge {sum(r[2] for r in rows)}")
    pl.DataFrame(table).write_csv("reports/metrics/silent-gauge.csv")
    for name in ("as before", "never silent"):
        print(name, " | ".join(f"{r[4]} {sum(v >= 3 for v in r[0])}/{len(r[0])}, {r[1]} false, {r[2]} unknown" for r in whole[name, "alarm"]))
    print("floods that only the bulletins have:", *extra, sep="\n   ")


if __name__ == "__main__":
    main()
