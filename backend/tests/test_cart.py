from collections.abc import Callable

import pytest

from tests.conftest import Clock
from tests.helpers import Api

NewUser = Callable[..., Api]
Edit = Callable[..., None]


def item(dish_id: str, quantity: int = 1) -> dict[str, object]:
    return {"json": {"dish_id": dish_id, "quantity": quantity}}


def test_cart_lifecycle(new_user: NewUser) -> None:
    user = new_user()
    user.add("D0001", 2)
    cart = user.add("D0002")
    assert [(i["dish_id"], i["quantity"]) for i in cart["items"]] == [("D0001", 2), ("D0002", 1)]
    assert cart["subtotal"] == cart["total"] == 343 * 2 + 286
    assert cart["restaurant"]["restaurant_id"] == "R001"
    assert user.add("D0001")["items"][0]["quantity"] == 3

    cart = user.ok("PATCH", "/cart/items/D0001", json={"quantity": 1})
    assert cart["total"] == 343 + 286
    cart = user.ok("DELETE", "/cart/items/D0001")
    assert [i["dish_id"] for i in cart["items"]] == ["D0002"]
    assert user.ok("GET", "/cart") == cart
    assert user.ok("DELETE", "/cart")["items"] == []
    user.add("D0151")  # an emptied cart accepts another restaurant


def test_eta_uses_the_slowest_dish(new_user: NewUser) -> None:
    user = new_user()
    quick = user.add("D0001")["eta_minutes"]  # 10 minutes to prepare
    assert user.add("D0005")["eta_minutes"] == quick + 20  # 30 minutes to prepare


@pytest.mark.parametrize(
    ("profile", "dish_id", "code"),
    [
        ({"diet": "nonveg", "allergens": ["peanuts"]}, "D0010", "ALLERGEN_CONFLICT"),
        ({"diet": "veg", "allergens": ["nuts"]}, "D0003", "ALLERGEN_CONFLICT"),
        ({"diet": "nonveg", "allergens": ["fish"]}, "D0002", "ALLERGEN_UNVERIFIABLE"),
        ({"diet": "veg", "allergens": ["sesame"]}, "D0001", "ALLERGEN_UNVERIFIABLE"),
        ({"diet": "veg"}, "D0002", "DIET_CONFLICT"),
        ({"diet": "eggetarian"}, "D0002", "DIET_CONFLICT"),
        ({"diet": "jain"}, "D0001", "DIET_CONFLICT"),
        ({"diet": "nonveg"}, "D0301", "RESTAURANT_CLOSED"),
        ({"diet": "nonveg"}, "D9999", "NOT_FOUND"),
        ({"diet": "nonveg", "city": "Mumbai"}, "D0001", "OUT_OF_DELIVERY_AREA"),
    ],
)
def test_unsuitable_dishes_cannot_enter_the_cart(
    new_user: NewUser, profile: dict[str, object], dish_id: str, code: str
) -> None:
    user = new_user(**profile)
    user.refused(code, "POST", "/cart/items", **item(dish_id))
    assert user.ok("GET", "/cart")["items"] == []


def test_every_conflict_is_reported_with_the_allergen_first(new_user: NewUser) -> None:
    user = new_user("veg", "Bengaluru", allergens=["egg"])
    error = user.refused("ALLERGEN_CONFLICT", "POST", "/cart/items", **item("D0302"))
    assert error["details"]["all_codes"] == ["ALLERGEN_CONFLICT", "DIET_CONFLICT"]


def test_opening_hours_are_enforced(new_user: NewUser, clock: Clock) -> None:
    user = new_user()
    clock.at(9, 59)
    user.add("D0001")  # for later: nothing can be ordered for now
    error = user.refused("RESTAURANT_CLOSED", "POST", "/orders/preview", json={})
    assert "10:00-23:00" in error["message"]
    clock.at(10)
    user.preview()

    evening = new_user("nonveg", "Mumbai")  # R050 opens 18:00-02:00
    evening.add("D1226")
    evening.refused("RESTAURANT_CLOSED", "POST", "/orders/preview", json={})
    clock.at(1)
    evening.preview()


@pytest.mark.parametrize("quantity", [0, -1, 51, 1.5, "two", None])
def test_bad_quantities(new_user: NewUser, quantity: object) -> None:
    body = {"json": {"dish_id": "D0001", "quantity": quantity}}
    new_user().refused("VALIDATION", "POST", "/cart/items", **body)


def test_repeated_adds_cannot_pass_the_limit(new_user: NewUser) -> None:
    user = new_user()
    user.add("D0001", 50)
    user.refused("VALIDATION", "POST", "/cart/items", **item("D0001"))


def test_one_restaurant_per_cart(new_user: NewUser) -> None:
    user = new_user()
    user.add("D0001")
    user.refused("DIFFERENT_RESTAURANT", "POST", "/cart/items", **item("D0151"))


def test_unavailable_dish(new_user: NewUser, edit: Edit) -> None:
    edit("dishes", "D0001", "is_available", False)
    new_user().refused("DISH_UNAVAILABLE", "POST", "/cart/items", **item("D0001"))


def test_dish_with_unstated_allergens(new_user: NewUser, edit: Edit) -> None:
    edit("dishes", "D0001", "allergens_known", False)
    user = new_user(allergens=["soy"])
    user.refused("ALLERGEN_UNVERIFIABLE", "POST", "/cart/items", **item("D0001"))
    new_user().add("D0001")


def test_items_that_become_unsuitable_are_flagged_and_removable(
    new_user: NewUser, clock: Clock
) -> None:
    user = new_user()
    user.add("D0002")
    user.ok("PATCH", "/me", json={"diet": "veg"})
    clock.at(23, 30)
    codes = {w["code"] for w in user.ok("GET", "/cart")["warnings"]}
    assert codes == {"DIET_CONFLICT", "PREORDER_ONLY"}
    user.refused("DIET_CONFLICT", "PATCH", "/cart/items/D0002", json={"quantity": 2})
    assert user.ok("DELETE", "/cart/items/D0002")["items"] == []


def test_budget_and_high_value_warnings(new_user: NewUser) -> None:
    user = new_user(budget=400)
    assert user.add("D0001")["warnings"] == []
    assert [w["code"] for w in user.add("D0001")["warnings"]] == ["OVER_BUDGET"]
    codes = [w["code"] for w in user.add("D0001", 4)["warnings"]]
    assert codes == ["OVER_BUDGET", "HIGH_VALUE"]


def test_carts_are_private(new_user: NewUser) -> None:
    owner, other = new_user(), new_user()
    owner.add("D0001")
    assert other.ok("GET", "/cart")["items"] == []
    other.refused("NOT_FOUND", "DELETE", "/cart/items/D0001")
    other.refused("NOT_FOUND", "PATCH", "/cart/items/D0001", json={"quantity": 5})
    other.ok("DELETE", "/cart")
    assert owner.ok("GET", "/cart")["items"][0]["quantity"] == 1
