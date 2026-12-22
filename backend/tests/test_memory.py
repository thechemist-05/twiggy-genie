"""Order memory, and suggestions by time of day and weather."""

import json
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import httpx2
import pytest

from app.domain.mealtimes import _BY_PERIOD, _BY_WEATHER
from app.schemas import WeatherView
from app.services import weather
from tests.conftest import DATA_DIR, Clock
from tests.helpers import Api, Chat, ScriptedModel

NewUser = Callable[..., Api]
DISHES = json.loads((DATA_DIR / "dishes.json").read_text())


def order(user: Api, clock: Clock, *items: tuple[str, int]) -> str:
    clock.now += timedelta(minutes=1)
    for dish_id, quantity in items:
        user.add(dish_id, quantity)
    placed: str = user.place(user.preview()["confirmation_id"])["order_id"]
    return placed


def usuals(user: Api) -> dict[str, Any]:
    return {u["restaurant_id"]: u for u in user.ok("GET", "/me/memory")["usuals"]}


def basket(usual: dict[str, Any]) -> list[tuple[str, int]]:
    return [(i["dish_id"], i["quantity"]) for i in usual["items"]]


def test_nothing_is_remembered_without_orders(new_user: NewUser) -> None:
    user = new_user()
    user.add("D0001")
    user.preview()
    assert user.ok("GET", "/me/memory") == {"enabled": True, "usuals": []}


def test_the_usual_is_the_most_frequent_basket(new_user: NewUser, clock: Clock) -> None:
    user, other = new_user(), new_user()
    order(user, clock, ("D0001", 1))
    order(user, clock, ("D0001", 1))
    order(user, clock, ("D0002", 2))
    cancelled = order(user, clock, ("D0003", 1))
    user.ok("POST", f"/orders/{cancelled}/cancel")
    usual = usuals(user)["R001"]
    assert (basket(usual), usual["times_ordered"], usual["problems"]) == ([("D0001", 1)], 3, [])
    assert usuals(other) == {}


def test_order_the_usual_again(new_user: NewUser, clock: Clock) -> None:
    user = new_user()
    order(user, clock, ("D0001", 2), ("D0002", 1))
    cart = user.ok("POST", "/me/memory/usuals/R001/cart")
    assert {i["dish_id"]: i["quantity"] for i in cart["items"]} == {"D0001": 2, "D0002": 1}
    user.ok("POST", "/me/memory/usuals/R001/cart")  # pressing twice does not double it
    assert user.ok("GET", "/cart")["items"][0]["quantity"] == 2
    new_user().refused("NOT_FOUND", "POST", "/me/memory/usuals/R001/cart")


def test_the_usual_obeys_todays_rules(new_user: NewUser, clock: Clock) -> None:
    user = new_user()
    order(user, clock, ("D0010", 1))  # lemon rice, contains peanut
    user.ok("PATCH", "/me", json={"allergens": ["peanut"]})
    assert "contains peanut" in usuals(user)["R001"]["problems"][0]
    user.refused("ALLERGEN_CONFLICT", "POST", "/me/memory/usuals/R001/cart")
    assert user.ok("GET", "/cart")["items"] == []


def test_edit_forget_and_switch_off(new_user: NewUser, clock: Clock) -> None:
    user = new_user()
    order(user, clock, ("D0001", 1))
    path = "/me/memory/usuals/R001"
    user.ok("PUT", path, json={"items": [{"dish_id": "D0002", "quantity": 3}]})
    assert (basket(usuals(user)["R001"]), usuals(user)["R001"]["edited"]) == ([("D0002", 3)], True)
    user.refused("VALIDATION", "PUT", path, json={"items": [{"dish_id": "D0301"}]})

    assert user.ok("DELETE", path)["usuals"] == []
    assert len(user.ok("GET", "/orders")) == 1  # the history itself is kept
    order(user, clock, ("D0001", 1))
    assert basket(usuals(user)["R001"]) == [("D0001", 1)]  # the old edit is gone too

    assert user.ok("PATCH", "/me/memory", json={"enabled": False}) == {
        "enabled": False, "usuals": []}  # fmt: skip
    user.refused("NOT_FOUND", "POST", f"{path}/cart")
    assert len(user.ok("PATCH", "/me/memory", json={"enabled": True})["usuals"]) == 1


def test_genie_is_told_only_the_real_usual(
    server: str, token: Callable[..., str], model: ScriptedModel
) -> None:
    fresh = Chat(server, token(), model)
    fresh.say("my usual please", "You have no usual order yet.")
    assert '"usual_orders": []' in model.seen[0][0]
    regular = Chat(server, token(), model)
    regular.say("a dosa", [("add_to_cart", {"dish_id": "D0001"}), ("preview_order", {})], "Here.")
    regular.say("yes, place the order")
    regular.say("my usual from Chaat Hub 1?", "One Mysore Masala Dosa?")
    assert '"items": ["1 x Mysore Masala Dosa (D0001)"], "times_ordered": 1' in model.seen[0][0]
    assert '"weather": "unknown"' in model.seen[0][0]


# --- Suggestions ---


def test_every_idea_is_a_dish_on_some_menu() -> None:
    names = " | ".join(d["name"] for d in DISHES)
    for ideas in (*_BY_PERIOD.values(), *_BY_WEATHER.values()):
        assert all(idea in names for idea in ideas)


@pytest.mark.parametrize(
    ("hour", "period"),
    [(10, "breakfast"), (13, "lunch"), (17, "evening snacks"), (20, "dinner"), (0, "late night")],
)
def test_suggestions_follow_the_clock_and_the_profile(
    new_user: NewUser, clock: Clock, hour: int, period: str
) -> None:
    clock.at(hour)
    user = new_user(diet="jain", allergens=["dairy"], city="Mumbai", budget=300)
    result = user.ok("GET", "/suggestions")
    assert (result["period"], result["weather"]) == (period, None)
    for d in result["dishes"]:
        assert d["jain_friendly"]
        assert "dairy" not in d["allergens"]
        assert d["price"] <= 300
        assert any(idea in d["name"] for idea in _BY_PERIOD[period])
    if hour in (13, 17, 20):
        assert result["dishes"]


def test_rain_changes_the_suggestions(new_user: NewUser, monkeypatch: pytest.MonkeyPatch) -> None:
    rain = WeatherView(temperature_c=24, kind="rain")
    monkeypatch.setattr(weather, "current", lambda _: rain)
    result = new_user().ok("GET", "/suggestions")
    assert result["weather"]["kind"] == "rain"
    assert "Vada Pav" in result["dishes"][0]["name"]


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ({"current": {"temperature_2m": 36.6, "weather_code": 0}}, (37, "hot")),
        ({"current": {"temperature_2m": 36.6, "weather_code": 63}}, (37, "rain")),
        ({"current": {"temperature_2m": 25, "weather_code": 3}}, (25, None)),
        ({"current": {}}, None),
        ({"error": True}, None),
        (None, None),
    ],
)
def test_weather_is_real_or_absent(
    monkeypatch: pytest.MonkeyPatch, reply: Any, expected: tuple[int, str | None] | None
) -> None:
    calls = []

    def get(url: str, **_: Any) -> httpx2.Response:
        calls.append(url)
        if reply is None:
            raise httpx2.ConnectError("no route")
        return httpx2.Response(200, json=reply, request=httpx2.Request("GET", url))

    weather.forget()
    monkeypatch.setattr("app.services.weather.get_settings", lambda: type("S", (), {
        "weather_url": "https://weather.invalid"}))  # fmt: skip
    monkeypatch.setattr("app.services.weather.httpx2.get", get)
    for _ in range(2):
        found = weather.current("Pune")
        assert (found and (found.temperature_c, found.kind)) == expected
    assert len(calls) == 1  # kept, whether it worked or not
    weather.forget()
