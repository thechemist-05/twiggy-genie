"""Conversations: storage around each Genie turn, and the event stream that shows it live."""

import asyncio
import logging
import textwrap
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app import clock
from app.agent.genie import Commerce, Genie, TurnResult
from app.agent.pricing import estimate_usd
from app.agent.provider import ModelTurn, Provider, Turn, Usage, UserTurn
from app.agent.state import AgentState
from app.config import get_settings
from app.db import transaction
from app.domain.enums import MessageRole
from app.domain.hours import spoken
from app.errors import DomainError, ErrorCode
from app.models import Conversation
from app.repositories import conversations
from app.schemas import ConversationSummary, ConversationView, MessageView, ToolActivity
from app.services import memory, orders, weather
from app.services.accounts import Principal

log = logging.getLogger(__name__)

HISTORY_MESSAGES = 12
Event = tuple[str, dict[str, Any]]


@dataclass
class _Loaded:
    conversation_id: uuid.UUID
    state: AgentState
    history: list[Turn]
    last_reply_id: int | None
    recent_orders: list[dict[str, Any]]
    usual_orders: list[dict[str, Any]]


def _owned(session: Session, who: Principal, conversation_id: uuid.UUID) -> Conversation:
    found = conversations.get(session, who.user_id, conversation_id)
    if found is None:
        raise DomainError(ErrorCode.NOT_FOUND, "You have no conversation with that id.")
    return found


def _open(who: Principal, conversation_id: uuid.UUID | None) -> uuid.UUID:
    with transaction() as session:
        if conversation_id:
            return _owned(session, who, conversation_id).id
        conversation = Conversation(user_id=who.user_id, state=AgentState().dump())
        session.add(conversation)
        session.flush()
        return conversation.id


def _load(who: Principal, conversation_id: uuid.UUID, message: str, now: datetime) -> _Loaded:
    """Read what the turn needs, then store the user's message."""
    with transaction() as session:
        conversation = _owned(session, who, conversation_id)
        past = conversations.messages(session, conversation_id, HISTORY_MESSAGES)
        history: list[Turn] = [
            UserTurn(m.content) if m.role is MessageRole.USER else ModelTurn(m.content)
            for m in past
        ]
        # A failed turn can leave two user messages in a row. That is fine for the model.
        conversations.add_message(session, conversation_id, MessageRole.USER, message)
        return _Loaded(
            conversation_id=conversation_id,
            state=AgentState.model_validate(conversation.state),
            history=history,
            last_reply_id=past[-1].id if past and past[-1].role is MessageRole.ASSISTANT else None,
            recent_orders=[
                {
                    "order_id": str(o.order_id),
                    "status": o.status.value,
                    "restaurant": o.restaurant_name,
                    "restaurant_id": o.restaurant_id,
                    "items": [f"{i.quantity} x {i.name} ({i.dish_id})" for i in o.items],
                    "total": o.total,
                    "deliver_at": spoken(o.scheduled_for) if o.scheduled_for else None,
                }
                for o in orders.order_history(session, who, now, limit=3)
            ],
            usual_orders=[
                {
                    "restaurant": u.restaurant_name,
                    "restaurant_id": u.restaurant_id,
                    "items": [f"{i.quantity} x {i.name} ({i.dish_id})" for i in u.items],
                    "times_ordered": u.times_ordered,
                    "problems_now": u.problems,
                }
                for u in memory.view(session, who, now).usuals[:5]
            ],
        )


def _save(
    who: Principal, loaded: _Loaded, result: TurnResult, usage: dict[str, Any], now: datetime
) -> int:
    with transaction() as session:
        conversation = _owned(session, who, loaded.conversation_id)
        message = conversations.add_message(
            session,
            conversation.id,
            MessageRole.ASSISTANT,
            result.text,
            result.trace,
            usage,
        )
        if loaded.state.pending and loaded.state.pending.message_id is None:
            loaded.state.pending.message_id = message.id
        conversation.state = loaded.state.dump()
        conversation.updated_at = now
        return message.id


class ChatService:
    """Runs turns in the background, so an order already approved is finished and recorded even if
    the person closes the page."""

    def __init__(self, provider: Provider | None) -> None:
        self._provider = provider
        self._busy: set[uuid.UUID] = set()
        self._tasks: set[asyncio.Task[None]] = set()

    async def close(self) -> None:
        if self._tasks:
            await asyncio.wait(self._tasks, timeout=30)

    async def send(
        self,
        who: Principal,
        token: str,
        message: str,
        conversation_id: uuid.UUID | None,
        approve_message_id: int | None,
    ) -> AsyncIterator[Event]:
        """Start the turn and return its events. Problems with the request are raised here, before
        any streaming begins."""
        if self._provider is None:
            raise DomainError(ErrorCode.AGENT_UNAVAILABLE, "Genie has no model configured.")
        opened = await run_in_threadpool(_open, who, conversation_id)
        if opened in self._busy:
            raise DomainError(ErrorCode.CONVERSATION_BUSY, "Genie is still answering.")
        self._busy.add(opened)
        queue: asyncio.Queue[Event | None] = asyncio.Queue()
        queue.put_nowait(("conversation", {"conversation_id": str(opened)}))
        task = asyncio.create_task(
            self._turn(queue, self._provider, who, token, message, opened, approve_message_id)
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

        async def events() -> AsyncIterator[Event]:
            while (event := await queue.get()) is not None:
                yield event

        return events()

    async def _turn(
        self,
        queue: "asyncio.Queue[Event | None]",
        provider: Provider,
        who: Principal,
        token: str,
        message: str,
        conversation_id: uuid.UUID,
        approve_message_id: int | None,
    ) -> None:
        async def emit(kind: str, data: dict[str, Any]) -> None:
            queue.put_nowait((kind, data))

        settings, started = get_settings(), time.perf_counter()
        try:
            loaded = await run_in_threadpool(_load, who, conversation_id, message, clock.utc_now())
            outside = await run_in_threadpool(weather.current, who.city)
            async with Commerce.connect(settings.internal_mcp_url, token) as commerce:
                genie = Genie(
                    provider=provider,
                    commerce=commerce,
                    who=who,
                    state=loaded.state,
                    now=clock.utc_now(),
                    emit=emit,
                    max_steps=settings.agent_max_steps,
                    recent_orders=loaded.recent_orders,
                    usual_orders=loaded.usual_orders,
                    weather=outside.model_dump(exclude={"source"}) if outside else None,
                )
                result = await genie.run(
                    loaded.history,
                    message,
                    last_reply_id=loaded.last_reply_id,
                    approve_message_id=approve_message_id,
                )
            used = sum(result.usage.values(), Usage())
            costs = [estimate_usd(m, u, clock.utc_now()) for m, u in result.usage.items()]
            usage = {
                "models": sorted(result.usage),
                "model_calls": result.model_calls,
                "tool_calls": len(result.trace),
                "input_tokens": used.input_tokens,
                "cached_tokens": used.cached_tokens,
                "output_tokens": used.output_tokens,
                "estimated_usd": None if None in costs else sum(c for c in costs if c),
                "latency_ms": round((time.perf_counter() - started) * 1000),
            }
            reply_id = await run_in_threadpool(_save, who, loaded, result, usage, clock.utc_now())
            pending = loaded.state.pending
            await emit(
                "done",
                {
                    "message_id": reply_id,
                    "text": result.text,
                    "awaiting_approval": pending is not None and pending.message_id == reply_id,
                    "error": result.error,
                    "usage": usage,
                },
            )
        except Exception:
            log.exception("chat turn failed")
            await emit("error", {"code": "INTERNAL", "message": "Something went wrong. Try again."})
        finally:
            self._busy.discard(conversation_id)
            queue.put_nowait(None)


def list_conversations(session: Session, who: Principal) -> list[ConversationSummary]:
    return [
        ConversationSummary(
            conversation_id=c.id,
            title=textwrap.shorten(opening, 60, placeholder="…") or "New chat",
            updated_at=c.updated_at,
        )
        for c, opening in conversations.recent(session, who.user_id, 20)
    ]


def get_conversation(
    session: Session, who: Principal, conversation_id: uuid.UUID
) -> ConversationView:
    conversation = _owned(session, who, conversation_id)
    state = AgentState.model_validate(conversation.state)
    return ConversationView(
        conversation_id=conversation.id,
        constraints=state.constraints.model_dump(mode="json", exclude_defaults=True),
        awaiting_approval_of=state.pending.message_id if state.pending else None,
        messages=[
            MessageView(
                message_id=m.id,
                role=m.role,
                text=m.content,
                at=m.created_at,
                tools=[ToolActivity.model_validate(t) for t in m.tool_calls],
            )
            for m in conversations.messages(session, conversation_id, 200)
        ],
    )


def delete_conversation(session: Session, who: Principal, conversation_id: uuid.UUID) -> None:
    if not conversations.remove(session, who.user_id, conversation_id):
        raise DomainError(ErrorCode.NOT_FOUND, "You have no conversation with that id.")
