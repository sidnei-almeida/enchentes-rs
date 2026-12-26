"""The forecast of a town whose own gauge went silent, which happens in the worst floods.

The other gauges, the rain and the physical model go on; of the town only the last level seen and how long ago.
It learns on hours whose gauge was well, as if it had been silent for a time drawn by lot, and is examined twice:
  - with the gauge switched off for 3, 6, 12, 24 hours or for good, in years not yet seen;
  - on silences that were real, judged by the readings that only the bulletins of the survey kept (pipeline/official.py).
Needs research/river.py. Writes data/blind-<gauge>.npz. Run: python -m research.blind [processes] [gauge ...]
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta

import numpy as np
import polars as pl

from pipeline.bed import known
from research.counting import floods, leads, wrong
from research.hybrid import Model, Town
from research.trial import TOWNS

AHEAD = (0, 6, 12)  # 0 is where the river is now
SILENCES = {"3 h": 3, "6 h": 6, "12 h": 12, "24 h": 24, "for good": -1}
LONGEST = 72  # hours; older than this, the last level says nothing


def last_seen(now: np.ndarray, rise: np.ndarray, alone: np.ndarray, silent: np.ndarray) -> np.ndarray:
    """What is still known of the town when its gauge spoke for the last time `silent` hours ago; -1 is never."""
    at = np.arange(len(now)) - silent
    heard = (silent >= 0) & (silent <= LONGEST) & (at >= 0)
    at = np.where(heard, at, 0)
    last = np.where(heard, now[at], np.nan)
    off = last - alone[at]  # how far the physical model was from the river then
    age = np.where(heard, silent, LONGEST).astype(float)
    return np.column_stack([last, off, off * np.exp(-age / 6), off * np.exp(-age / 24), np.where(heard, rise[at], np.nan), alone - last, np.log1p(age)])


def since(now: np.ndarray) -> np.ndarray:
    """Hours since the gauge was last heard; -1 before the first time."""
    here = np.arange(len(now))
    last = np.maximum.accumulate(np.where(np.isfinite(now), here, -1))
    return np.where(last < 0, -1, here - last)


class View:
    """What is left to read of a town whose gauge went silent."""

    def __init__(self, town: Town, year: int) -> None:
        own = [i for i, name in enumerate(town.columns) if town.code in name]
        keep = [i for i in range(town.x.shape[1]) if i not in own]
        place = {old: new for new, old in enumerate(keep)}
        self.gauges = [[place[i] for i in columns if i in place] for columns in town.gauges]
        self.now, self.rise = town.now, town.x[:, town.columns.index(f"rise{town.code}_3")]
        self.said = {k: town.river[f"past|{year}|{k}"].astype(float) for k in ("now", *(f"blind_{w}{e}" for w in ("h6", "h12", "top") for e in ("", "f", "m", "k")))}
        self.alone = self.said["now"]
        self.x = np.hstack([town.x[:, keep], np.column_stack([self.alone, *(v - self.alone for k, v in self.said.items() if k != "now")]), town.coming])

    def base(self, hours: int) -> np.ndarray:
        return self.said[f"blind_h{hours}m"] if hours else self.alone


def learn(x: np.ndarray, now: np.ndarray, rise: np.ndarray, alone: np.ndarray, base: np.ndarray, truth: np.ndarray, year: np.ndarray,
          test_year: int, flood: int, gauges: list[list[int]]) -> Model:
    dice, change = np.random.default_rng(0), truth - base
    drawn = np.where(dice.random(len(now)) < 0.15, -1, np.exp(dice.uniform(0, np.log(LONGEST), len(now))).astype(int))
    asked = np.hstack([x, last_seen(now, rise, alone, drawn)])
    busy = np.nan_to_num(x).max(1)
    train = np.isfinite(change) & (year < test_year)
    train &= (busy > np.quantile(busy[year < test_year], 0.5)) | (truth > flood - 300)
    weight = 1 + 4 * (truth > flood - 300) + 4 * (np.nan_to_num(np.abs(change)) > 300)
    return Model(asked, change, train, weight, gauges, [*gauges, list(range(x.shape[1], x.shape[1] + 6))], dice)


def silence(now: np.ndarray) -> np.ndarray:
    """How long the gauge has been silent; -1 is never heard."""
    ago = since(now)
    return np.where(ago < 0, -1, np.maximum(ago, 1))


def fit(job: tuple) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    x, now, rise, alone, base, truth, year, test_year, flood, gauges = job
    model = learn(x, now, rise, alone, base, truth, year, test_year, flood, gauges)
    test, out = np.flatnonzero(year == test_year), {}
    for name, hours in {**SILENCES, "real": None}.items():
        silent = silence(now) if hours is None else np.where(since(now) < 0, -1, hours)
        out[name] = model(np.hstack([x, last_seen(now, rise, alone, silent)])[test], base[test])
    return test, out


def main() -> None:
    towns, jobs = {code: Town(code) for code in TOWNS if len(sys.argv) < 3 or code in sys.argv[2:]}, {}
    with ProcessPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 5) as pool:
        for code, town in towns.items():
            for year in town.years:
                bed = known(code, year)
                town = Town(code, bed=bed) if bed else towns[code]
                view = View(town, year)
                for hours in AHEAD:
                    truth = np.append(town.level[hours:], np.full(hours, np.nan))
                    jobs[code, year, hours] = pool.submit(fit, (view.x, view.now, view.rise, view.alone, view.base(hours), truth, town.year, year, town.line, view.gauges))
        answers = {key: job.result() for key, job in jobs.items()}
    bulletins = pl.read_parquet("data/official.parquet").filter(pl.col("how").is_in(["gauge", "observer"]), pl.col("at").dt.minute() == 0).unique(["code", "at"]).sort("code", "at")
    whole, real = {}, []
    for code, town in towns.items():
        kept = {f"{name}|{h}": np.full((2, len(town.now)), np.nan, np.float32) for name in (*SILENCES, "real") for h in AHEAD}
        for (place, _, hours), (test, out) in answers.items():
            if place == code:
                for name, pair in out.items():
                    kept[f"{name}|{hours}"][:, test] = pair
        np.savez_compressed(f"data/blind-{code}.npz", **kept)
        with np.load(f"data/hybrid-{code}-past.npz") as saved:
            sighted = {h: saved[f"together|{h}"] for h in (6, 12)}
        tested = np.isin(town.year, town.years)
        seen = np.where(tested, town.level, np.nan)
        hits = floods(seen, town.line)[0]
        for name in ("sees", *SILENCES):
            pairs = sighted if name == "sees" else {h: kept[f"{name}|{h}"] for h in (6, 12)}
            errors = []
            for h in (6, 12):
                then = np.append(town.level[h:], np.full(h, np.nan))
                rising = tested & (then - town.level >= 100) & (then > town.line - 400) & np.isfinite(sighted[h][0])
                errors.append(np.abs(pairs[h][0] - then)[rising])
            high_water = tested & (town.level > town.line - 200)
            errors.append(np.abs(kept[f"{name}|0"][0] - town.level)[high_water] if name != "sees" else np.zeros(1))
            alarm = np.logical_or.reduce([np.nan_to_num(pairs[h][0], nan=-1e9) >= town.line for h in (6, 12)]) & tested
            lead, false = leads(alarm, hits), wrong(seen, alarm, town.line, 100)[0]
            whole.setdefault(name, []).append((errors, lead, false, len(town.years)))
            print(f"{TOWNS[code][0]:22} {name:9} now {errors[2].mean():4.0f}  6 h {errors[0].mean():4.0f}  12 h {errors[1].mean():4.0f} cm | {sum(v >= 3 for v in lead):2}/{len(hits):<2} floods, {np.median(lead):4.1f} h, {false:2} false")
        clock = town.data["at"].to_list()
        first = clock[0]
        for at, level in bulletins.filter(pl.col("code") == code).select("at", "now").iter_rows():
            i = int((at - first) / timedelta(hours=1))
            if np.isfinite(town.level[i]):
                continue
            row = [TOWNS[code][0], at, level, town.line]
            for h in AHEAD:
                from_here = i - h
                silent = np.isnan(town.now[from_here]) or h == 0
                row += [float((kept[f"real|{h}"] if silent else sighted[h])[0][from_here]), bool(silent)]
            real.append(row)
    print("== all")
    for name, rows in whole.items():
        lead = np.concatenate([r[1] for r in rows])
        now, six, twelve = (np.concatenate([r[0][k] for r in rows]).mean() for k in (2, 0, 1))
        print(f"   {name:9} now {now:4.0f}  6 h {six:4.0f}  12 h {twelve:4.0f} cm | {(lead >= 3).sum()}/{len(lead)} floods, median {np.median(lead):.1f} h, {sum(r[2] for r in rows) / sum(r[3] for r in rows):.2f} false a town a year")
    if not real:  # the survey writes no bulletins about some towns
        return
    table = pl.DataFrame(real, schema=["town", "at", "came", "flood", "now", "blind_now", "said_6h", "blind_6h", "said_12h", "blind_12h"], orient="row")
    if len(sys.argv) < 3:
        table.write_parquet("data/blind-real.parquet")
    print(f"== real silences: {len(table)} readings that only the bulletins have")
    for h in ("now", "said_6h", "said_12h"):
        miss = (table[h] - table["came"]).drop_nans()
        print(f"   {h:9} {len(miss)} said, error {miss.abs().mean():.0f} cm, half within {miss.abs().median():.0f}, bias {miss.mean():+.0f}")


if __name__ == "__main__":
    main()
