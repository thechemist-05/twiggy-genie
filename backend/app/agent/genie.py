"""One turn of a Genie conversation.

The model chooses among seven MCP tools and one local note-taking tool. The eighth MCP tool,
place_order, is never offered to it: this module calls place_order, and only when the user's own
message approves the preview they were shown.
"""

import json
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, cast

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from pydantic import ValidationError

from app.agent import render
from app.agent.approval import approves, may_raise_limit
from app.agent.language import is_hinglish
from app.agent.prompt import build_prompt, compact
from app.agent.provider import (
    ModelTurn,
    Provider,
    ProviderError,
    ToolCall,
    ToolResult,
    ToolSpec,
    ToolTurn,
    Turn,
    Usage,
    UserTurn,
)
from app.agent.state import AgentState, KnownDish, PendingOrder, RememberInput
from app.domain.enums import Diet, VegType
from app.domain.suitability import DIET_ALLOWS, find_conflicts
from app.services.accounts import Principal

log = logging.getLogger(__name__)

PLACE_ORDER = "place_order"
ENOUGH_SEARCHES = 3
STOP_SEARCHING = (
    "Several searches found nothing, so do not search again now. If the user left the choice to "
    "you and dishes_seen_in_this_chat has a dish within their limits, add and preview it. If not, "
    "say what you could not find and offer the closest dish you have seen."
)
REMEMBER = ToolSpec(
    name="remember_constraints",
    description=(
        "Record limits and needs the user stated, so they apply for the rest of the conversation. "
        "Send only what is new or changed. Use clear for ones the user has dropped."
    ),
    input_schema=RememberInput.model_json_schema(),
)
Emit = Callable[[str, dict[str, Any]], Awaitable[None]]


class Commerce:
    """Genie's connection to the MCP server, signed in with the user's own token."""

    def __init__(self, client: Client) -> None:
        self._client = client

    @classmethod
    @asynccontextmanager
    async def connect(cls, url: str, token: str) -> AsyncIterator["Commerce"]:
        headers = {"Authorization": f"Bearer {token}"}
        http = httpx2.AsyncClient(headers=headers, timeout=30, trust_env=False)
        async with http, Client(streamable_http_client(url, http_client=http)) as client:
            yield cls(client)

    async def tools(self) -> list[ToolSpec]:
        listed = await self._client.list_tools()
        return [ToolSpec(t.name, t.description or "", t.input_schema) for t in listed.tools]

    async def call(self, name: str, arguments: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Return the result and whether it failed."""
        result = await self._client.call_tool(name, arguments)
        if not result.is_error:
            return cast(dict[str, Any], result.structured_content), False
        text = getattr(result.content[0], "text", "") if result.content else ""
        try:
            return cast(dict[str, Any], json.loads(text)), True
        except ValueError:
            return _error("INVALID_ARGUMENTS", text[:500]), True


def _error(code: str, message: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message}}


@dataclass
class TurnResult:
    text: str
    trace: list[dict[str, Any]]
    usage: dict[str, Usage]  # per model
    model_calls: int
    error: str | None = None


@dataclass
class Genie:
    provider: Provider
    commerce: Commerce
    who: Principal
    state: AgentState
    now: datetime
    emit: Emit
    max_steps: int = 8
    recent_orders: list[dict[str, Any]] = field(default_factory=list)
    usual_orders: list[dict[str, Any]] = field(default_factory=list)
    weather: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        self._text: list[str] = []
        self._trace: list[dict[str, Any]] = []
        self._usage: dict[str, Usage] = {}
        self._model_calls = 0
        self._preview: dict[str, Any] | None = None
        self._cart: dict[str, Any] = {}
        self._hinglish = False
        self._message = ""

    async def run(
        self,
        history: Sequence[Turn],
        message: str,
        *,
        last_reply_id: int | None = None,
        approve_message_id: int | None = None,
    ) -> TurnResult:
        """`approve_message_id` is set when the user pressed the button under a preview."""
        self._message = message
        self._hinglish = is_hinglish(message)
        if len(message.split()) <= 2 and not self._hinglish:  # "Biryani" could be either
            earlier = [t.text for t in history if isinstance(t, UserTurn)]
            self._hinglish = bool(earlier) and is_hinglish(earlier[-1])
        pending = self.state.pending
        if approve_message_id is not None:
            # A button under an old preview must not approve a newer one.
            approved = pending is not None and pending.message_id == approve_message_id
            if not approved:
                await self._say("That preview is out of date. Ask me to show the order again.")
                return self._finish()
        else:
            shown_last = pending is not None and pending.message_id == last_reply_id
            approved = pending is not None and approves(message, preview_just_shown=shown_last)
        if approved and pending is not None:
            await self._place(pending)
            return self._finish()
        return await self._converse(history, message)

    # --- Ordering: no model involved ---

    async def _place(self, pending: PendingOrder) -> None:
        self.state.pending = None
        result, failed = await self._use(
            ToolCall(PLACE_ORDER, {"confirmation_id": pending.confirmation_id})
        )
        code = result["error"]["code"] if failed else None
        if code == "CONFIRMATION_USED" and result["error"]["details"].get("order_id"):
            # An earlier approval went through but its reply was lost.
            order_id = result["error"]["details"]["order_id"]
            order, failed = await self._use(ToolCall("track_order", {"order_id": order_id}))
            if not failed:
                await self._placed(order)
                return
        if code in ("CONFIRMATION_EXPIRED", "CART_CHANGED", "CONFIRMATION_USED"):
            # Never place something the user has not seen: show the current order and ask again.
            await self._say(
                render.refused_text(result["error"]["message"], self._hinglish) + "\n\n"
            )
            again = {"deliver_at": pending.deliver_at.isoformat()} if pending.deliver_at else {}
            _, failed = await self._use(ToolCall("preview_order", self._preview_arguments(again)))
            if not failed:
                await self._show_preview()
            return
        if failed:
            await self._say(render.refused_text(result["error"]["message"], self._hinglish))
            return
        if result["status"] == "confirmation_required":
            self.state.pending = PendingOrder(
                confirmation_id=result["confirmation_id"],
                total=result["total"],
                expires_at=result["expires_at"],
                second=True,
                deliver_at=pending.deliver_at,
            )
            await self.emit("confirm_again", {"total": result["total"]})
            await self._say(render.ask_again_text(result["total"], self._hinglish))
            return
        await self._placed(result["order"])

    async def _placed(self, order: dict[str, Any]) -> None:
        self.state.constraints = self.state.constraints.model_copy(
            update={"max_total": None, "servings": None}  # these belonged to the finished order
        )
        await self.emit("order", order)
        await self._say(render.placed_text(order, self._hinglish))

    # --- Conversation ---

    async def _converse(self, history: Sequence[Turn], message: str) -> TurnResult:
        offered = [t for t in await self.commerce.tools() if t.name != PLACE_ORDER]
        tools = [*offered, REMEMBER]
        allowed = {t.name for t in tools}
        self._cart, _ = await self.commerce.call("view_cart", {})
        turns: list[Turn] = [*history, UserTurn(message)]
        empty_searches = 0
        error = None
        try:
            for _ in range(self.max_steps):
                reply = await self._ask_model(turns, tools)
                if not reply.calls:
                    break
                results = []
                for call in reply.calls:
                    if call.name in allowed:
                        result, failed = await self._use(call)
                    else:
                        result, failed = _error("NO_SUCH_TOOL", "That tool does not exist."), True
                    shown = result if failed else compact(call.name, result)
                    if (
                        call.name == "search_restaurants"
                        and not failed
                        and not result["restaurants"]
                    ):
                        empty_searches += 1
                        if empty_searches >= ENOUGH_SEARCHES:
                            shown["notes"] = [*shown["notes"], STOP_SEARCHING]
                    results.append(ToolResult(call, shown))
                turns += [reply, ToolTurn(tuple(results))]
            else:
                log.warning("agent step limit reached")
                await self._say(
                    "I could not finish that in one go. Could you tell me the one thing you want "
                    "most, such as a dish or a restaurant?"
                )
        except ProviderError as exc:
            log.warning("model unavailable", extra={"reason": str(exc)})
            # A preview made in this turn shows the cart as it is now, so it can stand on its own.
            if self._preview is None:
                error = "AGENT_UNAVAILABLE"
                # The message may have asked for a change that was not made, so an earlier preview
                # may no longer be what the user wants. It needs a fresh one.
                self.state.pending = None
                if "".join(self._text).strip():
                    await self._say("\n\n")
                await self._say(
                    "I am having trouble thinking right now. Please try again in a minute."
                    if exc.retryable
                    else "I cannot answer right now because of a setup problem on our side."
                )
        if self._preview is not None and self.state.pending is not None:
            await self._show_preview()
        elif not "".join(self._text).strip():
            await self._say("Sorry, I did not catch that. What would you like to eat?")
        return self._finish(error)

    async def _ask_model(self, turns: Sequence[Turn], tools: Sequence[ToolSpec]) -> ModelTurn:
        system = build_prompt(
            self.who,
            self.state,
            self._cart,
            self.recent_orders,
            self.now,
            hinglish=self._hinglish,
            usual_orders=self.usual_orders,
            weather=self.weather,
        )
        self._model_calls += 1
        reply: ModelTurn | None = None
        spoken = False
        async for item in self.provider.stream(system, turns, tools):
            if isinstance(item, ModelTurn):
                reply = item
            else:
                if not spoken and "".join(self._text).strip():
                    await self._say("\n\n")
                spoken = True
                await self._say(item)
        if reply is None:
            raise ProviderError("The model sent no reply", retryable=True)
        model = reply.model or self.provider.model
        self._usage[model] = self._usage.get(model, Usage()) + reply.usage
        return reply

    async def _say(self, text: str) -> None:
        self._text.append(text)
        await self.emit("text", {"delta": text})

    async def _show_preview(self) -> None:
        assert self._preview is not None  # noqa: S101  (both callers have just set it)
        if "".join(self._text).strip():
            await self._say("\n\n")
        visible = {k: v for k, v in self._preview.items() if k != "confirmation_id"}
        await self.emit("preview", visible)
        await self._say(render.preview_text(self._preview, self._hinglish))

    def _finish(self, error: str | None = None) -> TurnResult:
        text = "".join(self._text).strip()
        return TurnResult(text, self._trace, self._usage, self._model_calls, error)

    # --- Tools ---

    async def _use(self, call: ToolCall) -> tuple[dict[str, Any], bool]:
        """Run one tool, show it in the activity trace and keep the conversation state current."""
        entry: dict[str, Any] = {
            "id": len(self._trace) + 1,
            "name": call.name,
            "label": render.tool_label(call.name),
        }
        await self.emit("tool", {**entry, "status": "running"})
        started = time.perf_counter()
        arguments = self._arguments(call)
        blocked = self._conversation_conflict(call.name, arguments)
        if blocked:
            result, failed = blocked, True
        elif call.name == REMEMBER.name:
            result, failed = self._remember(arguments)
        else:
            result, failed = await self.commerce.call(call.name, arguments)
        entry["status"] = "failed" if failed else "done"
        entry["summary"] = render.tool_summary(call.name, result, failed)
        await self.emit("tool", entry)
        secret = call.name == PLACE_ORDER
        self._trace.append(
            entry
            | {
                "arguments": {} if secret else arguments,
                "error": result["error"]["code"] if failed else None,
                "ms": round((time.perf_counter() - started) * 1000),
            }
        )
        if not failed:
            await self._absorb(call.name, result)
        return result, failed

    def _arguments(self, call: ToolCall) -> dict[str, Any]:
        arguments = {k: v for k, v in call.arguments.items() if v is not None}
        if call.name == "search_restaurants":
            return self._search_arguments(arguments)
        if call.name == "preview_order":
            return self._preview_arguments(arguments)
        return arguments

    def _search_arguments(self, sent: dict[str, Any]) -> dict[str, Any]:
        """Remembered constraints apply even when the model forgets to pass them."""
        kept = self.state.constraints
        merged = dict(sent)
        avoid = {str(a) for a in sent.get("exclude_allergens") or []} | set(kept.exclude_allergens)
        if avoid:
            merged["exclude_allergens"] = sorted(avoid)
        if kept.diet:
            merged["diet"] = kept.diet.value
        defaults: dict[str, Any] = {
            "max_price": kept.max_price_per_dish or kept.max_total,
            "max_eta_minutes": kept.max_eta_minutes,
        }
        if "min_spice" not in sent and "max_spice" not in sent:  # one bound replaces both
            defaults |= {"min_spice": kept.min_spice, "max_spice": kept.max_spice}
        for name, value in defaults.items():
            if value is not None:
                merged.setdefault(name, value)
        return merged

    def _preview_arguments(self, sent: dict[str, Any]) -> dict[str, Any]:
        limit = self.state.constraints.max_total
        # The limit is what the user said, not what the model passes.
        rest = {k: v for k, v in sent.items() if k != "max_total"}
        return rest | ({"max_total": limit} if limit else {})

    def _conversation_conflict(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        """The server enforces the profile. This enforces what was said only in the chat, such as
        "no soy today"."""
        kept = self.state.constraints
        if name != "add_to_cart" or not (kept.diet or kept.exclude_allergens):
            return None
        dish_id = str(args.get("dish_id", ""))
        if args.get("mode") == "set" and args.get("quantity") == 0:
            return None
        dish = self.state.find(dish_id)
        if dish is None:
            message = "Look this dish up with search_restaurants or get_menu before adding it."
            return _error("CHECK_DISH_FIRST", message)
        conflicts = find_conflicts(
            name=dish.name,
            veg_type=VegType(dish.veg_type),
            jain_friendly=dish.jain_friendly,
            dish_allergens=dish.allergens,
            allergens_known=dish.allergens_known,
            diet=kept.diet or self.who.diet,
            avoid=kept.exclude_allergens,
        )
        if not conflicts:
            return None
        return _error(conflicts[0].code.value, " ".join(c.message for c in conflicts))

    def _remember(self, arguments: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        kept = self.state.constraints
        try:
            data = RememberInput.model_validate(arguments)
            own = self.who.diet
            looser = data.diet and (
                not DIET_ALLOWS[data.diet] <= DIET_ALLOWS[own]
                or (own is Diet.JAIN and data.diet is not Diet.JAIN)
            )
            if looser:
                message = (
                    f"This user's saved diet is {own.value}, and only they can change it, in "
                    "Settings. Until then no other food can be offered or ordered. Say so, and "
                    "suggest only dishes that a search returned."
                )
                return _error("DIET_NOT_CHANGED", message), True
            for name, limit, wanted in (
                ("max_total", kept.max_total, data.max_total),
                ("max_price_per_dish", kept.max_price_per_dish, data.max_price_per_dish),
            ):
                raised = name in data.clear or (wanted or 0) > (limit or 0)
                if limit and raised and not may_raise_limit(self._message):
                    message = (
                        f"The user has not agreed to spend more than ₹{limit}. Keep that limit. "
                        "Offer something within it, or ask whether to raise it and to what amount."
                    )
                    return _error("LIMIT_NOT_RAISED", message), True
            self.state.remember(data)
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
            )
            return _error("INVALID_ARGUMENTS", problems), True
        # A new limit applies to the order as well, so an earlier preview no longer stands.
        self.state.pending = self._preview = None
        return self.state.constraints.model_dump(mode="json", exclude_defaults=True), False

    async def _absorb(self, name: str, result: dict[str, Any]) -> None:
        if name == "search_restaurants":
            self.state.learn(
                [_known(d, r["name"]) for r in result["restaurants"] for d in r["dishes"]]
            )
        elif name == "get_menu":
            suitable = [d for d in result["dishes"] if d["suitable_for_you"]]
            self.state.learn([_known(d, result["restaurant"]["name"]) for d in suitable])
        elif name == "add_to_cart":
            self._cart = result
            self.state.pending = self._preview = None
            await self.emit("cart", result)
        elif name == "preview_order":
            self._preview = result
            self.state.pending = PendingOrder(
                confirmation_id=result["confirmation_id"],
                total=result["total"],
                expires_at=result["expires_at"],
                deliver_at=result["deliver_at"],
            )


def _known(dish: dict[str, Any], restaurant: str) -> KnownDish:
    return KnownDish(
        restaurant=restaurant, **{k: v for k, v in dish.items() if k in KnownDish.model_fields}
    )
