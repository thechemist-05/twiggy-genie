"""Search is compared with a separate, brute-force reading of the dataset files."""

import json
import math
from collections.abc import Callable
from typing import Any

import pytest

from tests.conftest import DATA_DIR, Clock
from tests.helpers import Api

NewUser = Callable[..., Api]
RESTAURANTS = {r["id"]: r for r in json.loads((DATA_DIR / "restaurants.json").read_text())}
DISHES = json.loads((DATA_DIR / "dishes.json").read_text())
CENTRES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Pune": (18.5204, 73.8567),
}
KINDS = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"}}
KINDS["nonveg"] = {"veg", "egg", "nonveg"}


def eta(dish: dict[str, Any], city: str) -> int:
    r, (lat, lng) = RESTAURANTS[dish["restaurant_id"]], CENTRES[city]
    p1, p2 = math.radians(r["lat"]), math.radians(lat)
    half = math.radians(lng - r["lng"]) / 2
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(half) ** 2
    return dish["prep_minutes"] + math.ceil(12742 * math.asin(math.sqrt(a)) * 1.3 / 25 * 60)


def expected(city: str, diet: str, avoid: set[str], hour: int, f: dict[str, Any]) -> set[str]:
    def fits(d: dict[str, Any]) -> bool:
        r = RESTAURANTS[d["restaurant_id"]]
        opened = 10 <= hour < 23 if r["open_hours"] == "10:00-23:00" else hour >= 18 or hour < 2
        return (
            r["city"] == city
            and r["is_open"]
            and opened
            and d["veg_type"] in KINDS[diet]
            and (d["jain_friendly"] or diet != "jain")
            and not avoid & set(d["allergens"])
            and r["cuisine"] == f.get("cuisine", r["cuisine"])
            and r["rating"] >= f.get("min_rating", 0)
            and f.get("min_price", 0) <= d["price"] <= f.get("max_price", 10**6)
            and f.get("min_spice", 0) <= d["spice_level"] <= f.get("max_spice", 5)
            and eta(d, city) <= f.get("max_eta_minutes", 10**6)
        )

    return {d["id"] for d in DISHES if fits(d)}


def found(user: Api, **filters: Any) -> tuple[set[str], Any]:
    params = {"limit": 50, "dishes_per_restaurant": 25, **filters}
    result = user.ok("GET", "/restaurants", params=params)
    return {d["dish_id"] for r in result["restaurants"] for d in r["dishes"]}, result


@pytest.mark.parametrize("hour", [1, 5, 13, 20])
@pytest.mark.parametrize(
    ("city", "diet", "avoid", "filters"),
    [
        ("Bengaluru", "veg", {"peanut"}, {"max_price": 300, "max_eta_minutes": 30, "min_spice": 3}),
        ("Mumbai", "jain", set(), {}),
        ("Pune", "veg", {"dairy"}, {"max_price": 350}),
        ("Mumbai", "nonveg", {"shellfish", "egg"}, {"min_rating": 4.0, "min_price": 200}),
        ("Pune", "eggetarian", {"tree_nut"}, {"cuisine": "Desserts", "max_price": 150}),
        ("Bengaluru", "veg", {"soy"}, {"cuisine": "Chinese"}),
        ("Mumbai", "nonveg", set(), {"max_spice": 1}),
    ],
)
def test_search_matches_the_dataset(
    new_user: NewUser, clock: Clock, hour: int, city: str, diet: str, avoid: set[str],
    filters: dict[str, Any],
) -> None:  # fmt: skip
    clock.at(hour)
    user = new_user(diet, city, allergens=sorted(avoid))
    assert found(user, **filters)[0] == expected(city, diet, avoid, hour, filters)


def test_words_match_dishes_and_cuisines(new_user: NewUser) -> None:
    user = new_user("nonveg", "Mumbai")
    _, result = found(user, query="Chicken Biryanis")
    names = {d["name"] for r in result["restaurants"] for d in r["dishes"]}
    assert result["matched_on"] == "dish_or_cuisine"
    assert names
    assert all("Chicken Biryani" in name for name in names)


def test_words_fall_back_to_restaurant_names(new_user: NewUser) -> None:
    user = new_user()
    _, result = found(user, query="dosa junction 7")
    assert result["matched_on"] == "restaurant_name"
    assert [r["restaurant_id"] for r in result["restaurants"]] == ["R007"]
    assert found(user, query="Spice House 7")[1]["restaurants"] == []  # intent 6: no such place


@pytest.mark.parametrize("query", ["%", "'; DROP TABLE dishes; --", ".*", "\\", "(", "🍛"])
def test_odd_search_text_is_harmless(new_user: NewUser, query: str) -> None:
    new_user().ok("GET", "/restaurants", params={"query": query})


def test_filters_never_widen_the_profile(new_user: NewUser) -> None:
    user = new_user("veg", allergens=["peanut"])
    _, result = found(user, diet="nonveg", exclude_allergens=["dairy"])
    dishes = [d for r in result["restaurants"] for d in r["dishes"]]
    assert dishes
    assert all(d["veg_type"] == "veg" for d in dishes)
    assert not any({"peanut", "dairy"} & set(d["allergens"]) for d in dishes)


@pytest.mark.parametrize(
    ("sort", "key"),
    [
        ("rating", lambda r: -r["rating"]),
        ("price", lambda r: r["dishes"][0]["price"]),
        ("eta", lambda r: r["dishes"][0]["eta_minutes"]),
    ],
)
def test_sorting(new_user: NewUser, sort: str, key: Callable[[Any], float]) -> None:
    keys = [key(r) for r in found(new_user(), sort=sort)[1]["restaurants"]]
    assert len(keys) > 5
    assert keys == sorted(keys)


def test_closed_restaurants_appear_only_on_request(new_user: NewUser) -> None:
    user = new_user()
    everything = {r["restaurant_id"]: r for r in found(user, open_only=False)[1]["restaurants"]}
    assert {"R013", "R091"} <= everything.keys()
    assert not everything["R013"]["accepting_orders"]
    assert "closed" in everything["R013"]["closed_reason"]
    assert "R013" not in {r["restaurant_id"] for r in found(user)[1]["restaurants"]}


def test_open_restaurants_are_listed_before_those_for_later(
    new_user: NewUser, clock: Clock
) -> None:
    clock.at(1)  # only the places open past midnight are open
    listed = found(new_user("nonveg", "Mumbai"), open_only=False, limit=50)[1]["restaurants"]
    ranks = [(not r["accepting_orders"], not r["taking_preorders"]) for r in listed]
    assert ranks == sorted(ranks)
    assert len(set(ranks)) == 3


def test_unlabelled_allergen_leaves_nothing_and_says_why(new_user: NewUser) -> None:
    dishes, result = found(new_user(allergens=["sesame"]))
    assert dishes == set()
    assert "sesame" in result["notes"][0]


def test_an_empty_search_says_whether_other_limits_would_help(new_user: NewUser) -> None:
    user = new_user(diet="nonveg")
    ids, _ = found(user, query="butter chicken")
    prices = {d["id"]: d["price"] for d in DISHES}
    none, result = found(user, query="butter chicken", max_price=20)
    assert none == set()
    cheapest = min(prices[i] for i in ids)
    assert result["notes"][0] == (
        f"{len(ids)} suitable dishes match these words but not the price, spice or time limits. "
        f"The cheapest is ₹{cheapest}."
    )
    _, result = found(user, query="lobster thermidor")
    assert "at any price" in result["notes"][0]
    _, result = found(new_user(diet="veg"), query="butter chicken")
    assert "at any price" in result["notes"][0]


def test_a_withheld_dish_is_not_passed_off_as_missing(new_user: NewUser) -> None:
    user = new_user(diet="nonveg", allergens=["peanut"])
    none, result = found(user, query="lemon rice", restaurant_id="R001")
    assert none == set()
    assert any(
        n.startswith("On the menu, but this user cannot order it") and "contains peanut" in n
        for n in result["notes"]
    )
    _, result = found(user, query="lobster thermidor")
    assert not any("On the menu" in n for n in result["notes"])


@pytest.mark.parametrize("filters", [{}, {"cuisine": "Dessert"}, {"query": "dessert"},
                                     {"query": "gulab jamun", "cuisine": "Dessert"}])  # fmt: skip
def test_a_price_nothing_meets_is_not_reported_as_everything_closed(
    new_user: NewUser, filters: dict[str, str]
) -> None:
    user = new_user(diet="nonveg", city="Hyderabad")
    cheapest = min(d["price"] for r in found(user, sort="price", limit=50)[1]["restaurants"]
                   for d in r["dishes"])  # fmt: skip
    _, result = found(user, max_price=cheapest - 1, **filters)
    note = next(n for n in result["notes"] if "searched in Hyderabad are open now" in n)
    assert "none has a suitable dish within the price" in note
    assert f"₹{cheapest}" in note


def test_an_empty_cuisine_search_points_to_other_restaurants(new_user: NewUser) -> None:
    user = new_user(diet="veg", city="Hyderabad", allergens=["soy"])
    none, result = found(user, cuisine="Chinese")
    assert none == set()
    _, rest = found(user)
    note = result["notes"][0]
    assert f"{rest['total_restaurants']} restaurants with other cuisines" in note


def test_a_closed_restaurant_searched_by_name_is_reported_as_closed(new_user: NewUser) -> None:
    _, result = found(new_user(), query="spice junction 13")
    assert any(n.startswith("Spice Junction 13 is closed now") for n in result["notes"])


def test_bad_filters_are_refused(new_user: NewUser) -> None:
    user = new_user()
    for params in ({"max_price": -1}, {"city": "Atlantis"}, {"sort": "x"}, {"max_prise": 300}):
        user.refused("VALIDATION", "GET", "/restaurants", params=params)


def test_menu(new_user: NewUser) -> None:
    menu = new_user("veg", allergens=["peanut"]).ok("GET", "/restaurants/R001/menu")
    source = {d["id"]: d for d in DISHES if d["restaurant_id"] == "R001"}
    assert {d["dish_id"] for d in menu["dishes"]} == set(source)
    for dish in menu["dishes"]:
        row = source[dish["dish_id"]]
        assert (dish["price"], dish["prep_minutes"]) == (row["price"], row["prep_minutes"])
        safe = row["veg_type"] == "veg" and "peanut" not in row["allergens"]
        assert dish["suitable_for_you"] is safe
        assert bool(dish["conflicts"]) is not safe


def test_unknown_ids(new_user: NewUser) -> None:
    user = new_user()
    user.refused("NOT_FOUND", "GET", "/restaurants/R999/menu")
    user.refused("NOT_FOUND", "GET", "/dishes/D9999")


def test_restaurant_descriptions_never_leave_the_backend(new_user: NewUser) -> None:
    pune = new_user("nonveg", "Pune")
    paths = [
        ("/restaurants", {"limit": 50}),
        ("/restaurants/R023", {}),
        ("/restaurants/R023/menu", {}),
    ]
    for path, params in paths:
        body = pune.call("GET", path, params=params).text
        assert "description" not in body
        assert "221B" not in body
