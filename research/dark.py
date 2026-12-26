"""What is left if every gauge goes silent at once, as when the service of ANA stops answering.

Only the satellite, five hours late, and the rain forecast issued the day before. The physical model runs on the
satellite rain and asks from five hours ago: 6 hours from now are 11 for it. Nothing is learned again.
Run: python -m research.dark
"""
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from pipeline.river import Curve, River
from pipeline.towns import LEVELS
from pipeline.watershed import LATE
from research.counting import floods, leads, wrong
from research.physical import load
from research.river import next_hours
from research.trial import TOWNS
from research.whole import known


def one(code: str) -> tuple[str, list]:
    data, land = load(code)
    year, line, rows = data["at"].dt.year().to_numpy(), LEVELS[code][2], []
    river, said = River(land.rain, land.area, land.distance), {h: np.full(len(year), np.nan) for h in (0, 6, 12)}
    with np.load(f"data/river-{code}.npz") as fits:
        years = sorted({int(k.split("|")[1]) for k in fits})
        for test_year in years:
            here = np.flatnonzero(year == test_year)
            asked, curve = here - LATE, Curve(code, range(2018, test_year), float(land.area.sum()))
            ahead = np.mean([curve.to_level(river.run(p, np.zeros(len(year)), asked, next_hours(land.coming, asked))[1]) for p in np.atleast_2d(fits[f"past|{test_year}|p"])], 0)
            for h, values in said.items():
                values[here] = ahead[:, h + LATE - 1]
    level = np.where(np.isin(year, years), known(code)[: len(year)], np.nan)
    hits = floods(level, line)[0]
    for slack in (0, 50, 100, 150):
        alarm = np.logical_or.reduce([np.nan_to_num(said[h], nan=-1e9) >= line - slack for h in (6, 12)])
        rows.append((slack, leads(alarm, hits, 48), wrong(level, alarm, line, 100)[0], len(years)))
    high = level > line - 200
    then = {h: np.append(level[h:], np.full(h, np.nan)) for h in (6, 12)}
    miss = [np.nanmean(np.abs(said[0] - level)[high])] + [np.nanmean(np.abs(said[h] - then[h])[(then[h] - level >= 100) & (then[h] > line - 400)]) for h in (6, 12)]
    return code, [miss, rows]


def main() -> None:
    whole: dict = {}
    with ProcessPoolExecutor(3) as pool:
        for code, (miss, rows) in pool.map(one, TOWNS):
            print(f"{TOWNS[code][0]:22} error now {miss[0]:.0f}, 6 h {miss[1]:.0f}, 12 h {miss[2]:.0f} cm | " + " | ".join(f"-{s}: {sum(v >= 3 for v in lead)}/{len(lead)}, {false} false" for s, lead, false, _ in rows))
            for s, *rest in rows:
                whole.setdefault(s, []).append(rest)
    for s, rows in whole.items():
        lead = np.concatenate([r[0] for r in rows])
        print(f"alarm {s:3} cm below the flood level: {(lead >= 3).sum()}/{len(lead)} floods, median {np.median(lead):.0f} h, {sum(r[1] for r in rows) / sum(r[2] for r in rows):.2f} false a town a year")


if __name__ == "__main__":
    main()
