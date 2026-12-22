from datetime import UTC, datetime, timedelta

import pytest

from app.domain.allergens import normalise_declared
from app.domain.enums import Diet, OrderStatus, VegType
from app.domain.geo import CITY_CENTRES, distance_km, resolve_city, travel_minutes
from app.domain.hours import IST, within_hours
from app.domain.order_state import due_at, ensure_transition
from app.domain.suitability import diet_allows, find_conflicts
from app.errors import DomainError


@pytest.mark.parametrize(
    ("hours", "at", "expected"),
    [
        ("10:00-23:00", "09:59", False),
        ("10:00-23:00", "10:00", True),
        ("10:00-23:00", "22:59", True),
        ("10:00-23:00", "23:00", False),
        ("18:00-02:00", "17:59", False),
        ("18:00-02:00", "18:00", True),
        ("18:00-02:00", "00:30", True),
        ("18:00-02:00", "01:59", True),
        ("18:00-02:00", "02:00", False),
    ],
)
def test_opening_hours(hours: str, at: str, expected: bool) -> None:
    now = datetime.fromisoformat(f"2026-12-21T{at}").replace(tzinfo=IST)
    assert within_hours(hours, now) is expected


def test_hours_are_india_time_whatever_the_server_uses() -> None:
    assert within_hours("10:00-23:00", datetime(2026, 12, 21, 4, 30, tzinfo=UTC))  # 10:00 IST
    assert not within_hours("10:00-23:00", datetime(2026, 12, 21, 18, 0, tzinfo=UTC))  # 23:30 IST


@pytest.mark.parametrize(
    ("diet", "allowed"),
    [
        (Diet.VEG, {"veg", "veg-jain"}),
        (Diet.JAIN, {"veg-jain"}),
        (Diet.EGGETARIAN, {"veg", "veg-jain", "egg"}),
        (Diet.NONVEG, {"veg", "veg-jain", "egg", "nonveg"}),
    ],
)
def test_diets(diet: Diet, allowed: set[str]) -> None:
    kinds = {
        "veg": (VegType.VEG, False),
        "veg-jain": (VegType.VEG, True),
        "egg": (VegType.EGG, False),
        "nonveg": (VegType.NONVEG, False),
    }
    assert {name for name, kind in kinds.items() if diet_allows(diet, *kind)} == allowed


def conflicts(avoid: list[str], has: list[str], known: bool = True, kind: str = "nonveg") -> set:
    found = find_conflicts(
        name="Dish", veg_type=VegType(kind), jain_friendly=False, dish_allergens=has,
        allergens_known=known, diet=Diet.NONVEG, avoid=avoid,
    )  # fmt: skip
    return {c.code.value for c in found}


def test_allergen_conflicts() -> None:
    assert conflicts(["peanut"], ["peanut", "soy"]) == {"ALLERGEN_CONFLICT"}
    assert conflicts(["peanut"], ["soy"]) == set()
    assert conflicts([], ["peanut"]) == set()


def test_unproven_allergens_are_never_safe() -> None:
    assert conflicts(["peanut"], [], known=False) == {"ALLERGEN_UNVERIFIABLE"}
    assert conflicts(["sesame"], []) == {"ALLERGEN_UNVERIFIABLE"}
    assert conflicts([], [], known=False) == set()


def test_fish_is_ruled_out_by_a_vegetarian_label_only() -> None:
    assert conflicts(["fish"], [], kind="nonveg") == {"ALLERGEN_UNVERIFIABLE"}
    assert conflicts(["fish"], [], kind="veg") == set()


def test_declared_allergens() -> None:
    assert normalise_declared(["Nuts", "PEANUTS"]) == ["peanut", "tree_nut"]
    assert normalise_declared(["seafood"]) == ["fish", "shellfish"]
    assert normalise_declared(["none"]) == []


def test_distance_and_travel_time() -> None:
    delhi_mumbai = distance_km(CITY_CENTRES["Delhi"], CITY_CENTRES["Mumbai"])
    assert 1130 < delhi_mumbai < 1170  # about 1,150 km as the crow flies
    assert travel_minutes(0) == 0
    assert travel_minutes(5) == 16  # 5 × 1.3 ÷ 25 × 60 = 15.6, rounded up


def test_city_names() -> None:
    assert resolve_city(" bangalore ") == "Bengaluru"
    with pytest.raises(ValueError):
        resolve_city("Atlantis")


def test_only_listed_transitions_are_allowed() -> None:
    s = OrderStatus
    allowed = {
        (s.PLACED, s.ACCEPTED), (s.ACCEPTED, s.PREPARING), (s.PREPARING, s.OUT_FOR_DELIVERY),
        (s.OUT_FOR_DELIVERY, s.DELIVERED), (s.PLACED, s.CANCELLED), (s.ACCEPTED, s.CANCELLED),
        (s.SCHEDULED, s.ACCEPTED), (s.SCHEDULED, s.CANCELLED),
    }  # fmt: skip
    for current in s:
        for target in s:
            if (current, target) in allowed:
                ensure_transition(current, target)
            else:
                with pytest.raises(DomainError):
                    ensure_transition(current, target)


def test_timetable_ends_on_the_quoted_delivery_time() -> None:
    placed = datetime(2026, 1, 1, tzinfo=UTC)

    def due(status: OrderStatus) -> datetime | None:
        return due_at(status, starts_at=placed, prep_minutes=20, eta_minutes=35, scale=1)

    steps = [due(s) for s in list(OrderStatus)[1:5]]
    assert steps == [placed + timedelta(minutes=m) for m in (1, 2, 20, 35)]
    assert due(OrderStatus.DELIVERED) is None
    assert due(OrderStatus.CANCELLED) is None


def test_a_preorder_reaches_the_kitchen_before_cooking_and_arrives_on_time() -> None:
    cooking = datetime(2026, 1, 1, tzinfo=UTC)
    steps = [
        due_at(s, starts_at=cooking, prep_minutes=20, eta_minutes=35, scale=1, preorder_lead=5)
        for s in (
            OrderStatus.SCHEDULED,
            OrderStatus.ACCEPTED,
            OrderStatus.PREPARING,
            OrderStatus.OUT_FOR_DELIVERY,
        )
    ]
    assert steps == [cooking + timedelta(minutes=m) for m in (-5, 0, 20, 35)]
