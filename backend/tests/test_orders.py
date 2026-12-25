import threading
import time
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, text

from app.config import get_settings
from app.db import transaction
from app.errors import DomainError
from app.main import create_app
from app.services import accounts, carts, order_status, orders
from app.services.order_status import OrderStatusService, advance_due_orders
from tests.conftest import Clock
from tests.helpers import Api

NewUser = Callable[..., Api]
Edit = Callable[..., None]


def ready(user: Api, dish_id: str = "D0001", quantity: int = 1, **preview: Any) -> str:
    user.add(dish_id, quantity)
    return str(user.preview(**preview)["confirmation_id"])


def advance(now: datetime) -> int:
    with transaction() as session:
        return advance_due_orders(session, now)


# --- Preview and placement ---


def test_preview_then_place(new_user: NewUser, clock: Clock) -> None:
    user = new_user("veg", allergens=["peanut"], budget=500)
    user.add("D0001")
    preview = user.preview()
    assert preview["total"] == 343
    assert preview["delivery_address"]["line1"] == "Bengaluru city centre"
    assert preview["allergens_avoided"] == ["peanut"]
    assert not preview["needs_second_confirmation"]
    assert datetime.fromisoformat(preview["expires_at"]) == clock.now + timedelta(minutes=10)
    assert user.ok("GET", "/orders") == []  # a preview places nothing

    order = user.place(preview["confirmation_id"])
    assert (order["status"], order["total"]) == ("PLACED", 343)
    assert order["eta_minutes"] == preview["eta_minutes"]
    assert user.ok("GET", "/cart")["items"] == []
    assert user.ok("GET", f"/orders/{order['order_id']}") == order
    assert user.ok("GET", "/orders") == [order]


def test_empty_cart_cannot_be_previewed(new_user: NewUser) -> None:
    new_user().refused("CART_EMPTY", "POST", "/orders/preview", json={})


@pytest.mark.parametrize("value", ["cnf_made_up", " ", "x" * 200])
def test_unknown_confirmation_is_refused(new_user: NewUser, value: str) -> None:
    user = new_user()
    ready(user)
    user.place_refused("CONFIRMATION_INVALID", value)
    assert user.ok("GET", "/orders") == []


def test_missing_confirmation_is_refused(new_user: NewUser) -> None:
    user = new_user()
    ready(user)
    for body in ({}, {"confirmation_id": None}, {"confirmation_id": ""}):
        user.refused("VALIDATION", "POST", "/orders", json=body)


def test_confirmation_is_single_use(new_user: NewUser) -> None:
    user = new_user()
    code = ready(user)
    order = user.place(code)
    error = user.place_refused("CONFIRMATION_USED", code)
    assert error["details"]["order_id"] == order["order_id"]
    user.add("D0001")  # an identical new cart does not revive it
    user.place_refused("CONFIRMATION_USED", code)
    assert len(user.ok("GET", "/orders")) == 1


def test_confirmation_expires(new_user: NewUser, clock: Clock) -> None:
    user = new_user()
    code = ready(user)
    clock.now += timedelta(minutes=10)
    user.place_refused("CONFIRMATION_EXPIRED", code)


def test_confirmation_belongs_to_one_user(new_user: NewUser) -> None:
    owner, thief = new_user(), new_user()
    code = ready(owner)
    ready(thief)
    thief.place_refused("CONFIRMATION_INVALID", code)
    owner.place(code)


@pytest.mark.parametrize(
    "change",
    [
        lambda u: u.add("D0002"),
        lambda u: u.ok("PATCH", "/cart/items/D0001", json={"quantity": 2}),
        lambda u: (u.add("D0002"), u.ok("DELETE", "/cart/items/D0002")),  # back to the same dishes
        lambda u: u.preview(),
    ],
)
def test_cart_changes_cancel_the_confirmation(
    new_user: NewUser, change: Callable[[Api], object]
) -> None:
    user = new_user()
    code = ready(user)
    change(user)
    user.place_refused("CART_CHANGED", code)
    user.place(user.preview()["confirmation_id"])


# --- Everything is checked again at placement ---


@pytest.mark.parametrize(
    ("change", "code"),
    [
        (("restaurants", "R001", "is_open", False), "RESTAURANT_CLOSED"),
        (("dishes", "D0001", "is_available", False), "DISH_UNAVAILABLE"),
        (("dishes", "D0001", "price", 300), "CART_CHANGED"),
        (("dishes", "D0001", "veg_type", "nonveg"), "DIET_CONFLICT"),
        (("dishes", "D0001", "allergens_known", False), "ALLERGEN_UNVERIFIABLE"),
    ],
)
def test_menu_changes_after_preview(
    new_user: NewUser, edit: Edit, change: tuple[Any, ...], code: str
) -> None:
    user = new_user("veg", allergens=["soy"])
    confirmation = ready(user)
    edit(*change)
    user.place_refused(code, confirmation)
    assert user.ok("GET", "/orders") == []


def test_restaurant_closing_time_passes_after_preview(new_user: NewUser, clock: Clock) -> None:
    clock.at(22, 55)
    user = new_user()
    code = ready(user)
    clock.at(23, 0)
    user.place_refused("RESTAURANT_CLOSED", code)


def test_profile_changes_after_preview(new_user: NewUser) -> None:
    user = new_user()
    code = ready(user, "D0010")
    user.ok("PATCH", "/me", json={"allergens": ["peanut"]})
    user.place_refused("ALLERGEN_CONFLICT", code)

    user = new_user(budget=500)
    code = ready(user)
    user.ok("PATCH", "/me", json={"default_budget": 300})
    user.place_refused("CART_CHANGED", code)
    assert user.preview()["warnings"][0]["code"] == "OVER_BUDGET"


def test_stated_limit_blocks(new_user: NewUser) -> None:
    user = new_user()
    user.add("D0001")
    body = {"json": {"max_total": 342}}
    user.refused("BUDGET_EXCEEDED", "POST", "/orders/preview", **body)
    user.place(user.preview(max_total=343)["confirmation_id"])


def test_address_rules(new_user: NewUser) -> None:
    user, other = new_user(), new_user()
    user.add("D0001")
    foreign = other.ok("GET", "/me")["addresses"][0]["id"]
    body = {"json": {"address_id": foreign}}
    user.refused("NOT_FOUND", "POST", "/orders/preview", **body)

    code = user.preview()["confirmation_id"]
    mine = user.ok("GET", "/me")["addresses"][0]["id"]
    user.ok("DELETE", f"/me/addresses/{mine}")
    user.place_refused("CART_CHANGED", code)
    user.refused("ADDRESS_REQUIRED", "POST", "/orders/preview", json={})
    far = {"line1": "Marine Drive", "city": "Mumbai"}
    user.ok("POST", "/me/addresses", json=far)
    user.refused("OUT_OF_DELIVERY_AREA", "POST", "/orders/preview", json={})


# --- Above ₹2,000 ---


def test_high_value_order_needs_a_second_confirmation(new_user: NewUser) -> None:
    user = new_user()
    user.add("D0001", 6)
    preview = user.preview()
    assert preview["total"] == 2058
    assert preview["needs_second_confirmation"]

    first = preview["confirmation_id"]
    error = user.place_refused("HIGH_VALUE_CONFIRMATION_REQUIRED", first)
    assert user.ok("GET", "/orders") == []
    user.place_refused("CONFIRMATION_USED", first)  # repeating the first yes is not a second yes
    order = user.place(error["details"]["confirmation_id"])
    assert order["total"] == 2058


def test_second_confirmation_dies_with_a_cart_change(new_user: NewUser) -> None:
    user = new_user()
    error = user.place_refused("HIGH_VALUE_CONFIRMATION_REQUIRED", ready(user, quantity=6))
    user.add("D0001")
    user.place_refused("CART_CHANGED", error["details"]["confirmation_id"])


def test_exactly_2000_needs_only_one(new_user: NewUser, edit: Edit) -> None:
    edit("dishes", "D0001", "price", 1000)
    user = new_user()
    assert user.place(ready(user, quantity=2))["total"] == 2000


# --- Simultaneous requests ---


def race(count: int, action: Callable[[int], object]) -> list[str]:
    barrier = threading.Barrier(count)

    def run(index: int) -> str:
        barrier.wait()
        try:
            action(index)
        except DomainError as exc:
            return exc.code.value
        return "ok"

    with ThreadPoolExecutor(count) as pool:
        return sorted(pool.map(run, range(count)))


def principal(user: Api, now: datetime) -> accounts.Principal:
    with transaction() as session:
        return accounts.authenticate(session, user.token, now)


@pytest.mark.parametrize("_", range(5))
def test_one_confirmation_places_one_order(new_user: NewUser, clock: Clock, _: int) -> None:
    user = new_user()
    code, who = ready(user), principal(user, clock.now)

    def place(_: int) -> None:
        with transaction() as session:
            orders.place_order(session, who, code, clock.now)

    assert race(8, place) == ["CONFIRMATION_USED"] * 7 + ["ok"]
    assert len(user.ok("GET", "/orders")) == 1


def test_simultaneous_first_adds_share_one_cart(new_user: NewUser, clock: Clock) -> None:
    user = new_user()
    who = principal(user, clock.now)

    def add(_: int) -> None:
        with transaction() as session:
            carts.change_item(session, who, "D0001", 1, clock.now)

    assert race(8, add) == ["ok"] * 8
    assert user.ok("GET", "/cart")["items"][0]["quantity"] == 8


@pytest.mark.parametrize("_", range(5))
def test_place_racing_a_cart_change(new_user: NewUser, clock: Clock, _: int) -> None:
    """Either the order wins with the previewed dishes, or the change wins and nothing is placed."""
    user = new_user()
    code, who = ready(user), principal(user, clock.now)

    def act(index: int) -> None:
        with transaction() as session:
            if index:
                carts.change_item(session, who, "D0002", 1, clock.now)
            else:
                orders.place_order(session, who, code, clock.now)

    race(2, act)
    placed = user.ok("GET", "/orders")
    assert [o["total"] for o in placed] in ([], [343])
    left = {i["dish_id"] for i in user.ok("GET", "/cart")["items"]}
    assert left == ({"D0002"} if placed else {"D0001", "D0002"})


# --- Lifecycle ---


def test_status_progression(new_user: NewUser, clock: Clock) -> None:
    user = new_user()
    order = user.place(ready(user))
    path, placed_at, eta = f"/orders/{order['order_id']}", clock.now, order["eta_minutes"]
    seen = []
    for minutes in (0, 1, 2, 10, eta):
        advance(placed_at + timedelta(minutes=minutes))
        seen.append(user.ok("GET", path)["status"])
    lifecycle = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert seen == lifecycle
    final = user.ok("GET", path)
    assert [h["status"] for h in final["history"]] == lifecycle
    times = [h["at"] for h in final["history"]]
    assert times == sorted(times)
    assert final["estimated_delivery_at"] is None
    advance(placed_at + timedelta(days=1))
    assert user.ok("GET", path) == final


def test_a_late_run_catches_up(new_user: NewUser, clock: Clock) -> None:
    user = new_user()
    order = user.place(ready(user))
    advance(clock.now + timedelta(hours=3))
    assert user.ok("GET", f"/orders/{order['order_id']}")["status"] == "DELIVERED"


@pytest.fixture
def on_request(engine: Engine, clock: Clock, monkeypatch: pytest.MonkeyPatch) -> Iterator[Api]:
    """The application as on a host that stops it between requests: no thread moves orders."""
    monkeypatch.setattr(get_settings(), "order_status_enabled", True)
    monkeypatch.setattr(get_settings(), "order_status_on_request", True)
    monkeypatch.setattr(get_settings(), "order_status_interval_seconds", 0.001)
    monkeypatch.setattr(get_settings(), "cron_secret", SecretStr("scheduler-secret"))
    with TestClient(create_app()) as client:
        assert not [t for t in threading.enumerate() if t.name == "order-status"]
        body = {"diet": "nonveg", "city": "Bengaluru"}
        yield Api(client, client.post("/api/eval/token", json=body).json()["token"])


def test_a_request_moves_orders_where_no_thread_runs(on_request: Api, clock: Clock) -> None:
    order = on_request.place(ready(on_request))
    clock.now += timedelta(hours=3)
    listed = on_request.ok("GET", "/orders")
    assert [o["status"] for o in listed if o["order_id"] == order["order_id"]] == ["DELIVERED"]


def test_the_scheduler_moves_orders_nobody_looks_at(
    on_request: Api, clock: Clock, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    order = on_request.place(ready(on_request))
    clock.now += timedelta(hours=3)
    # From here only the scheduler's own call may move orders.
    monkeypatch.setattr(get_settings(), "order_status_interval_seconds", 3600)
    monkeypatch.setattr(order_status.catch_up, "_next", time.monotonic() + 3600)
    path = "/api/internal/advance-orders"

    def status() -> Any:
        with engine.connect() as conn:
            query = text("SELECT status FROM orders WHERE id = :id")
            return conn.scalar(query, {"id": order["order_id"]})

    for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": "Bearer "}):
        assert on_request.client.get(path, headers=headers).status_code == 401
    assert status() == "PLACED"
    headers = {"Authorization": "Bearer scheduler-secret"}
    assert on_request.client.get(path, headers=headers).json()["steps"] >= 1
    assert status() == "DELIVERED"


def test_the_scheduler_address_is_closed_without_a_secret(client: TestClient) -> None:
    reply = client.get("/api/internal/advance-orders", headers={"Authorization": "Bearer "})
    assert reply.status_code == 401


def test_background_service_moves_orders(
    new_user: NewUser, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock.now -= timedelta(days=1)  # placed yesterday, so every step is already due
    user = new_user()
    order = user.place(ready(user))
    monkeypatch.setattr(get_settings(), "order_status_interval_seconds", 0.05)
    clock.now += timedelta(hours=2)
    service = OrderStatusService()
    service.start()
    try:
        with user.client.stream(
            "GET",
            f"/api/orders/{order['order_id']}/events",
            headers={"Authorization": f"Bearer {user.token}"},
        ) as stream:
            body = "".join(stream.iter_text())  # ends by itself once the order is delivered
    finally:
        service.stop()
    assert body.startswith("event: status")
    assert '"status":"DELIVERED"' in body.split("event: status")[-1]


@pytest.mark.parametrize(("minutes", "allowed"), [(0, True), (1, True), (2, False), (10, False)])
def test_cancellation(new_user: NewUser, clock: Clock, minutes: int, allowed: bool) -> None:
    user = new_user()
    order = user.place(ready(user))
    advance(clock.now + timedelta(minutes=minutes))
    path = f"/orders/{order['order_id']}"
    assert user.ok("GET", path)["can_cancel"] is allowed
    if not allowed:
        user.refused("INVALID_TRANSITION", "POST", f"{path}/cancel")
        return
    assert user.ok("POST", f"{path}/cancel")["status"] == "CANCELLED"
    user.refused("INVALID_TRANSITION", "POST", f"{path}/cancel")
    advance(clock.now + timedelta(days=1))
    assert user.ok("GET", path)["status"] == "CANCELLED"


def test_orders_are_private(new_user: NewUser) -> None:
    owner, other = new_user(), new_user()
    path = f"/orders/{owner.place(ready(owner))['order_id']}"
    other.refused("NOT_FOUND", "GET", path)
    other.refused("NOT_FOUND", "GET", f"{path}/events")
    other.refused("NOT_FOUND", "POST", f"{path}/cancel")
    assert other.ok("GET", "/orders") == []
    owner.refused("NOT_FOUND", "GET", f"/orders/{uuid.uuid4()}")


def test_later_price_changes_do_not_rewrite_history(new_user: NewUser, edit: Edit) -> None:
    user = new_user()
    order = user.place(ready(user))
    edit("dishes", "D0001", "price", 999)
    assert user.ok("GET", f"/orders/{order['order_id']}")["items"][0]["unit_price"] == 343


def test_confirmation_ids_are_stored_only_as_digests(new_user: NewUser, engine: Engine) -> None:
    code = ready(new_user())
    with engine.connect() as conn:
        assert code not in str(conn.execute(text("SELECT * FROM order_confirmations")).all())


def test_health(new_user: NewUser) -> None:
    client = new_user().client
    assert client.get("/healthz").json() == client.get("/readyz").json() == {"status": "ok"}
