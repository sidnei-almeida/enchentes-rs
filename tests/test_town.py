"""What is written in the panel and what is drawn on the map are the same places, in every town and at every level."""
import json
from pathlib import Path

import pytest

WEB = Path("web")
TOWN, DRAWN, DEPTH = (json.loads((WEB / f"src/lib/{name}.json").read_text()) for name in ("town", "drawn", "depth"))
KINDS = {"school": ("school",), "health": ("health",), "safety": ("police", "fire"), "public": ("public", "care", "water", "power")}


@pytest.mark.parametrize("slug", sorted(DRAWN))
def test_the_table_counts_the_signs_of_the_map(slug: str) -> None:
    signs = [f["properties"] for f in json.loads((WEB / f"public/map/{slug}/services.json").read_text())["features"]]
    own, row = [s for s in signs if s.get("o") != 0], TOWN[slug]
    assert row["levels"] == DRAWN[slug]["levels"]
    for column, kinds in KINDS.items():
        assert row[column] == [sum(0 < s["l"] <= cm for s in own if s["k"] in kinds) for cm in row["levels"]]
    # Between two levels the table says the next one up: never "none" beside a sign that is under water.
    for cm in range(row["levels"][0], row["levels"][-1] + 1, 10):
        at = next(i for i, level in enumerate(row["levels"]) if level >= cm)
        assert all(row[column][at] >= sum(0 < s["l"] <= cm for s in own if s["k"] in kinds) for column, kinds in KINDS.items())


@pytest.mark.parametrize("slug", sorted(DRAWN))
def test_more_water_never_reaches_less(slug: str) -> None:
    row = TOWN[slug]
    for column in ("home", "firm", "farm", *KINDS):
        assert row[column] == sorted(row[column]) and len(row[column]) == len(row["levels"])
    assert row["home"][-1] <= row["homes"]


def test_nobody_is_named() -> None:
    """A doctor's or a lawyer's office is the name of a person."""
    for slug in DRAWN:
        for f in json.loads((WEB / f"public/map/{slug}/services.json").read_text())["features"]:
            name = f["properties"]["n"].upper()
            assert not any(word in name for word in ("CONSULTORIO", "CONSULTÓRIO", "ADVOCACIA", "ADVOGAD", "RESIDENCIA DE ", "CASA DE LUZ")), name


@pytest.mark.parametrize("slug", sorted(DRAWN))
def test_the_screen_knows_where_the_water_under_the_flood_level_begins(slug: str) -> None:
    lower, levels, facts = DRAWN[slug].get("lower", []), DRAWN[slug]["levels"], DEPTH[slug]
    assert facts.get("low") == (lower[0] if lower else None)  # without it that water is made up, and is not drawn
    assert [*lower, *levels] == sorted({*lower, *levels}) and all(facts["base"] < cm for cm in lower)
    for cm in (*lower, *levels):
        assert (WEB / f"public/map/{slug}/{cm}.json").exists()
