"""The same forecast on a bad day: late readings, a dead gauge, and the worst floods one by one."""
import sys

import numpy as np
import polars as pl

from pipeline.towns import LEVELS
from research.counting import starts
from research.trial import HOURS, TOWNS, YEARS, predict, score, table


def main() -> None:
    code = sys.argv[1]
    name, above, _, _ = TOWNS[code]
    data, groups = table(code)
    flood = LEVELS[code][2]
    columns = [c for group in ("river", "upstream", "rain") for c in groups[group]]
    late = data.with_columns(pl.col(columns).shift(1))
    near = tuple(c for c in columns if above[-1] in c)
    rain = tuple(groups["rain"])
    usual = [predict(data, columns, h, flood) for h in HOURS]
    print(f"== {name}\n{'as measured':24} {score(data, usual, flood, YEARS[0])}")
    print(f"{'readings 1 h late':24} {score(data, [predict(late, columns, h + 1, flood) for h in HOURS], flood, YEARS[0])}")
    print(f"{'gauge ' + above[-1] + ' dead':24} {score(data, [predict(data, columns, h, flood, dead=near) for h in HOURS], flood, YEARS[0])}")
    print(f"{'no rain readings':24} {score(data, [predict(data, columns, h, flood, dead=rain) for h in HOURS], flood, YEARS[0])}")
    truth = np.nan_to_num(data["truth"].to_numpy().astype(float), nan=-1e9)
    year = data["at"].dt.year().to_numpy()
    events = []
    for hour in starts((truth >= flood) & (year >= YEARS[0]), 72):
        top = hour + int(np.argmax(truth[hour:hour + 96]))
        events.append((truth[top], top))
    for level, top in sorted(events, reverse=True)[:5]:
        said = [f"{h} h before: {f[0][top - h] / 100:5.2f} to {f[1][top - h] / 100:5.2f}" for h, f in zip(HOURS, usual, strict=True)]
        print(f"   {str(data['at'][top])[:16]} peak {level / 100:5.2f} m | {' | '.join(said)}")


if __name__ == "__main__":
    main()
