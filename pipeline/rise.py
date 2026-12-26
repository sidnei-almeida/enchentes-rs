"""How fast the river rises in each town, from the checked hourly levels of past floods.

data/rise.csv has one row per flood; data/rise-levels.csv has, for each level of data/risk.csv, how many floods reached it and the hours they
took from the official flood level, the usual and the fastest. A flood whose climb the gauge missed counts as a flood, never for its hours.
Speeds are averages of three hours: one late reading makes a single hour look twice as fast. Run: python -m pipeline.rise
"""
from datetime import date, timedelta

import polars as pl

from pipeline.towns import LEVELS

APART, GAP = timedelta(hours=48), 3  # one flood ends after two dry days; silences up to three hours are bridged
# Peaks levelled by the Survey after the water took the gauge (notes 24429 and 24939.13)
PEAKS = {("86510000", date(2023, 9, 4)): 2611, ("86510000", date(2024, 5, 1)): 2600, ("86720000", date(2024, 4, 30)): 2314, ("86879300", date(2024, 4, 30)): 3367,
         ("87170000", date(2024, 4, 30)): 1751, ("87270000", date(2024, 4, 30)): 1002, ("87160000", date(2024, 4, 30)): 1078}


def levels(gauge: str) -> pl.DataFrame:
    """One row an hour (`at`, `cm`), empty where the gauge was silent for longer than GAP."""
    q = pl.read_parquet("data/hourly.parquet").filter(pl.col("code").cast(pl.String) == gauge).select("at", cm="truth").sort("at").upsample("at", every="1h")
    q = q.with_columns(long=pl.len().over(pl.col("cm").is_null().rle_id()), line=pl.col("cm").interpolate())
    return q.select("at", cm=pl.when(pl.col("cm").is_null() & (pl.col("long") <= GAP)).then("line").otherwise("cm"))


def floods(gauge: str, level: pl.DataFrame, alert: int, flood: int) -> list[tuple[dict, pl.DataFrame]]:
    wet, out = level.filter(pl.col("cm") >= flood).with_columns(n=(pl.col("at").diff() > APART).fill_null(False).cum_sum()), []
    for _, one in wet.group_by(["n"], maintain_order=True):
        start, top = one["at"][0], one["cm"].max()
        peak = one.filter(pl.col("cm") == top)["at"][0]
        known = next((cm for (code, day), cm in PEAKS.items() if code == gauge and abs((start.date() - day).days) <= 3), 0)
        alive = level.filter(pl.col("at").is_between(peak, peak + timedelta(hours=GAP)))["cm"].null_count() == 0 and known <= top + 10
        climb = level.filter(pl.col("at").is_between(start - timedelta(hours=24), peak))
        calm = level.filter(pl.col("at").is_between(start - timedelta(hours=96), start, closed="left") & (pl.col("cm") < alert))
        seen = climb["cm"].null_count() == 0 and climb.height > 24
        out.append(({
            "start": start, "peak_cm": max(top, known), "seen": seen, "hours_to_peak": (peak - start).total_seconds() / 3600 if seen and alive else None,
            "alert_to_flood": (start - calm["at"][-1]).total_seconds() / 3600 - 1 if seen and calm.height else None,
            "cm_per_hour": climb.select((pl.col("cm") - pl.col("cm").shift(3)).max() / 3).item() if seen else None,
        }, one))
    return out


def main() -> None:
    risk, rows, steps = pl.read_csv("data/risk.csv", schema_overrides={"gauge": pl.String}), [], []
    for (town, gauge), homes in risk.group_by(["town", "gauge"], maintain_order=True):
        _, alert, flood = LEVELS[gauge]
        past = floods(gauge, levels(gauge), alert, flood)
        rows += [{"town": town, "gauge": gauge, **facts} for facts, _ in past]
        for level in homes.filter(pl.col("level") >= flood)["level"]:
            reached = [(facts, one) for facts, one in past if facts["peak_cm"] >= level]
            hours = pl.Series([(one.filter(pl.col("cm") >= level)["at"][0] - facts["start"]).total_seconds() / 3600 for facts, one in reached if facts["seen"] and one["cm"].max() >= level], dtype=pl.Float64)
            steps.append({"town": town, "gauge": gauge, "level": level, "floods": len(reached), "timed": len(hours), "hours": hours.median(), "hours_fastest": hours.min()})
    table, by_level = pl.DataFrame(rows, infer_schema_length=None), pl.DataFrame(steps, infer_schema_length=None)
    table.write_csv("data/rise.csv")
    by_level.write_csv("data/rise-levels.csv")
    pl.Config.set_tbl_rows(20).set_tbl_cols(20).set_tbl_width_chars(200)
    print(table.group_by("town", maintain_order=True).agg(since=pl.col("start").min().dt.year(), floods=pl.len(), timed=pl.col("seen").sum(), alert_to_flood=pl.col("alert_to_flood").median(), least=pl.col("alert_to_flood").min(),
        to_peak=pl.col("hours_to_peak").median(), cm_h=pl.col("cm_per_hour").median().round(0), cm_h_max=pl.col("cm_per_hour").max().round(0)))
    for (town,), q in by_level.group_by(["town"], maintain_order=True):
        print(town, [(r["level"], r["floods"], r["hours"], r["hours_fastest"]) for r in q.filter(pl.col("floods") > 0).iter_rows(named=True)][::2])


if __name__ == "__main__":
    main()
