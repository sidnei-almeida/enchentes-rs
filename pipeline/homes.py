"""Where the homes, schools and health units are, from the addresses of the 2022 census (IBGE, CNEFE).

Only the point, the kind and how good the point is are kept: no street, no number, no name.
Reads data/risco/cnefe/<municipality>.zip and writes data/risco/homes.parquet. Run: python -m pipeline.homes
"""
import io
import zipfile
from pathlib import Path

import polars as pl

FOLDER, OUT = Path("data/risco/cnefe"), Path("data/risco/homes.parquet")
KIND = {1: "home", 2: "shelter", 3: "farm", 4: "school", 5: "health", 6: "other", 7: "being built", 8: "church"}


def main() -> None:
    parts = []
    for path in sorted(FOLDER.glob("43*.zip")):
        with zipfile.ZipFile(path) as box:
            text = box.read(next(n for n in box.namelist() if n.endswith(".csv")))
        table = pl.read_csv(io.BytesIO(text), separator=";", infer_schema=False, columns=["LATITUDE", "LONGITUDE", "COD_ESPECIE", "NV_GEO_COORD"])
        parts.append(table.select(pl.lit(path.stem[:7]).alias("town"), lon=pl.col("LONGITUDE").cast(pl.Float64), lat=pl.col("LATITUDE").cast(pl.Float64),
                                  kind=pl.col("COD_ESPECIE").cast(pl.Int32).replace_strict(KIND, default="other"), precision=pl.col("NV_GEO_COORD").cast(pl.Int8)))
    homes = pl.concat(parts)
    homes.write_parquet(OUT)
    pl.Config.set_tbl_rows(30).set_tbl_cols(12)
    print(homes.group_by("town").agg(pl.len(), homes=(pl.col("kind") == "home").sum(), schools=(pl.col("kind") == "school").sum(), health=(pl.col("kind") == "health").sum(),
                                     exact=(pl.col("precision") <= 2).mean().round(3), worst=pl.col("precision").max(), empty=pl.col("lon").null_count()).sort("town"))


if __name__ == "__main__":
    main()
