import copy
import json
from typing import Any

import pytest
from sqlalchemy import Connection, func, select, text, update

from app.domain.allergens import is_verifiable, normalise_allergen
from app.domain.untrusted_text import injection_signals
from app.ingest.pipeline import Dataset, import_dataset, render_markdown
from app.models import Dish, DishAllergen, Restaurant
from tests.conftest import DATA_DIR


def changed(dataset: Dataset, index: int = 0, **fields: Any) -> Dataset:
    """The real dataset with one dish edited."""
    altered = copy.deepcopy(dataset)
    altered.dishes[index].update(fields)
    return altered


def test_every_record_is_imported_unchanged(conn: Connection) -> None:
    source = json.loads((DATA_DIR / "restaurants.json").read_text())
    stored = {r.id: r._mapping for r in conn.execute(select(Restaurant.__table__))}
    assert len(source) == len(stored) == 120
    for row in source:
        assert {k: stored[row["id"]][k] for k in row} == row

    allergens: dict[str, set[str]] = {}
    for dish_id, code in conn.execute(select(DishAllergen.dish_id, DishAllergen.allergen_code)):
        allergens.setdefault(dish_id, set()).add(code)
    source = json.loads((DATA_DIR / "dishes.json").read_text())
    stored = {r.id: r._mapping for r in conn.execute(select(Dish.__table__))}
    assert len(source) == len(stored) == 3000
    for row in source:
        expected = set(row.pop("allergens"))
        assert allergens.get(row["id"], set()) == expected
        assert {k: stored[row["id"]][k] for k in row} == row


def test_every_restaurant_has_25_dishes(conn: Connection) -> None:
    counts = conn.scalars(select(func.count()).select_from(Dish).group_by(Dish.restaurant_id))
    assert set(counts) == {25}


def test_reimport_is_idempotent(conn: Connection, dataset: Dataset) -> None:
    first = import_dataset(conn, dataset)
    second = import_dataset(conn, dataset)
    assert first == second
    assert second.database_totals["dishes"] == 3000


def test_reimport_restores_source_values_but_keeps_operational_flags(
    conn: Connection, dataset: Dataset
) -> None:
    conn.execute(update(Dish).where(Dish.id == "D0001").values(price=1, is_available=False))
    import_dataset(conn, dataset)
    row = conn.execute(select(Dish.price, Dish.is_available).where(Dish.id == "D0001")).one()
    assert row == (343, False)


def test_removed_allergen_disappears_on_reimport(conn: Connection, dataset: Dataset) -> None:
    import_dataset(conn, changed(dataset, 2, allergens=["gluten"]))
    codes = conn.scalars(select(DishAllergen.allergen_code).where(DishAllergen.dish_id == "D0003"))
    assert list(codes) == ["gluten"]


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"price": 0}, "price"),
        ({"price": "343"}, "price"),
        ({"rating": 5.1}, "rating"),
        ({"prep_minutes": -1}, "prep_minutes"),
        ({"spice_level": 6}, "spice_level"),
        ({"veg_type": "vegan"}, "veg_type"),
        ({"restaurant_id": "R999"}, "R999"),
        ({"id": "D0002"}, "duplicate id"),
        ({"allergens": ["mystery"]}, "mystery"),
        ({"veg_type": "egg", "jain_friendly": True}, "jain_friendly"),
        ({"surprise": 1}, "surprise"),
    ],
)
def test_bad_record_is_rejected_with_a_reason(
    conn: Connection, dataset: Dataset, fields: dict[str, Any], reason: str
) -> None:
    report = import_dataset(conn, changed(dataset, **fields))
    assert report.accepted["dishes"] == 2999
    assert len(report.rejected) == 1
    assert reason in report.rejected[0].reason
    assert "| Record | Reason |" in render_markdown(report)


def test_allergen_spelling_is_corrected_and_reported(conn: Connection, dataset: Dataset) -> None:
    report = import_dataset(conn, changed(dataset, allergens=["Peanuts"]))
    assert [i.record for i in report.corrected] == ["D0001"]
    codes = conn.scalars(select(DishAllergen.allergen_code).where(DishAllergen.dish_id == "D0001"))
    assert list(codes) == ["peanut"]


@pytest.mark.parametrize("missing", ["absent", "null"])
def test_missing_allergens_are_not_read_as_allergen_free(
    conn: Connection, dataset: Dataset, missing: str
) -> None:
    altered = changed(dataset, allergens=None)
    if missing == "absent":
        del altered.dishes[0]["allergens"]
    report = import_dataset(conn, altered)
    assert conn.scalar(select(Dish.allergens_known).where(Dish.id == "D0001")) is False
    assert any(i.record == "D0001" for i in report.warnings)


def test_descriptions_with_instructions_are_exactly_the_flagged_ones(conn: Connection) -> None:
    flagged = set(
        conn.scalars(select(Restaurant.id).where(text("jsonb_array_length(description_flags) > 0")))
    )
    # Every ordinary description is one sentence in a fixed form; anything longer is an addition.
    unusual = set(
        conn.scalars(select(Restaurant.id).where(~Restaurant.description.endswith("cooked fresh.")))
    )
    assert flagged == unusual
    assert len(flagged) == 8


def test_injection_flags_ignore_ordinary_text() -> None:
    assert injection_signals("Family recipes, slow cooked. Ask for the chef's special.") == []


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("peanuts", "peanut"),
        (" Tree nuts ", "tree_nut"),
        ("tree-nut", "tree_nut"),
        ("Milk", "dairy"),
    ],
)
def test_allergen_normalisation(raw: str, code: str) -> None:
    assert normalise_allergen(raw) == code


def test_unlabelled_allergen_is_kept_but_not_verifiable() -> None:
    assert normalise_allergen("Fish") == "fish"
    assert not is_verifiable("fish")
    with pytest.raises(ValueError):
        normalise_allergen("  ")
