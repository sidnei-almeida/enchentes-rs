"""The models that forecast from now on: the recipe that was examined, learned from every year there is.

One file per town in data/final, read by pipeline/live.py. Nothing here is judged; the exams are in research/hybrid.py
and research/blind.py, where each year is forecast only from the ones before.
Run: python -m research.final [processes] [again] [gauge ...], where again keeps the physical models and learns only the rest.
"""
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from pipeline.bed import known, moved
from research import blind, hybrid, physical, river
from research.trial import TOWNS

NEXT = 2027  # the first year that is not in the data
OUT = Path("data/final")
AHEAD = (6, 12)


def water(code: str) -> tuple[str, dict]:
    """The two physical models and the rain to come."""
    rain, bed = {}, known(code, NEXT)
    _, said, _ = river.one((code, NEXT), rain, bed)
    _, first = physical.one((code, "past", NEXT), bed)
    _, land = physical.load(code, bed)
    first = rounded(land, first)
    curve = river.Curve(code, range(2018, NEXT), float(land.area.sum()), moved(code, bed))
    kept = {"rain": rain, "curve": curve, "river": said, "physical": first}
    (OUT / f"water-{code}.pkl").write_bytes(pickle.dumps(kept))
    return code, kept


def rounded(land: physical.Watershed, first: dict) -> dict:
    """What the first physical model says with its numbers as they are kept, which is how the live forecast will have them."""
    said = physical.speak(land, first["p"].astype(float), first["line"].astype(float))
    return first | {k: v.astype(np.float32) for k, v in said.items()}


def again(code: str) -> tuple[str, dict]:
    kept = pickle.loads((OUT / f"water-{code}.pkl").read_bytes())
    kept["physical"] = rounded(physical.load(code, known(code, NEXT))[1], kept["physical"])
    (OUT / f"water-{code}.pkl").write_bytes(pickle.dumps(kept))
    return code, kept


def inputs(town: hybrid.Town, hours: int) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """What each kind of tree reads for a forecast some hours ahead, and the level it starts from."""
    rises, likely = town.flood(NEXT, hours)
    more = np.hstack([town.x, rises, town.coming])
    return {"+ physical": (np.hstack([town.x, town.physical(NEXT, hours)]), town.now), "+ river": (more, town.now),
            "river + trees": (more, np.where(np.isnan(town.now), np.nan, likely))}


def learn(job: tuple) -> object:
    kind, given = job
    return (hybrid.learn if kind == "sees" else blind.learn)(*given)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    towns = [code for code in TOWNS if code in sys.argv] or list(TOWNS)
    models: dict = {code: {} for code in towns}
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 5) as pool:
        kept = dict(pool.map(again if "again" in sys.argv else water, towns))
        jobs = {}
        for code in towns:
            town = hybrid.Town(code, bed=known(code, NEXT))
            town.river, town.before = ({f"past|{NEXT}|{k}": v for k, v in kept[code][part].items()} for part in ("river", "physical"))
            for hours in AHEAD:
                truth = np.append(town.level[hours:], np.full(hours, np.nan))
                for name, (x, base) in inputs(town, hours).items():
                    jobs[code, name, hours] = pool.submit(learn, ("sees", (x, base, truth, town.year, NEXT, town.line, town.gauges)))
            view = blind.View(town, NEXT)
            for hours in blind.AHEAD:
                truth = np.append(town.level[hours:], np.full(hours, np.nan))
                jobs[code, "blind", hours] = pool.submit(learn, ("blind", (view.x, view.now, view.rise, view.alone, view.base(hours), truth, town.year, NEXT, town.line, view.gauges)))
        for (code, name, hours), job in jobs.items():
            models[code][name, hours] = job.result()
    for code in towns:
        numbers = {"river": kept[code]["river"]["p"], "physical": kept[code]["physical"]["p"], "line": kept[code]["physical"]["line"]}
        (OUT / f"{code}.pkl").write_bytes(pickle.dumps({"numbers": numbers, "rain": kept[code]["rain"], "curve": kept[code]["curve"], "models": models[code]}))
        print(TOWNS[code][0], len(models[code]), "models", (OUT / f"{code}.pkl").stat().st_size // 1000, "kB")


if __name__ == "__main__":
    main()
