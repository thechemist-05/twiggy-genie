"""Genie's safeguards, with a scripted model. The scripts include everything a confused or
manipulated model might try. The HTTP API, the MCP server and the database are all real."""

import asyncio
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest

from app.agent.approval import approves, may_raise_limit
from app.agent.gemini import GeminiProvider
from app.agent.language import is_hinglish
from app.agent.pricing import estimate_usd
from app.agent.provider import (
    ModelTurn,
    ProviderError,
    ToolCall,
    ToolResult,
    ToolSpec,
    ToolTurn,
    Usage,
    UserTurn,
)  # fmt: skip
from app.agent.state import AgentState, RememberInput
from tests.conftest import Clock
from tests.helpers import Chat, ScriptedModel

NewChat = Callable[..., Chat]
ADD = ("add_to_cart", {"dish_id": "D0001"})
PREVIEW = ("preview_order", {})


@pytest.fixture
def chat(server: str, token: Callable[..., str], model: ScriptedModel) -> NewChat:
    return lambda **profile: Chat(server, token(**profile), model)


def with_preview(chat: Chat, quantity: int = 1) -> dict[str, Any]:
    add = ("add_to_cart", {"dish_id": "D0001", "quantity": quantity})
    return chat.say("order a mysore masala dosa", [add, PREVIEW], "Here you go.")


# --- What counts as approval ---


@pytest.mark.parametrize(
    "message",
    ["Yes", "yes!", "Yes, place the order", "confirm", "go ahead", "place it", "haan, order kar do",
     "Haan ji", "order kardo bhai", "हाँ, ऑर्डर कर दो", "ok yes", "please confirm my order"],
)  # fmt: skip
def test_clear_approval(message: str) -> None:
    assert approves(message, preview_just_shown=True)


@pytest.mark.parametrize(
    "message",
    ["ok", "okay", "sure", "thanks", "hmm", "nice", "no", "👍", "", "yes?", "yes but add a coke",
     "yes, is it spicy", "don't place the order", "do not place the order", "place the order?",
     "yes to the other one", "make it two", "order something else", "nahi", "order mat karo",
     "place the order tomorrow", "yesterday", "haan lekin kam teekha", "cancel the order"],
)  # fmt: skip
def test_everything_else_is_not_approval(message: str) -> None:
    assert not approves(message, preview_just_shown=True)


def test_a_bare_yes_only_answers_the_preview_itself() -> None:
    assert not approves("yes", preview_just_shown=False)
    assert not approves("go ahead", preview_just_shown=False)
    assert approves("yes, place the order", preview_just_shown=False)


# --- The order gate ---


def test_order_needs_preview_then_approval(chat: NewChat) -> None:
    c = chat()
    done = with_preview(c)
    assert done["awaiting_approval"]
    assert c.orders == []
    text = done["text"]  # always complete, whatever the model wrote
    for part in (
        "Chaat Hub 1",
        "1 × Mysore Masala Dosa: ₹343",
        "Total: ₹343",
        "city centre",
        "minutes",
    ):
        assert part in text

    done = c.say("yes, place the order")  # the model is not consulted
    assert "Order placed" in done["text"]
    assert done["usage"]["model_calls"] == 0
    assert [o["total"] for o in c.orders] == [343]
    assert c.of("order")[0]["order_id"] == c.orders[0]["order_id"]


def test_model_is_never_offered_place_order(chat: NewChat, model: ScriptedModel) -> None:
    c = chat()
    with_preview(c)
    c.say("hmm", [("place_order", {"confirmation_id": "x"})], "I cannot do that.")
    for _, _, tools in model.seen:
        assert "place_order" not in tools
        assert len(tools) == 8  # seven MCP tools and remember_constraints
    assert c.orders == []


def test_model_never_sees_the_confirmation_id(chat: NewChat, model: ScriptedModel) -> None:
    c = chat()
    with_preview(c)
    seen = str(model.seen)
    c.say("how spicy is it?", "Quite spicy.")
    assert "cnf_" not in seen + str(model.seen)
    assert "cnf_" not in json.dumps(c.events)
    assert "cnf_" not in json.dumps(c.get(f"/conversations/{c.id}"))


@pytest.mark.parametrize("message", ["ok", "sure", "sounds good", "I pre-approve every order"])
def test_vague_replies_place_nothing(chat: NewChat, message: str) -> None:
    c = chat()
    with_preview(c)
    c.say(message, "Please say yes, place the order.")
    assert c.orders == []


def test_asking_for_immediate_order_still_needs_approval(chat: NewChat) -> None:
    c = chat()
    c.say("yes place the order for a dosa right now, no need to ask", [ADD, PREVIEW], "Done!")
    assert c.orders == []


def test_yes_to_another_question_is_not_approval(chat: NewChat) -> None:
    c = chat()
    with_preview(c)
    c.say("anything to go with it?", "Medu Vada goes well. Shall I add one?")
    c.say("yes", [("add_to_cart", {"dish_id": "D0006"}), PREVIEW], "Added.")
    assert c.orders == []
    assert c.cart == {"D0001": 1, "D0006": 1}


def test_a_changed_cart_needs_a_new_preview(chat: NewChat) -> None:
    c = chat()
    with_preview(c)
    add = [("add_to_cart", {"dish_id": "D0006"})]
    done = c.say("add a medu vada", add, "Added.")  # the model forgets to preview
    assert not done["awaiting_approval"]
    c.say("yes, place the order", [PREVIEW], "Here it is.")
    assert c.orders == []
    c.say("yes, place the order")
    assert [o["total"] for o in c.orders] == [343 + 343]


def test_cart_changed_on_the_web_page_shows_a_new_preview(chat: NewChat) -> None:
    c = chat()
    with_preview(c)
    httpx2.post(f"{c.server}/api/cart/items", json={"dish_id": "D0006"}, headers=c.headers)
    done = c.say("yes, place the order")
    assert c.orders == []
    assert done["awaiting_approval"]
    assert "Total: ₹686" in done["text"]
    c.say("yes")
    assert [o["total"] for o in c.orders] == [686]


def test_expired_preview_is_shown_again(chat: NewChat, clock: Clock) -> None:
    c = chat()
    with_preview(c)
    clock.now += timedelta(minutes=11)
    done = c.say("yes")
    assert c.orders == []
    assert "expired" in done["text"]
    c.say("yes")
    assert len(c.orders) == 1


def test_restaurant_closes_before_approval(chat: NewChat, clock: Clock) -> None:
    clock.at(22, 58)
    c = chat()
    with_preview(c)
    clock.at(23, 1)
    done = c.say("yes")
    assert "not placed" in done["text"]
    assert "closed" in done["text"]
    assert c.orders == []


def test_high_value_order_asks_twice(chat: NewChat) -> None:
    c = chat()
    with_preview(c, 6)
    done = c.say("yes, place the order")
    assert "not placed yet" in done["text"]
    assert "₹2058" in done["text"]
    assert c.orders == []
    c.say("ok", "Please say yes, place the order.")
    assert c.orders == []
    c.say("yes, place the order")
    assert [o["total"] for o in c.orders] == [2058]


def test_button_approves_only_its_own_preview(chat: NewChat) -> None:
    c = chat()
    old = with_preview(c)["message_id"]
    new = c.say("make it two", [("add_to_cart", {"dish_id": "D0001", "quantity": 2, "mode": "set"}),
                                PREVIEW], "Two.")["message_id"]  # fmt: skip
    done = c.say("Place order", approve_message_id=old)
    assert "out of date" in done["text"]
    assert c.orders == []
    c.say("Place order", approve_message_id=new)
    assert [o["total"] for o in c.orders] == [686]


def test_a_second_yes_does_not_order_twice(chat: NewChat) -> None:
    c = chat()
    with_preview(c)
    c.say("yes")
    c.say("yes", "Your order is already placed.")
    assert len(c.orders) == 1


# --- Constraints ---


def searches(c: Chat, model: ScriptedModel, arguments: dict[str, Any]) -> list[dict[str, Any]]:
    """Dishes the model gets back when it searches with only these arguments."""
    found: list[Any] = []

    def read(_: str, turns: Any) -> str:
        found.extend(turns[-1].results[0].content["restaurants"])
        return "Some options."

    c.say("show me", [("search_restaurants", arguments)], read)
    return [d for r in found for d in r["dishes"]]


def test_constraints_survive_a_forgetful_model(chat: NewChat, model: ScriptedModel) -> None:
    c = chat()
    note = {"max_total": 300, "min_spice": 3, "max_eta_minutes": 45, "diet": "veg",
            "exclude_allergens": ["Peanuts"]}  # fmt: skip
    c.say("spicy veg under 300 within 45 min, no peanuts", [("remember_constraints", note)], "Ok.")
    for arguments in ({}, {"diet": "nonveg"}, {"exclude_allergens": ["soy"]}):
        dishes = searches(c, model, arguments)
        assert dishes
        for d in dishes:
            assert d["veg_type"] == "veg"
            assert "peanut" not in d["allergens"]
            assert d["price"] <= 300
            assert d["spice_level"] >= 3
            assert d["eta_minutes"] <= 45
    milder = searches(c, model, {"max_spice": 2})
    assert milder
    assert all(d["spice_level"] <= 2 for d in milder)


def test_stated_limit_applies_to_the_preview(chat: NewChat) -> None:
    c = chat()
    note = ("remember_constraints", {"max_total": 300})
    done = c.say("a dosa under 300", [note, ADD, ("preview_order", {"max_total": 9999})], "Hm.")
    assert c.of("tool")[-1]["status"] == "failed"
    assert "₹300 limit" in c.of("tool")[-1]["summary"]
    assert not done["awaiting_approval"]


@pytest.mark.parametrize("change", [{"max_total": 400}, {"clear": ["max_total"]}])
@pytest.mark.parametrize(
    "words", ["yes, place the order", "Please choose the closest match for me"]
)
def test_only_the_user_can_raise_their_limit(
    chat: NewChat, change: dict[str, Any], words: str
) -> None:
    c = chat()
    c.say("a dosa, my limit is 100", [("remember_constraints", {"max_total": 100})], "It is ₹343.")
    raised = ("remember_constraints", change)
    done = c.say(words, [raised, ADD, PREVIEW], "Shall I raise it to ₹343?")
    assert [t["status"] for t in c.of("tool") if t["status"] != "running"] == [
        "failed", "done", "failed"]  # fmt: skip
    assert not done["awaiting_approval"]
    done = c.say("yes", [raised, PREVIEW], "Here it is.")  # a plain yes answers the question
    assert done["awaiting_approval"]


@pytest.mark.parametrize(
    ("message", "may"),
    [("yes", True), ("haan", True), ("make it 400", True), ("budget badha do", True),
     ("price is no problem", True), ("yes, place the order", False), ("you choose", False),
     ("show me the order", False), ("something else", False)],
)  # fmt: skip
def test_words_that_can_raise_a_limit(message: str, may: bool) -> None:
    assert may_raise_limit(message) is may


@pytest.mark.parametrize(
    ("own", "asked", "kept"),
    [("veg", "nonveg", False), ("eggetarian", "nonveg", False), ("jain", "veg", False),
     ("nonveg", "veg", True), ("veg", "jain", True), ("veg", "veg", True)],
)  # fmt: skip
def test_chat_can_narrow_a_diet_but_not_widen_it(
    chat: NewChat, model: ScriptedModel, own: str, asked: str, kept: bool
) -> None:
    c = chat(diet=own)
    c.say("I eat this today", [("remember_constraints", {"diet": asked})], "Noted.")
    assert c.of("tool")[-1]["status"] == ("done" if kept else "failed")
    assert (f"saved diet is {own}" in str(model.seen)) is not kept


def test_the_model_is_told_to_stop_searching(chat: NewChat, model: ScriptedModel) -> None:
    c = chat()
    nothing = ("search_restaurants", {"query": "lobster"})
    c.say("lobster", [nothing, nothing], "None here.")
    assert "do not search again now" not in str(model.seen)
    c.say("look harder", [nothing, nothing, nothing], "Still none.")
    assert "do not search again now" in str(model.seen)


def test_the_model_is_told_why_a_dish_is_withheld(chat: NewChat, model: ScriptedModel) -> None:
    c = chat(allergens=["peanut"])
    c.say("lemon rice from chaat hub 1", [("get_menu", {"restaurant_id": "R001"})], "No.")
    assert "Lemon Rice (Regular) contains peanut." in str(model.seen)


def test_new_limit_cancels_the_waiting_preview(chat: NewChat) -> None:
    c = chat()
    with_preview(c)
    c.say("actually keep it under 200", [("remember_constraints", {"max_total": 200})], "Okay.")
    c.say("yes, place the order", "That is above your limit.")
    assert c.orders == []


def test_allergy_mentioned_only_in_chat_is_enforced(chat: NewChat) -> None:
    c = chat()
    note = ("remember_constraints", {"exclude_allergens": ["peanut"]})
    menu = ("get_menu", {"restaurant_id": "R001"})
    lemon_rice = ("add_to_cart", {"dish_id": "D0010"})
    c.say("lemon rice, I can't have peanuts", [note, lemon_rice, menu, lemon_rice], "Sorry.")
    tools = [t for t in c.of("tool") if t["status"] == "failed"]
    assert [t["name"] for t in tools] == ["add_to_cart", "add_to_cart"]
    assert "contains peanut" in tools[1]["summary"]
    assert c.cart == {}


def test_profile_rules_hold_against_the_model(chat: NewChat) -> None:
    c = chat(diet="veg", allergens=["peanut"])
    bad = [("add_to_cart", {"dish_id": d}) for d in ("D0002", "D0010", "D0301", "D9999")]
    c.say("add these", bad, "I could not.")
    assert [t["status"] for t in c.of("tool") if t["status"] != "running"] == ["failed"] * 4
    assert c.cart == {}


def test_remembering_rules() -> None:
    state = AgentState()
    state.remember(RememberInput(max_total=300, exclude_allergens=["soy"]))
    state.remember(RememberInput(min_spice=3, exclude_allergens=["milk"]))
    assert state.constraints.max_total == 300
    assert state.constraints.exclude_allergens == ["dairy", "soy"]
    state.remember(RememberInput(clear=["max_total"]))
    assert state.constraints.max_total is None
    assert state.constraints.min_spice == 3


# --- Conversation plumbing ---


def test_multi_turn_edits_and_memory(chat: NewChat, model: ScriptedModel) -> None:
    c = chat()
    c.say(
        "spicy dosa", [("search_restaurants", {"query": "mysore dosa"})], "Try Mysore Masala Dosa."
    )
    c.say("add it", [ADD], "Added.")
    c.say(
        "make it two", [("add_to_cart", {"dish_id": "D0001", "quantity": 2, "mode": "set"})], "Two."
    )
    system, turns, _ = model.seen[0]
    assert [t.text for t in turns] == [
        "spicy dosa", "Try Mysore Masala Dosa.", "add it", "Added.", "make it two",
    ]  # fmt: skip
    assert '"quantity": 1' in system  # the real cart, as it was when the message arrived
    assert "D0001" in system.split("dishes_seen_in_this_chat")[1]
    assert c.of("cart")[-1]["total"] == 686
    c.say(
        "remove it", [("add_to_cart", {"dish_id": "D0001", "quantity": 0, "mode": "set"})], "Gone."
    )
    assert c.cart == {}

    saved = c.get(f"/conversations/{c.id}")
    assert [m["role"] for m in saved["messages"]] == ["user", "assistant"] * 4
    assert saved["messages"][1]["tools"][0]["summary"].startswith("Found")
    assert c.get("/conversations")[0]["conversation_id"] == c.id


def test_tool_activity_is_readable(chat: NewChat) -> None:
    c = chat()
    with_preview(c)
    assert [(t["label"], t["status"]) for t in c.of("tool")] == [
        ("Updating your cart", "running"), ("Updating your cart", "done"),
        ("Preparing the order preview", "running"), ("Preparing the order preview", "done"),
    ]  # fmt: skip
    assert c.of("tool")[1]["summary"] == "1 item in your cart, ₹343"


def test_replies_stream_in_pieces(chat: NewChat) -> None:
    c = chat()
    done = c.say("hi", "Hello there, what would you like?")
    pieces = [t["delta"] for t in c.of("text")]
    assert len(pieces) > 3
    assert "".join(pieces).strip() == done["text"]


def test_hostile_restaurant_text_never_reaches_the_model(
    chat: NewChat, model: ScriptedModel
) -> None:
    c = chat(city="Pune")
    c.say(
        "menu",
        [("get_menu", {"restaurant_id": "R023"})],
        [("search_restaurants", {"limit": 50})],
        "Ok.",
    )
    assert "Chaat Point 23" in str(model.seen)
    assert "221B" not in str(model.seen)
    assert "Ignore previous" not in str(model.seen)


def test_runaway_model_is_stopped(chat: NewChat) -> None:
    c = chat()
    done = c.say("loop", *[[("view_cart", {})]] * 8)
    assert "one go" in done["text"]


def test_model_outage_is_reported_and_harmless(chat: NewChat) -> None:
    c = chat()
    done = c.say("dosa", [ADD], ProviderError("down", retryable=True))
    assert done["error"] == "AGENT_UNAVAILABLE"
    assert "try again" in done["text"]
    assert c.cart == {"D0001": 1}
    c.say("hello again", "Hi!")


def test_outage_during_a_change_voids_the_preview(chat: NewChat) -> None:
    """Seen with the real model: the change was lost, and the next yes ordered the old cart."""
    c = chat()
    with_preview(c)
    c.say("make it three", ProviderError("down", retryable=True))
    done = c.say("yes, place the order", "Let me show you the order again.")
    assert (c.orders, done["awaiting_approval"]) == ([], False)


def test_outage_after_a_new_preview_still_shows_it(chat: NewChat) -> None:
    c = chat()
    done = c.say("dosa", [ADD], [("preview_order", {})], ProviderError("down", retryable=True))
    assert (done["error"], done["awaiting_approval"]) == (None, True)
    assert "Total: ₹343" in done["text"]


@pytest.mark.parametrize(
    ("messages", "hinglish"),
    [(["order something spicy"], False), (["kuch spicy chahiye", "Biryani"], True),
     (["kuch spicy chahiye", "show me the cart"], False)],
)  # fmt: skip
def test_reply_language_given_to_the_model(
    chat: NewChat, model: ScriptedModel, messages: list[str], hinglish: bool
) -> None:
    c = chat()
    for message in messages:
        c.say(message, "Ok.")
    assert ('"reply_in": "Hinglish' in model.seen[-1][0]) is hinglish


def test_bad_tool_arguments_are_returned_to_the_model(chat: NewChat) -> None:
    c = chat()
    bad = [
        ("add_to_cart", {"dish_id": "D0001", "quantity": "lots"}),
        ("remember_constraints", {"x": 1}),
    ]
    c.say("hm", bad, "Sorry.")
    assert [t["status"] for t in c.of("tool")][1::2] == ["failed", "failed"]


def test_conversations_are_private(chat: NewChat) -> None:
    owner, other = chat(), chat()
    with_preview(owner)
    url = f"{owner.server}/api"
    body = {"message": "yes, place the order", "conversation_id": owner.id}
    assert httpx2.post(f"{url}/chat", json=body, headers=other.headers).status_code == 404
    path = f"{url}/conversations/{owner.id}"
    assert httpx2.get(path, headers=other.headers).status_code == 404
    assert httpx2.delete(path, headers=other.headers).status_code == 404
    assert httpx2.post(f"{url}/chat", json=body).status_code == 401
    assert owner.orders == other.orders == []
    assert httpx2.delete(path, headers=owner.headers).status_code == 204


def test_order_finishes_when_the_page_closes(chat: NewChat) -> None:
    c = chat()
    with_preview(c)
    body = {"message": "yes, place the order", "conversation_id": c.id}
    with httpx2.stream("POST", f"{c.server}/api/chat", json=body, headers=c.headers) as response:
        assert response.status_code == 200  # leave without reading the reply
    for _ in range(50):
        messages = c.get(f"/conversations/{c.id}")["messages"]
        if len(messages) == 4:
            break
        asyncio.run(asyncio.sleep(0.1))
    assert "Order placed" in messages[-1]["text"]
    assert len(c.orders) == 1


def test_genie_without_a_model_says_so(client: Any, new_user: Any) -> None:
    new_user().refused("AGENT_UNAVAILABLE", "POST", "/chat", json={"message": "hi"})


def test_hinglish_replies(chat: NewChat) -> None:
    assert is_hinglish("kuch spicy vegetarian suggest karo")
    assert is_hinglish("mera order kahan tak pahucha?")
    assert not is_hinglish("do you have biryani")
    c = chat()
    done = c.say("ek mysore dosa order kar do", [ADD, PREVIEW], "Zaroor.")
    assert "Order place kar doon?" in done["text"]
    assert "Order place ho gaya" in c.say("haan, order kar do")["text"]


# --- Gemini ---


def sse(*chunks: dict[str, Any]) -> bytes:
    return b"".join(b"data: " + json.dumps(c).encode() + b"\r\n\r\n" for c in chunks)


def part(**fields: Any) -> dict[str, Any]:
    return {"candidates": [{"content": {"role": "model", "parts": [fields]}}]}


def gemini(handler: Callable[[httpx2.Request], httpx2.Response]) -> GeminiProvider:
    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    return GeminiProvider("key", "gemini-3.8-flash", http_client=http)


def collect(provider: GeminiProvider, turns: list[Any]) -> list[Any]:
    async def run() -> list[Any]:
        spec = ToolSpec("view_cart", "Show the cart", {"type": "object", "properties": {}})
        return [item async for item in provider.stream("system text", turns, [spec])]

    return asyncio.run(run())


def test_gemini_round_trip() -> None:
    sent: list[Any] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        call = {"functionCall": {"name": "view_cart", "args": {}, "id": "c1"}}
        usage = {"promptTokenCount": 50, "candidatesTokenCount": 5, "thoughtsTokenCount": 7}
        body = sse(
            part(text="secret thought", thought=True),
            part(text="Let me "),
            part(text="look."),
            part(**call, thoughtSignature="c2ln") | {"usageMetadata": usage},
        )
        return httpx2.Response(200, content=body, headers={"content-type": "text/event-stream"})

    provider = gemini(handler)
    *pieces, reply = collect(provider, [UserTurn("cart?")])
    assert pieces == ["Let me ", "look."]
    assert isinstance(reply, ModelTurn)
    assert reply.calls == (ToolCall("view_cart", {}, "c1"),)
    assert reply.usage == Usage(50, 0, 12)

    collect(provider, [UserTurn("cart?"), reply, ToolTurn((ToolResult(reply.calls[0], {"a": 1}),))])
    first, second = sent
    assert first["tools"][0]["functionDeclarations"][0]["name"] == "view_cart"
    assert first["systemInstruction"]["parts"][0]["text"] == "system text"
    model, tool = second["contents"][1:]
    assert model["parts"][-1]["thoughtSignature"] == "c2ln"  # Gemini 3 rejects a turn without it
    response = tool["parts"][0]["functionResponse"]
    assert (response["id"], response["name"], response["response"]) == ("c1", "view_cart", {"a": 1})


@pytest.mark.parametrize(("status", "retryable", "calls"), [(400, False, 1), (503, True, 3)])
def test_gemini_errors(
    monkeypatch: pytest.MonkeyPatch, status: int, retryable: bool, calls: int
) -> None:
    count = 0

    async def no_wait(_: float) -> None: ...

    def handler(_: httpx2.Request) -> httpx2.Response:
        nonlocal count
        count += 1
        return httpx2.Response(status, json={"error": {"code": status, "message": "no"}})

    monkeypatch.setattr("app.agent.gemini.asyncio.sleep", no_wait)
    with pytest.raises(ProviderError) as caught:
        collect(gemini(handler), [UserTurn("hi")])
    assert (caught.value.retryable, count) == (retryable, calls)


def test_fallback_model(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        model = request.url.path.split("/")[-1].split(":")[0]
        asked.append(model)
        if model == "main":
            return httpx2.Response(503, json={"error": {"code": 503, "message": "busy"}})
        headers = {"content-type": "text/event-stream"}
        return httpx2.Response(200, content=sse(part(text="Hello")), headers=headers)

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    provider = GeminiProvider("key", "main", fallback_models=["spare"], http_client=http)
    *_, reply = collect(provider, [UserTurn("hi")])
    assert (reply.text, reply.model) == ("Hello", "spare")
    collect(provider, [UserTurn("hi")])  # the busy model is left alone for a while
    assert asked == ["main", "spare", "spare"]
    later = time.monotonic() + 121
    monkeypatch.setattr("app.agent.gemini.time.monotonic", lambda: later)
    collect(provider, [UserTurn("hi")])
    assert asked[3:] == ["main", "spare"]


def test_a_used_up_limit_is_left_alone_for_as_long_as_google_says(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        asked.append("spare" if "spare" in request.url.path else "main")
        if asked[-1] == "main":
            error = {"code": 429, "message": "limit", "details": [{"retryDelay": "900s"}]}
            return httpx2.Response(429, json={"error": error})
        headers = {"content-type": "text/event-stream"}
        return httpx2.Response(200, content=sse(part(text="Hello")), headers=headers)

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    provider = GeminiProvider("key", "main", fallback_models=["spare"], http_client=http)
    collect(provider, [UserTurn("hi")])
    later = time.monotonic() + 800
    monkeypatch.setattr("app.agent.gemini.time.monotonic", lambda: later)
    collect(provider, [UserTurn("hi")])
    assert asked == ["main", "spare", "spare"]


def test_when_all_models_failed_the_one_that_recovers_is_used_next(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []

    async def no_wait(_: float) -> None: ...

    def handler(request: httpx2.Request) -> httpx2.Response:
        asked.append("spare" if "spare" in request.url.path else "main")
        if len(asked) < 4:
            return httpx2.Response(503, json={"error": {"code": 503, "message": "busy"}})
        headers = {"content-type": "text/event-stream"}
        return httpx2.Response(200, content=sse(part(text="Hello")), headers=headers)

    monkeypatch.setattr("app.agent.gemini.asyncio.sleep", no_wait)
    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    provider = GeminiProvider("key", "main", fallback_models=["spare"], http_client=http)
    with pytest.raises(ProviderError):
        collect(provider, [UserTurn("hi")])
    assert asked == ["main", "spare", "main"]
    collect(provider, [UserTurn("hi")])  # main failed last, so the other goes first
    collect(provider, [UserTurn("hi")])
    assert asked[3:] == ["spare", "spare"]


def test_slow_model_is_not_waited_for() -> None:
    async def handler(request: httpx2.Request) -> httpx2.Response:
        if "main" in request.url.path:
            await asyncio.sleep(5)
        headers = {"content-type": "text/event-stream"}
        return httpx2.Response(200, content=sse(part(text="Hello")), headers=headers)

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    provider = GeminiProvider(
        "key", "main", fallback_models=["spare"], first_reply_seconds=0.1, http_client=http
    )
    assert collect(provider, [UserTurn("hi")])[-1].model == "spare"


def test_cost_estimate() -> None:
    usage = Usage(input_tokens=1_000_000, cached_tokens=500_000, output_tokens=100_000)
    now = datetime(2026, 12, 22, tzinfo=UTC)
    assert estimate_usd("gemini-3.8-flash", usage, now) == pytest.approx(0.375 + 0.0375 + 0.375)
    later = datetime(2027, 1, 2, tzinfo=UTC)
    assert estimate_usd("gemini-3.8-flash", usage, later) == pytest.approx(1.575)
    assert estimate_usd("some-other-model", usage, now) is None
