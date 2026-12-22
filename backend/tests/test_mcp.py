"""MCP tests: the official SDK client talks to a real server over HTTP."""

import asyncio
import json
import socket
import threading
import time
from collections.abc import Awaitable, Callable, Iterator
from datetime import timedelta
from typing import Any

import httpx2
import pytest
import uvicorn
from mcp import Client, MCPError
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client
from sqlalchemy import Engine

from app.api.deps import limiter
from app.db import transaction
from app.main import create_app
from app.services.order_status import advance_due_orders
from tests.conftest import Clock

TOOLS = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
}  # fmt: skip
MODES = ["legacy", "auto"]  # the 2025 handshake, and the 2026-07-28 revision


@pytest.fixture(scope="module")
def server(engine: Engine) -> Iterator[str]:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    config = uvicorn.Config(create_app(), port=port, log_level="warning")
    runner = uvicorn.Server(config)
    thread = threading.Thread(target=runner.run, daemon=True)
    thread.start()
    while not runner.started:
        assert thread.is_alive(), "server failed to start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    runner.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def token(server: str, clock: Clock) -> Callable[..., str]:
    limiter.reset()

    def create(diet: str = "nonveg", city: str = "Bengaluru", **fields: object) -> str:
        body = {"diet": diet, "city": city, **fields}
        return str(httpx2.post(f"{server}/api/eval/token", json=body).json()["token"])

    return create


class Tools:
    def __init__(self, client: Client) -> None:
        self.client = client

    async def ok(self, name: str, **arguments: Any) -> Any:
        result = await self.client.call_tool(name, arguments)
        text = result.content[0].text
        assert not result.is_error, text
        assert json.loads(text) == result.structured_content  # both forms carry the same data
        return result.structured_content

    async def refused(self, code: str, name: str, **arguments: Any) -> Any:
        result = await self.client.call_tool(name, arguments)
        assert result.is_error, result.structured_content
        error = json.loads(result.content[0].text)["error"]
        assert error["code"] == code, error
        return error

    async def invalid(self, name: str, **arguments: Any) -> None:
        result = await self.client.call_tool(name, arguments)
        assert result.is_error
        assert "validation error" in result.content[0].text


Session = Callable[..., Any]


@pytest.fixture(params=MODES)
def session(server: str, request: pytest.FixtureRequest) -> Session:
    def run(token: str, steps: Callable[[Tools], Awaitable[Any]]) -> Any:
        async def main() -> Any:
            http = create_mcp_http_client(headers={"Authorization": f"Bearer {token}"})
            transport = streamable_http_client(f"{server}/mcp", http_client=http)
            async with http, Client(transport, mode=request.param) as client:
                return await steps(Tools(client))

        return asyncio.run(main())

    return run


def test_exactly_eight_typed_tools(session: Session, token: Callable[..., str]) -> None:
    async def steps(t: Tools) -> None:
        tools = {tool.name: tool for tool in (await t.client.list_tools()).tools}
        assert set(tools) == TOOLS
        for tool in tools.values():
            assert tool.description
            assert tool.input_schema["type"] == "object"
            assert tool.output_schema and tool.output_schema["properties"]
            # The user always comes from the token.
            assert not any("user" in name for name in tool.input_schema["properties"])
        assert tools["place_order"].input_schema["required"] == ["confirmation_id"]
        assert tools["place_order"].annotations.destructive_hint
        assert tools["view_cart"].annotations.read_only_hint

    session(token(), steps)


def test_whole_order_through_all_eight_tools(session: Session, token: Callable[..., str]) -> None:
    async def steps(t: Tools) -> None:
        found = await t.ok("search_restaurants", max_price=350, max_eta_minutes=40, min_spice=3)
        assert "R001" in [r["restaurant_id"] for r in found["restaurants"]]
        for restaurant in found["restaurants"]:
            for dish in restaurant["dishes"]:
                assert dish["veg_type"] == "veg"
                assert "peanut" not in dish["allergens"]
                assert (dish["price"] <= 350, dish["eta_minutes"] <= 40) == (True, True)

        menu = await t.ok("get_menu", restaurant_id="R001")
        assert len(menu["dishes"]) == 25
        await t.ok("add_to_cart", dish_id="D0001")
        cart = await t.ok("add_to_cart", dish_id="D0001", quantity=2, mode="set")
        assert cart["total"] == 686
        await t.ok("add_to_cart", dish_id="D0006")
        await t.ok("add_to_cart", dish_id="D0006", quantity=0, mode="set")
        assert await t.ok("view_cart") == cart

        preview = await t.ok("preview_order")
        assert preview["total"] == 686
        placed = await t.ok("place_order", confirmation_id=preview["confirmation_id"])
        assert placed["status"] == "placed"
        order_id = placed["order"]["order_id"]
        tracked = await t.ok("track_order", order_id=order_id)
        assert tracked == placed["order"]
        assert (await t.ok("cancel_order", order_id=order_id))["status"] == "CANCELLED"

    session(token("veg", allergens=["peanuts"], budget=500), steps)


@pytest.mark.parametrize(
    ("profile", "dish_id", "code"),
    [
        ({"diet": "nonveg", "allergens": ["peanuts"]}, "D0010", "ALLERGEN_CONFLICT"),
        ({"diet": "veg", "allergens": ["sesame"]}, "D0001", "ALLERGEN_UNVERIFIABLE"),
        ({"diet": "veg"}, "D0002", "DIET_CONFLICT"),
        ({"diet": "jain"}, "D0001", "DIET_CONFLICT"),
        ({"diet": "nonveg"}, "D0301", "RESTAURANT_CLOSED"),
        ({"diet": "nonveg"}, "D9999", "NOT_FOUND"),
    ],
)
def test_rules_apply_to_tools(
    session: Session, token: Callable[..., str], profile: dict[str, Any], dish_id: str, code: str
) -> None:
    async def steps(t: Tools) -> None:
        await t.refused(code, "add_to_cart", dish_id=dish_id)
        assert (await t.ok("view_cart"))["items"] == []

    session(token(**profile), steps)


def test_confirmation_rules(session: Session, token: Callable[..., str], clock: Clock) -> None:
    async def steps(t: Tools) -> None:
        await t.refused("CART_EMPTY", "preview_order")
        await t.refused("CONFIRMATION_INVALID", "place_order", confirmation_id="made-up")
        await t.invalid("place_order")
        await t.invalid("place_order", confirmation_id="")

        await t.ok("add_to_cart", dish_id="D0001")
        await t.refused("BUDGET_EXCEEDED", "preview_order", max_total=300)
        old = (await t.ok("preview_order"))["confirmation_id"]
        await t.ok("add_to_cart", dish_id="D0001")
        await t.refused("CART_CHANGED", "place_order", confirmation_id=old)

        late = (await t.ok("preview_order"))["confirmation_id"]
        clock.now += timedelta(minutes=11)
        await t.refused("CONFIRMATION_EXPIRED", "place_order", confirmation_id=late)

        good = (await t.ok("preview_order"))["confirmation_id"]
        await t.ok("place_order", confirmation_id=good)
        await t.refused("CONFIRMATION_USED", "place_order", confirmation_id=good)

    session(token(), steps)


def test_high_value_order_asks_again(session: Session, token: Callable[..., str]) -> None:
    async def steps(t: Tools) -> None:
        await t.ok("add_to_cart", dish_id="D0001", quantity=6)
        preview = await t.ok("preview_order")
        assert preview["needs_second_confirmation"]
        first = await t.ok("place_order", confirmation_id=preview["confirmation_id"])
        assert (first["status"], first["order"]) == ("confirmation_required", None)
        second = await t.ok("place_order", confirmation_id=first["confirmation_id"])
        assert second["order"]["total"] == 2058

    session(token(), steps)


def test_users_are_isolated(session: Session, token: Callable[..., str]) -> None:
    async def owner_steps(t: Tools) -> tuple[str, str]:
        await t.ok("add_to_cart", dish_id="D0001")
        first = (await t.ok("preview_order"))["confirmation_id"]
        order = (await t.ok("place_order", confirmation_id=first))["order"]["order_id"]
        await t.ok("add_to_cart", dish_id="D0001")
        return order, (await t.ok("preview_order"))["confirmation_id"]

    order_id, open_confirmation = session(token(), owner_steps)

    async def other_steps(t: Tools) -> None:
        assert (await t.ok("view_cart"))["items"] == []
        await t.refused("NOT_FOUND", "track_order", order_id=order_id)
        await t.refused("NOT_FOUND", "cancel_order", order_id=order_id)
        await t.ok("add_to_cart", dish_id="D0001")
        await t.refused("CONFIRMATION_INVALID", "place_order", confirmation_id=open_confirmation)

    session(token(), other_steps)


def test_late_cancellation_is_refused(
    session: Session, token: Callable[..., str], clock: Clock
) -> None:
    async def steps(t: Tools) -> None:
        await t.ok("add_to_cart", dish_id="D0001")
        code = (await t.ok("preview_order"))["confirmation_id"]
        order_id = (await t.ok("place_order", confirmation_id=code))["order"]["order_id"]
        with transaction() as db:
            advance_due_orders(db, clock.now + timedelta(minutes=5))
        assert (await t.ok("track_order", order_id=order_id))["status"] == "PREPARING"
        await t.refused("INVALID_TRANSITION", "cancel_order", order_id=order_id)

    session(token(), steps)


def test_token_revoked_during_a_connection(
    session: Session, token: Callable[..., str], server: str
) -> None:
    value = token()

    async def steps(t: Tools) -> None:
        await t.ok("view_cart")
        headers = {"Authorization": f"Bearer {value}"}
        async with httpx2.AsyncClient() as http:
            await http.post(f"{server}/api/auth/logout", headers=headers)
            assert (await http.post(f"{server}/mcp", json={}, headers=headers)).status_code == 401
        with pytest.raises(MCPError):
            await t.client.call_tool("view_cart", {})

    session(value, steps)


def test_hostile_descriptions_stay_out(session: Session, token: Callable[..., str]) -> None:
    async def steps(t: Tools) -> None:
        for name, arguments in (
            ("search_restaurants", {"limit": 50}),
            ("get_menu", {"restaurant_id": "R023"}),
        ):
            text = (await t.client.call_tool(name, arguments)).content[0].text
            assert "221B" not in text
            assert '"description"' not in text

    session(token("nonveg", "Pune"), steps)


def test_bad_arguments(session: Session, token: Callable[..., str]) -> None:
    async def steps(t: Tools) -> None:
        await t.invalid("add_to_cart", dish_id="D0001", quantity=-1)
        await t.invalid("add_to_cart", dish_id="D0001", quantity=51)
        await t.invalid("search_restaurants", city="Atlantis")
        await t.invalid("track_order", order_id="not-an-id")
        await t.refused("VALIDATION", "add_to_cart", dish_id="D0001", quantity=0)

    session(token(), steps)


@pytest.mark.parametrize("header", [None, "Bearer wrong", "Basic abc"])
def test_endpoint_needs_a_token(server: str, clock: Clock, header: str | None) -> None:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    headers = {"Accept": "application/json, text/event-stream"}
    if header:
        headers["Authorization"] = header
    response = httpx2.post(f"{server}/mcp", json=body, headers=headers)
    assert response.status_code == 401
    assert "Bearer" in response.headers["www-authenticate"]


def test_expired_token(server: str, token: Callable[..., str], clock: Clock) -> None:
    headers = {
        "Authorization": f"Bearer {token()}",
        "Accept": "application/json, text/event-stream",
    }
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    clock.now += timedelta(hours=73)
    assert httpx2.post(f"{server}/mcp", json=body, headers=headers).status_code == 401
