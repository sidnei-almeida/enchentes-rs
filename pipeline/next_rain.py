"""How much rain falls on a basin in the next 24 hours, from what is known now.

Weather models know that a storm is coming and often miss the place. Three things correct them: the rain falling
on the basin, the wettest point forecast in the region, and the rain falling around, by distance and direction,
since storms here travel. Tested with the years before each one: around 10% less error for the next 6 hours.
Heat of the days before, pressure, wind and a newer run of the American model were tested too and add almost nothing.
"""
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import QuantileRegressor, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from pipeline.forecast_rain import POINTS
from pipeline.gauge_rain import WRONG_CLOCK

AHEAD = 24
RINGS = ((60, 160), (160, 300), (300, 500))  # km from the basin


def day_before(at: pl.Series, folder: Path = Path("data")) -> np.ndarray:
    """Rain forecast at each of the 20 points, hour by hour, always from runs made a day before: the only one a test may use.

    Mean of the models that exist at each hour: the Japanese since 2018, three more since February 2024.
    The archive in data/ecmwf.parquet must never come in here: it joins the first hours of runs that came later.
    """
    keys = ["lat", "lon", "at"]
    rain = pl.read_parquet(folder / "older-jma.parquet").join(pl.read_parquet(folder / "issued-rain.parquet"), on=keys, how="full", coalesce=True)
    rain = rain.select(*keys, mm=pl.mean_horizontal(pl.exclude(keys)))
    grid = pl.DataFrame({"at": at})
    return np.nan_to_num(np.stack([grid.join(rain.filter(lat=lat, lon=lon), on="at", how="left").sort("at")["mm"].to_numpy().astype(float)
                                   for lat, lon in sorted(POINTS)], 1))


def beside(at: pl.Series, lat: float, lon: float) -> np.ndarray:
    """Mean rain of the gauges around a place, in six directions and three distances; a side without gauges counts as dry."""
    places = pl.read_parquet("data/stations.parquet").select("code", "lat", "lon").unique("code").filter(~pl.col("code").is_in(WRONG_CLOCK))
    places = places.with_columns(x=(pl.col("lon") - lon) * 97, y=(pl.col("lat") - lat) * 111)
    places = places.with_columns(away=(pl.col("x") ** 2 + pl.col("y") ** 2).sqrt(), side=((pl.arctan2("x", "y").degrees() + 360) % 360 // 60).cast(pl.Int32))
    ring = pl.when(False).then(0)
    for i, (near, far) in enumerate(RINGS):
        ring = ring.when(pl.col("away").is_between(near, far, closed="left")).then(i)
    places = places.with_columns(cell=ring * 6 + pl.col("side")).drop_nulls("cell").select("code", "cell")
    rain = pl.scan_parquet("data/hourly.parquet").select("code", "at", "rain").filter(pl.col("rain").is_between(0, 120)).collect()
    mean = rain.join(places, on="code").group_by("at", "cell").agg(pl.col("rain").mean())
    grid = pl.DataFrame({"at": at})
    return np.stack([grid.join(mean.filter(cell=c), on="at", how="left").sort("at")["rain"].fill_null(0).to_numpy() for c in range(6 * len(RINGS))], 1)


class Hours:
    """The hours of a basin as the forecast of rain reads them. Rounded, or a millionth of a millimetre moves an hour to the other side of a split."""

    def __init__(self, rain: np.ndarray, coming: np.ndarray, near: np.ndarray, sides: np.ndarray) -> None:
        self.count, self.here = len(rain), np.arange(len(rain))
        self.fell, self.told, self.points, beyond = (np.vstack([np.zeros((1, v.shape[1])), np.cumsum(np.round(np.nan_to_num(v), 2), 0)])
                                                     for v in (rain[:, None], coming[:, None], near, sides))
        self.now = np.hstack([self.last(self.fell, n) for n in (3, 6, 12, 24, 48)] + [self.last(self.told, 6)] + [self.last(beyond, n) for n in (3, 6)])
        self.stormy = (self.last(self.fell, 24)[:, 0] > 15) | (self.ahead(self.told, 24)[:, 0] > 8) | (self.ahead(self.points, 24).max(1) > 25)
        self.whole = self.here + AHEAD + 1 < self.count

    def last(self, total: np.ndarray, n: int) -> np.ndarray:
        return np.round(total[self.here + 1] - total[np.maximum(self.here + 1 - n, 0)], 2)

    def ahead(self, total: np.ndarray, n: int) -> np.ndarray:  # what was issued the day before reaches 24 hours and no more
        return np.round(total[np.minimum(self.here + 1 + min(n, AHEAD), self.count)] - total[self.here + 1], 2)

    def inputs(self, n: int) -> np.ndarray:
        told, points = self.ahead(self.told, n), self.ahead(self.points, n)
        return np.hstack([told, points.max(1, keepdims=True), self.ahead(self.points, n + 12).max(1, keepdims=True), points.mean(1, keepdims=True), self.now])

    def spread(self, said: dict[int, tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
        """From the rain of the next 3, 6, 12 and 24 hours to the rain of each hour. In calm weather the forecast is enough."""
        middle, high = np.zeros((self.count, AHEAD)), np.zeros((self.count, AHEAD))
        done, start = np.zeros((self.count, 2)), 0
        for n, (mean, top) in said.items():
            both = np.where(self.stormy[:, None], np.column_stack([mean, np.maximum(top, mean)]), self.ahead(self.told, n))
            both = np.maximum(both, done)
            for side, out in enumerate((middle, high)):
                out[:, start:n] = ((both[:, side] - done[:, side]) / (n - start))[:, None]
            done, start = both, n
        return middle, high


def few(x: np.ndarray, mean: np.ndarray) -> np.ndarray:
    return np.column_stack([np.maximum(mean, 0), x[:, 0], x[:, 2], x[:, 5]])


def likely(rain: np.ndarray, coming: np.ndarray, near: np.ndarray, sides: np.ndarray, year: np.ndarray, test_year: int, asked: np.ndarray,
           keep: dict | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Rain of each of the next 24 hours: the likely one, and the one passed by one storm in seven.

    Each year is answered by a fit that did not see it, and the year in test by the years before only.
    `keep` receives what was learned from all the years before the test, for `tell`.
    """
    hours, said = Hours(rain, coming, near, sides), {}
    folds = [*np.unique(year[year < test_year]), test_year]
    for n in (3, 6, 12, 24):
        x, fell = hours.inputs(n), hours.fell
        y = np.where(hours.whole, fell[np.minimum(hours.here + 1 + n, hours.count), 0] - fell[hours.here + 1, 0], np.nan)
        mean = np.zeros(hours.count)
        past = hours.stormy & hours.whole & (year < test_year) & (np.roll(year, -AHEAD) < test_year)
        for fold in folds:
            learn, tell = np.flatnonzero(past & (year != fold))[::2], hours.stormy & (year == fold)
            if len(learn) < 500 or not (tell.any() or (keep is not None and fold == test_year)):
                continue
            trees = HistGradientBoostingRegressor(max_iter=120, learning_rate=0.05, min_samples_leaf=60, l2_regularization=10, max_leaf_nodes=12, max_features=0.5, random_state=0)
            line = make_pipeline(StandardScaler(), Ridge(300))
            trees.fit(x[learn], y[learn]), line.fit(x[learn], y[learn])
            if tell.any():
                mean[tell] = (trees.predict(x[tell]) + line.predict(x[tell])) / 2
        learn = np.flatnonzero(past & (mean != 0))[::3]
        top = QuantileRegressor(quantile=0.85, alpha=0, solver="highs").fit(few(x, mean)[learn], y[learn])
        said[n] = mean, top.predict(few(x, mean))
        if keep is not None:
            keep[n] = trees, line, top
    middle, high = hours.spread(said)
    return middle[asked], high[asked]


def tell(kept: dict, rain: np.ndarray, coming: np.ndarray, near: np.ndarray, sides: np.ndarray, asked: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The same two answers, now, from what was learned."""
    hours, said = Hours(rain, coming, near, sides), {}
    for n, (trees, line, top) in kept.items():
        x = hours.inputs(n)
        mean = np.where(hours.stormy, (trees.predict(x) + line.predict(x)) / 2, 0)
        said[n] = mean, top.predict(few(x, mean))
    middle, high = hours.spread(said)
    return middle[asked], high[asked]
