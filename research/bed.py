"""Does it help to tell old readings as the gauge reads them today? See pipeline/bed.py.

Fits the physical models of the gauges whose bed moved, for the years of test after it moved, on the bed of then.
Run: python -m research.bed <gauge> <year> <raw or bed>         (writes data/bed/<gauge>-<year>-<raw or bed>.npz)
     python -m research.bed <gauge> <year> <raw or bed> trees   (then the trees: data/bed/said-<...>.npz)
"""
import sys
from pathlib import Path

import numpy as np

from pipeline.bed import moved
from research import hybrid, physical, river
from research.trial import HOURS


def trees(code: str, year: int, kind: str) -> None:
    """The same as research/hybrid.py for one year, on the bed asked."""
    bed = year if kind == "bed" else None
    own = Path(f"data/bed/{code}-{year}-{'bed' if moved(code, bed) else 'raw'}.npz")
    if own.exists():
        with np.load(own) as saved:
            flood, before = ({f"past|{year}|{k.split('|')[1]}": saved[k] for k in saved if k.startswith(part)} for part in ("river", "physical"))
    else:  # only a gauge upstream moved: its own models stay
        flood, before = np.load(f"data/river-{code}.npz"), np.load(f"data/physical-{code}.npz")
    town, out = hybrid.Town(code, flood, before, bed), {}
    for hours in HOURS:
        truth = town.data["truth"].shift(-hours).to_numpy().astype(float)
        rises, likely = town.flood(year, hours)
        more, start = np.hstack([town.x, rises, town.coming]), np.where(np.isnan(town.now), np.nan, likely)
        said = {}
        for name, x, base in (("+ physical", np.hstack([town.x, town.physical(year, hours)]), town.now), ("+ river", more, town.now), ("river + trees", more, start)):
            test, middle, high = hybrid.fit((x, base, truth, town.year, year, town.line, town.gauges, None))
            said[name] = np.full((2, len(town.now)), np.nan)
            said[name][:, test] = middle, high
        said["together"] = np.fmax((said["+ river"] + said["river + trees"]) / 2, said["+ physical"])
        out |= {f"{name}|{hours}": pair[:, town.year == year] for name, pair in said.items()}
    np.savez(f"data/bed/said-{code}-{year}-{kind}.npz", **out)
    print(code, year, kind, "trees done", flush=True)


def main() -> None:
    code, year, bed = sys.argv[1], int(sys.argv[2]), int(sys.argv[2]) if sys.argv[3] == "bed" else None
    if "trees" in sys.argv:
        return trees(code, year, sys.argv[3])
    Path("data/bed").mkdir(exist_ok=True)
    _, flood, miss = river.one((code, year), bed=bed)
    _, before = physical.one((code, "past", year), bed=bed)
    np.savez_compressed(f"data/bed/{code}-{year}-{sys.argv[3]}.npz", **{f"river|{k}": v for k, v in flood.items()}, **{f"physical|{k}": v for k, v in before.items()})
    print(code, year, sys.argv[3], f"miss {miss:.0f} cm")


if __name__ == "__main__":
    main()
