"""Pre-orders: delivery times, the scheduled queue, the hand-over, changes and the restaurant's
view."""

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.config import get_settings
from app.db import transaction
from app.domain.hours import IST, can_deliver_at, delivery_slots, next_opening, spoken
from app.services import kitchen, order_status
from app.services.order_status import OrderStatusService, advance_due_orders
from tests.conftest import Clock
from tests.helpers import Api, Chat, ScriptedModel

NewUser = Callable[..., Api]
Edit = Callable[..., None]


def ist(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=IST)


def advance(now: datetime) -> int:
    with transaction() as session:
        return advance_due_orders(session, now)


def times(answer: dict[str, Any]) -> list[datetime]:
    return [datetime.fromisoformat(t) for day in answer["days"] for t in day["times"]]


def preorder(user: Api, at: datetime, dish_id: str = "D0001", quantity: int = 1) -> dict[str, Any]:
    user.add(dish_id, quantity)
    order: dict[str, Any] = user.place(user.preview(deliver_at=at.isoformat())["confirmation_id"])
    return order


def track(user: Api, order: dict[str, Any]) -> Any:
    return user.ok("GET", f"/orders/{order['order_id']}")


def queue(client: TestClient, restaurant_id: str) -> dict[str, list[str]]:
    with transaction() as session:
        key = kitchen.create_key(session, restaurant_id)
    headers = {"Authorization": f"Bearer {key}"}
    found = client.get("/api/kitchen/orders", headers=headers).json()
    return {name: [o["order_id"] for o in found[name]] for name in ("active", "scheduled")}


@pytest.fixture
def setting(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    return lambda name, value: monkeypatch.setattr(get_settings(), name, value)


# --- Delivery times ---

DAY, EVENING = "10:00-23:00", "18:00-02:00"


def slots(hours: str, now: datetime, notice: int = 40, days: int = 2) -> list[datetime]:
    return delivery_slots(
        hours, now, notice=timedelta(minutes=notice), every=timedelta(minutes=15), days=days
    )


def test_slots_allow_for_cooking_and_travel_after_opening() -> None:
    found = slots(DAY, ist(21, 3))
    assert found[0] == ist(21, 10, 45)  # opens 10:00, needs 40 minutes, rounded up
    today = [s for s in found if s.date() == ist(21, 0).date()]
    assert today[-1] == ist(21, 22, 45)  # the closing minute is not served
    assert found[len(today)] == ist(22, 10, 45)
    assert found == sorted(set(found))


def test_slots_start_from_now_while_open() -> None:
    assert slots(DAY, ist(21, 13, 6))[0] == ist(21, 14)
    assert slots(DAY, ist(21, 13, 5))[0] == ist(21, 13, 45)
    assert slots(DAY, ist(21, 22, 30))[0] == ist(22, 10, 45)  # too late for today


def test_slots_of_a_place_open_past_midnight() -> None:
    found = slots(EVENING, ist(21, 0, 30))  # last night's opening is still on
    assert found[0] == ist(21, 1, 15)
    assert ist(21, 1, 45) in found
    assert ist(21, 2) not in found
    assert next(s for s in found if s > ist(21, 2)) == ist(21, 18, 45)
    assert ist(22, 1, 45) in found
    assert max(found) == ist(22, 23, 45)  # only the days asked for


def test_slots_do_not_depend_on_the_servers_time_zone() -> None:
    assert slots(DAY, ist(21, 3).astimezone(UTC)) == slots(DAY, ist(21, 3))


@pytest.mark.parametrize(
    ("hours", "at", "expected"),
    [
        (DAY, ist(21, 10, 39), False), (DAY, ist(21, 10, 40), True), (DAY, ist(21, 23), False),
        (EVENING, ist(21, 1, 59), True), (EVENING, ist(21, 2), False),
        (EVENING, ist(21, 18, 30), False), (EVENING, ist(21, 18, 40), True),
        ("00:00-00:00", ist(21, 4), True),
    ],
)  # fmt: skip
def test_only_times_within_one_opening_can_be_kept(
    hours: str, at: datetime, expected: bool
) -> None:
    assert can_deliver_at(hours, at, timedelta(minutes=40)) is expected


def test_next_opening_and_how_a_time_is_written() -> None:
    assert next_opening(DAY, ist(21, 3)) == ist(21, 10)
    assert next_opening(DAY, ist(21, 23, 30)) == ist(22, 10)
    assert spoken(ist(23, 0, 15).astimezone(UTC)) == "Wed 23 Dec, 12:15 AM"


# --- Ordering while closed ---


def test_a_closed_restaurant_can_be_browsed_and_put_in_the_cart(
    new_user: NewUser, clock: Clock
) -> None:
    clock.at(3)
    user = new_user()
    menu = user.ok("GET", "/restaurants/R001/menu")
    assert menu["dishes"]
    place = menu["restaurant"]
    assert (place["accepting_orders"], place["taking_preorders"]) == (False, True)
    assert datetime.fromisoformat(place["opens_at"]) == ist(21, 10)
    cart = user.add("D0001")
    assert [w["code"] for w in cart["warnings"]] == ["PREORDER_ONLY"]
    error = user.refused("RESTAURANT_CLOSED", "POST", "/orders/preview", json={})
    assert "pre-order" in error["message"]
    first = times(user.ok("GET", "/cart/delivery-times"))
    assert [datetime.fromisoformat(t) for t in error["details"]["first_delivery_times"]] == first[
        :4
    ]


def test_a_place_that_takes_no_orders_takes_no_preorders(new_user: NewUser, edit: Edit) -> None:
    user = new_user()
    user.add("D0001")
    at = times(user.ok("GET", "/cart/delivery-times"))[5].isoformat()
    edit("restaurants", "R001", "is_open", False)
    assert user.ok("GET", "/cart/delivery-times")["days"] == []
    user.refused("RESTAURANT_CLOSED", "POST", "/orders/preview", json={"deliver_at": at})
    user.refused(
        "RESTAURANT_CLOSED", "POST", "/cart/items", json={"dish_id": "D0002", "quantity": 1}
    )
    assert not user.ok("GET", "/restaurants/R001")["taking_preorders"]


def test_offered_times_follow_the_hours_the_dishes_and_the_address(
    new_user: NewUser, clock: Clock
) -> None:
    clock.at(3)
    user = new_user()
    eta = user.add("D0001")["eta_minutes"]
    answer = user.ok("GET", "/cart/delivery-times")
    found = times(answer)
    assert (answer["timezone"], len(answer["days"])) == ("Asia/Kolkata", 7)
    assert answer["days"][0]["date"] == "2026-12-21"
    assert timedelta(0) <= found[0] - (ist(21, 10) + timedelta(minutes=eta + 5))
    assert found[0] - (ist(21, 10) + timedelta(minutes=eta + 5)) < timedelta(minutes=15)
    assert all(10 <= t.astimezone(IST).hour < 23 for t in found)
    for at in found[:: len(found) // 6]:
        assert user.preview(deliver_at=at.isoformat())["deliver_at"]


def test_other_times_are_refused_by_the_server(new_user: NewUser, clock: Clock) -> None:
    clock.at(9)
    user = new_user()
    user.add("D0001")
    for at in (
        ist(21, 9, 15), ist(21, 10), ist(21, 23), ist(22, 3), ist(21, 13, 7), ist(20, 13),
        ist(28, 13), ist(21, 13) + timedelta(seconds=1),
    ):  # fmt: skip
        error = user.refused(
            "SLOT_UNAVAILABLE", "POST", "/orders/preview", json={"deliver_at": at.isoformat()}
        )
        near = error["details"]["nearest_times"]
        assert len(near) == 4
        user.preview(deliver_at=near[0])
    user.refused("VALIDATION", "POST", "/orders/preview", json={"deliver_at": "soon"})


def test_a_time_means_the_same_moment_in_any_zone(new_user: NewUser) -> None:
    user = new_user()
    user.add("D0001")
    for written in ("2026-12-22T19:30", "2026-12-22T14:00:00Z", "2026-12-22T09:00:00-05:00"):
        preview = user.preview(deliver_at=written)
        assert datetime.fromisoformat(preview["deliver_at"]) == ist(22, 19, 30)


def test_a_time_that_became_too_soon_is_refused_at_placement(
    new_user: NewUser, clock: Clock
) -> None:
    user = new_user()
    user.add("D0001")
    first = times(user.ok("GET", "/cart/delivery-times"))[0]
    preview = user.preview(deliver_at=first.isoformat())
    clock.now = first - timedelta(minutes=preview["eta_minutes"])  # the last possible moment
    if clock.now < datetime.fromisoformat(preview["expires_at"]):
        user.place(preview["confirmation_id"])
    clock.now = ist(21, 13)
    user.add("D0001")
    preview = user.preview(deliver_at=first.isoformat())
    clock.now = first - timedelta(minutes=preview["eta_minutes"] - 1)
    code = "SLOT_UNAVAILABLE"
    if clock.now >= datetime.fromisoformat(preview["expires_at"]):
        code = "CONFIRMATION_EXPIRED"
    user.place_refused(code, preview["confirmation_id"])


def test_a_full_time_is_not_offered_again(new_user: NewUser, setting: Callable[..., None]) -> None:
    setting("preorders_per_slot", 1)
    first, second = new_user(), new_user()
    at = ist(23, 20)
    second.add("D0001")
    ready = second.preview(deliver_at=at.isoformat())["confirmation_id"]
    order = preorder(first, at)
    second.place_refused("SLOT_UNAVAILABLE", ready)  # it filled up after the preview
    assert at not in times(second.ok("GET", "/cart/delivery-times"))
    first.ok("POST", f"/orders/{order['order_id']}/cancel")
    assert at in times(second.ok("GET", "/cart/delivery-times"))
    second.place(second.preview(deliver_at=at.isoformat())["confirmation_id"])


def test_the_last_place_goes_to_one_of_many(
    new_user: NewUser, setting: Callable[..., None]
) -> None:
    setting("preorders_per_slot", 1)
    at = ist(24, 20)
    users = [new_user() for _ in range(6)]
    codes = []
    for user in users:
        user.add("D0001")
        codes.append(user.preview(deliver_at=at.isoformat())["confirmation_id"])
    barrier = threading.Barrier(len(users))

    def go(pair: tuple[Api, str]) -> int:
        barrier.wait()
        return pair[0].call("POST", "/orders", json={"confirmation_id": pair[1]}).status_code

    with ThreadPoolExecutor(len(users)) as pool:
        results = sorted(pool.map(go, zip(users, codes, strict=True)))
    assert results == [201, 409, 409, 409, 409, 409]


# --- The two queues ---


def test_a_preorder_waits_and_then_goes_to_the_restaurant(
    new_user: NewUser, client: TestClient, clock: Clock
) -> None:
    clock.at(3)
    user = new_user()
    order = preorder(user, ist(21, 19, 30))
    oid = order["order_id"]
    assert (order["status"], order["is_preorder"]) == ("SCHEDULED", True)
    assert datetime.fromisoformat(order["scheduled_for"]) == ist(21, 19, 30)
    assert datetime.fromisoformat(order["estimated_delivery_at"]) == ist(21, 19, 30)
    cooking = ist(21, 19, 30) - timedelta(minutes=order["eta_minutes"])
    handover = cooking - timedelta(minutes=5)
    assert datetime.fromisoformat(order["changes_until"]) == handover
    assert user.ok("GET", "/cart")["items"] == []

    assert oid in queue(client, "R001")["scheduled"]
    assert oid not in queue(client, "R001")["active"]
    advance(handover - timedelta(seconds=1))
    assert track(user, order)["status"] == "SCHEDULED"

    seen = []
    for at in (handover, cooking, ist(21, 19, 29), ist(21, 19, 30)):
        clock.now = at
        advance(at)
        seen.append(track(user, order)["status"])
        assert oid not in queue(client, "R001")["scheduled"]
        assert (oid in queue(client, "R001")["active"]) is (seen[-1] != "DELIVERED")
    assert seen == ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    done = track(user, order)
    assert [e["status"] for e in done["history"]] == ["SCHEDULED", *seen]
    assert done["is_preorder"]


def test_an_ordinary_order_is_untouched_by_waiting_ones(
    new_user: NewUser, client: TestClient, clock: Clock
) -> None:
    planner, hungry = new_user(), new_user()
    later = preorder(planner, ist(21, 20))
    hungry.add("D0001")
    now = hungry.place(hungry.preview()["confirmation_id"])
    assert (now["status"], now["is_preorder"], now["scheduled_for"]) == ("PLACED", False, None)
    assert not now["can_change"]
    found = queue(client, "R001")
    assert now["order_id"] in found["active"]
    assert later["order_id"] in found["scheduled"]
    advance(clock.now + timedelta(minutes=now["eta_minutes"]))
    assert track(hungry, now)["status"] == "DELIVERED"
    assert track(planner, later)["status"] == "SCHEDULED"


def test_many_workers_hand_an_order_over_once(new_user: NewUser) -> None:
    user = new_user()
    order = preorder(user, ist(21, 18))
    due = datetime.fromisoformat(order["changes_until"])
    with ThreadPoolExecutor(8) as pool:
        steps = sum(pool.map(lambda _: advance(due), range(24)))
    assert steps == 1
    assert [e["status"] for e in track(user, order)["history"]] == ["SCHEDULED", "ACCEPTED"]


def test_the_background_service_does_the_hand_over(
    new_user: NewUser, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = new_user()
    order = preorder(user, ist(21, 18))
    monkeypatch.setattr(get_settings(), "order_status_interval_seconds", 0.02)
    clock.now = datetime.fromisoformat(order["changes_until"])
    service = OrderStatusService()
    service.start()
    try:
        for _ in range(200):
            if track(user, order)["status"] == "ACCEPTED":
                break
            threading.Event().wait(0.02)
    finally:
        service.stop()
    assert track(user, order)["status"] == "ACCEPTED"


def test_after_a_short_stop_the_order_is_late_and_after_a_long_one_cancelled(
    new_user: NewUser, clock: Clock
) -> None:
    user = new_user()
    order = preorder(user, ist(21, 18))
    cooking = ist(21, 18) - timedelta(minutes=order["eta_minutes"])
    clock.now = cooking + timedelta(minutes=20)
    advance(clock.now)
    late = track(user, order)
    assert late["status"] == "PREPARING"
    assert datetime.fromisoformat(late["estimated_delivery_at"]) == ist(21, 18, 20)

    clock.now = ist(21, 18, 30)
    order = preorder(user, ist(21, 21))
    clock.now = ist(21, 21)
    advance(clock.now)
    missed = track(user, order)
    assert missed["status"] == "CANCELLED"
    assert "in time for Mon 21 Dec, 9:00 PM" in missed["status_reason"]


def test_one_broken_order_does_not_hold_up_the_rest(
    new_user: NewUser, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    user = new_user()
    broken, fine = preorder(user, ist(21, 18)), preorder(user, ist(21, 18, 15))
    real = order_status.release

    def release(session: Any, order: Any, now: datetime) -> None:
        if str(order.id) == broken["order_id"]:
            session.execute(text("SELECT 1 / 0"))
        real(session, order, now)

    monkeypatch.setattr(order_status, "release", release)
    due = datetime.fromisoformat(fine["changes_until"])
    with caplog.at_level(logging.CRITICAL):
        advance(due)
    assert track(user, fine)["status"] == "ACCEPTED"
    assert track(user, broken)["status"] == "SCHEDULED"
    monkeypatch.setattr(order_status, "release", real)
    advance(due + timedelta(minutes=1))
    assert track(user, broken)["status"] == "PREPARING"


# --- What can change in between ---


@pytest.mark.parametrize(
    ("change", "words"),
    [
        (("restaurants", "R001", "open_hours", "10:00-19:00"), "changed its opening hours"),
        (("restaurants", "R001", "is_open", False), "not taking orders"),
        (("dishes", "D0001", "is_available", False), "not available"),
        (("dishes", "D0001", "veg_type", "nonveg"), "not vegetarian"),
    ],
)
def test_an_order_that_cannot_be_kept_is_flagged_and_then_cancelled(
    new_user: NewUser, edit: Edit, change: tuple[Any, ...], words: str
) -> None:
    user = new_user("veg")
    order = preorder(user, ist(21, 20))
    assert order["problem"] is None
    edit(*change)
    waiting = track(user, order)
    assert waiting["status"] == "SCHEDULED"
    problem = waiting["problem"]
    assert problem
    advance(datetime.fromisoformat(order["changes_until"]))
    after = track(user, order)
    assert (after["status"], after["status_reason"]) == ("CANCELLED", problem)
    assert after["estimated_delivery_at"] is None


def test_a_flagged_order_can_be_moved_into_the_new_hours(new_user: NewUser, edit: Edit) -> None:
    user = new_user()
    order = preorder(user, ist(21, 20))
    path = f"/orders/{order['order_id']}"
    edit("restaurants", "R001", "open_hours", "10:00-19:00")
    offered = times(user.ok("GET", f"{path}/delivery-times"))
    assert max(t.astimezone(IST).hour for t in offered) == 18
    moved = user.ok("PATCH", f"{path}/schedule", json={"deliver_at": ist(21, 18).isoformat()})
    assert moved["problem"] is None
    advance(datetime.fromisoformat(moved["changes_until"]))
    assert track(user, order)["status"] == "ACCEPTED"


def test_a_cancelled_preorder_is_never_handed_over(new_user: NewUser, client: TestClient) -> None:
    user = new_user()
    waiting = preorder(user, ist(21, 18))
    assert user.ok("POST", f"/orders/{waiting['order_id']}/cancel")["status"] == "CANCELLED"
    advance(ist(21, 23))  # nothing brings it back
    assert waiting["order_id"] not in sum(queue(client, "R001").values(), [])
    assert track(user, waiting)["status"] == "CANCELLED"


def test_cancelling_follows_the_kitchen(new_user: NewUser) -> None:
    user = new_user()
    order = preorder(user, ist(21, 18))
    handover = datetime.fromisoformat(order["changes_until"])
    advance(handover)
    given = track(user, order)
    assert (given["can_cancel"], given["can_change"]) == (True, False)
    advance(handover + timedelta(minutes=5))
    assert not track(user, order)["can_cancel"]
    user.refused("INVALID_TRANSITION", "POST", f"/orders/{order['order_id']}/cancel")


def test_change_the_time(new_user: NewUser, clock: Clock) -> None:
    user = new_user()
    order = preorder(user, ist(21, 18))
    path = f"/orders/{order['order_id']}"
    moved = user.ok("PATCH", f"{path}/schedule", json={"deliver_at": ist(22, 12).isoformat()})
    assert moved["order_id"] == order["order_id"]
    assert datetime.fromisoformat(moved["scheduled_for"]) == ist(22, 12)
    advance(ist(21, 18))  # the old time no longer counts
    assert track(user, order)["status"] == "SCHEDULED"
    user.refused(
        "SLOT_UNAVAILABLE", "PATCH", f"{path}/schedule", json={"deliver_at": "2026-12-22T03:00"}
    )
    clock.now = datetime.fromisoformat(moved["changes_until"])
    user.refused(
        "ORDER_LOCKED", "PATCH", f"{path}/schedule", json={"deliver_at": "2026-12-23T12:00"}
    )
    user.refused("ORDER_LOCKED", "GET", f"{path}/delivery-times")
    user.refused("ORDER_LOCKED", "POST", f"{path}/change", json={})


def test_only_the_owner_and_only_preorders(new_user: NewUser) -> None:
    user, other = new_user(), new_user()
    order = preorder(user, ist(21, 18))
    path = f"/orders/{order['order_id']}"
    body = {"json": {"deliver_at": "2026-12-22T12:00"}}
    other.refused("NOT_FOUND", "PATCH", f"{path}/schedule", **body)
    other.refused("NOT_FOUND", "GET", f"{path}/delivery-times")
    other.refused("NOT_FOUND", "POST", f"{path}/change", json={})
    user.add("D0001")
    plain = user.place(user.preview()["confirmation_id"])
    user.refused("ORDER_LOCKED", "PATCH", f"/orders/{plain['order_id']}/schedule", **body)


def test_change_the_dishes_of_the_same_order(new_user: NewUser, clock: Clock) -> None:
    user = new_user()
    order = preorder(user, ist(21, 20))
    path = f"/orders/{order['order_id']}"
    user.add("D0006")
    user.refused("CART_NOT_EMPTY", "POST", f"{path}/change", json={})
    cart = user.ok("POST", f"{path}/change", json={"replace_cart": True})
    assert [(i["dish_id"], i["quantity"]) for i in cart["items"]] == [("D0001", 1)]
    assert cart["changing_order"]["order_id"] == order["order_id"]
    user.add("D0002")
    assert track(user, order)["total"] == order["total"]  # nothing changes before it is confirmed
    preview = user.preview()
    assert preview["changes_order_id"] == order["order_id"]
    assert datetime.fromisoformat(preview["deliver_at"]) == ist(21, 20)  # kept unless changed
    preview = user.preview(deliver_at=ist(21, 21).isoformat())
    changed = user.place(preview["confirmation_id"])
    assert changed["order_id"] == order["order_id"]
    assert {i["dish_id"] for i in changed["items"]} == {"D0001", "D0002"}
    assert (changed["total"], changed["status"]) == (preview["total"], "SCHEDULED")
    assert datetime.fromisoformat(changed["scheduled_for"]) == ist(21, 21)
    assert len(user.ok("GET", "/orders")) == 1
    user.place_refused("CONFIRMATION_USED", preview["confirmation_id"])
    assert user.ok("GET", "/cart")["changing_order"] is None


def test_emptying_the_cart_leaves_the_order_as_it_was(new_user: NewUser) -> None:
    user = new_user()
    order = preorder(user, ist(21, 20))
    user.ok("POST", f"/orders/{order['order_id']}/change", json={})
    user.ok("DELETE", "/cart")
    assert track(user, order)["items"] == order["items"]
    user.add("D0001")
    second = user.place(user.preview()["confirmation_id"])
    assert second["order_id"] != order["order_id"]


def test_a_change_confirmed_too_late_does_not_become_a_second_order(
    new_user: NewUser, clock: Clock
) -> None:
    user = new_user()
    order = preorder(user, ist(21, 18))
    clock.now = datetime.fromisoformat(order["changes_until"]) - timedelta(minutes=1)
    user.ok("POST", f"/orders/{order['order_id']}/change", json={})
    code = user.preview(deliver_at=ist(21, 20).isoformat())["confirmation_id"]
    clock.now += timedelta(minutes=2)
    advance(clock.now)
    user.place_refused("ORDER_LOCKED", code)
    assert "ORDER_LOCKED" in [w["code"] for w in user.ok("GET", "/cart")["warnings"]]
    assert len(user.ok("GET", "/orders")) == 1


def test_a_large_preorder_is_confirmed_twice(new_user: NewUser) -> None:
    user = new_user()
    user.add("D0001", 6)
    first = user.preview(deliver_at=ist(22, 13).isoformat())["confirmation_id"]
    error = user.place_refused("HIGH_VALUE_CONFIRMATION_REQUIRED", first)
    order = user.place(error["details"]["confirmation_id"])
    assert (order["status"], order["total"]) == ("SCHEDULED", 2058)
    assert datetime.fromisoformat(order["scheduled_for"]) == ist(22, 13)


# --- The restaurant's view ---


def test_a_restaurant_key_opens_one_queue_only(new_user: NewUser, client: TestClient) -> None:
    user = new_user()
    order = preorder(user, ist(21, 20), quantity=2)
    with transaction() as session:
        key, other = (kitchen.create_key(session, r) for r in ("R001", "R002"))

    def ask(secret: str) -> Any:
        return client.get("/api/kitchen/orders", headers={"Authorization": f"Bearer {secret}"})

    found = ask(key).json()
    mine = next(o for o in found["scheduled"] if o["order_id"] == order["order_id"])
    assert datetime.fromisoformat(mine["deliver_at"]) == ist(21, 20)
    assert mine["items"][0]["quantity"] == 2
    assert "address" not in str(found)
    assert order["order_id"] not in str(ask(other).json())
    with transaction() as session:
        kitchen.create_key(session, "R001")
    for wrong in (key, "", user.token, "ktn_guess"):  # a new key ends the old one
        assert ask(wrong).status_code == 401
    assert user.call("GET", "/me").status_code == 200
    assert client.get("/api/me", headers={"Authorization": f"Bearer {other}"}).status_code == 401


def test_only_a_hash_of_the_key_is_stored(client: TestClient, engine: Engine) -> None:
    with transaction() as session:
        key = kitchen.create_key(session, "R003")
    with engine.connect() as conn:
        assert key not in str(conn.execute(text("SELECT * FROM kitchen_keys")).all())


# --- Suggestions and Genie ---


def test_when_all_is_closed_suggestions_are_for_later(new_user: NewUser, clock: Clock) -> None:
    clock.at(8)
    dishes = new_user(city="Bengaluru").ok("GET", "/suggestions")["dishes"]
    assert dishes
    assert all(d["preorder"] for d in dishes)
    clock.at(13)
    assert not any(d["preorder"] for d in new_user().ok("GET", "/suggestions")["dishes"])


def test_genie_schedules_only_after_a_clear_yes(
    server: str, token: Callable[..., str], model: ScriptedModel, clock: Clock
) -> None:
    clock.at(8)
    chat = Chat(server, token(), model)
    chat.say(
        "a dosa from Chaat Hub 1",
        [("search_restaurants", {"query": "dosa", "restaurant_id": "R001", "open_only": False})],
        lambda _, turns: (
            [("add_to_cart", {"dish_id": "D0001"}), ("preview_order", {})]
            if "takes_preorders" in str(turns[-1])
            else "missing"
        ),
        lambda _, turns: (
            "Closed now. When would you like it?" if "pre-order" in str(turns[-1]) else "missing"
        ),
    )
    done = chat.say(
        "7:30 this evening", [("preview_order", {"deliver_at": "2026-12-21T19:30"})], "Here it is."
    )
    assert "Pre-order preview" in done["text"]
    assert "Mon 21 Dec, 7:30 PM" in done["text"]
    assert chat.orders == []
    clock.now += timedelta(minutes=11)
    done = chat.say("yes")  # expired: the same time is shown again, not placed
    assert "Mon 21 Dec, 7:30 PM" in done["text"]
    assert chat.orders == []
    done = chat.say("yes, place the order")
    assert "Pre-order scheduled" in done["text"]
    assert [(o["status"], o["is_preorder"]) for o in chat.orders] == [("SCHEDULED", True)]
