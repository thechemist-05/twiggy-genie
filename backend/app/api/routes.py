"""REST routes. Each one calls a single service function and contains no rules of its own."""

import asyncio
import json
import secrets
import time
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse

from app import clock
from app.api.deps import BearerToken, CurrentUser, Now, SessionDep, limiter, rate_limit
from app.config import get_settings
from app.db import transaction
from app.domain.enums import OrderStatus
from app.errors import DomainError, ErrorCode
from app.schemas import (
    AddressInput,
    AddressView,
    CartView,
    ChangeOrderRequest,
    ChatRequest,
    ConversationSummary,
    ConversationView,
    DeliveryTimes,
    EvalTokenRequest,
    EvalTokenResponse,
    ItemInput,
    KitchenQueue,
    LoginRequest,
    MemorySwitch,
    MemoryView,
    Menu,
    MenuDish,
    OrderPreview,
    OrderView,
    PlaceRequest,
    PreviewRequest,
    ProfileUpdate,
    ProfileView,
    QuantityInput,
    RegisterRequest,
    RescheduleRequest,
    RestaurantView,
    SearchFilters,
    SearchResult,
    SessionToken,
    SuggestionsView,
    UsualUpdate,
    WeatherView,
)
from app.services import (
    accounts,
    carts,
    catalog,
    kitchen,
    memory,
    order_status,
    orders,
    preorders,
    suggestions,
    weather,
)
from app.services import chat as chat_service
from app.services.chat import ChatService

router = APIRouter(prefix="/api")
_STREAM_HEADERS = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}


@router.post(
    "/eval/token",
    tags=["evaluation"],
    dependencies=[Depends(rate_limit("eval", lambda: get_settings().evaluation_tokens_per_minute))],
)
def create_evaluation_token(
    data: EvalTokenRequest, session: SessionDep, now: Now
) -> EvalTokenResponse:
    """Create a fresh user with this profile and return a bearer token for it."""
    return EvalTokenResponse(token=accounts.create_evaluation_user(session, data, now))


_auth_limit = Depends(rate_limit("auth", lambda: get_settings().login_attempts_per_minute * 3))


@router.post("/auth/register", tags=["auth"], status_code=201, dependencies=[_auth_limit])
def register(data: RegisterRequest, session: SessionDep, now: Now) -> SessionToken:
    return accounts.register(session, data, now)


@router.post("/auth/login", tags=["auth"], dependencies=[_auth_limit])
def login(data: LoginRequest, session: SessionDep, now: Now) -> SessionToken:
    # Also limited per account, so spreading guesses over many addresses does not help.
    limiter.check(f"login:{data.email.lower()}", get_settings().login_attempts_per_minute)
    return accounts.login(session, data.email, data.password, now)


@router.post("/auth/logout", tags=["auth"], status_code=204)
def logout(user: CurrentUser, session: SessionDep, now: Now) -> None:
    accounts.logout(session, user, now)


@router.get("/me", tags=["profile"])
def get_me(user: CurrentUser, session: SessionDep) -> ProfileView:
    return accounts.get_profile(session, user)


@router.patch("/me", tags=["profile"])
def update_me(data: ProfileUpdate, user: CurrentUser, session: SessionDep) -> ProfileView:
    return accounts.update_profile(session, user, data)


@router.post("/me/addresses", tags=["profile"], status_code=201)
def add_address(data: AddressInput, user: CurrentUser, session: SessionDep) -> AddressView:
    return accounts.add_address(session, user, data)


@router.post("/me/addresses/{address_id}/default", tags=["profile"])
def set_default_address(
    address_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> AddressView:
    return accounts.make_default_address(session, user, address_id)


@router.delete("/me/addresses/{address_id}", tags=["profile"], status_code=204)
def delete_address(address_id: uuid.UUID, user: CurrentUser, session: SessionDep, now: Now) -> None:
    accounts.remove_address(session, user, address_id, now)


@router.get("/me/memory", tags=["memory"])
def get_memory(user: CurrentUser, session: SessionDep, now: Now) -> MemoryView:
    return memory.view(session, user, now)


@router.patch("/me/memory", tags=["memory"])
def switch_memory(
    data: MemorySwitch, user: CurrentUser, session: SessionDep, now: Now
) -> MemoryView:
    return memory.switch(session, user, data.enabled, now)


@router.put("/me/memory/usuals/{restaurant_id}", tags=["memory"])
def edit_usual(
    restaurant_id: str, data: UsualUpdate, user: CurrentUser, session: SessionDep, now: Now
) -> MemoryView:
    return memory.edit(session, user, restaurant_id, data.items, now)


@router.delete("/me/memory/usuals/{restaurant_id}", tags=["memory"])
def forget_usual(
    restaurant_id: str, user: CurrentUser, session: SessionDep, now: Now
) -> MemoryView:
    return memory.forget(session, user, restaurant_id, now)


@router.post("/me/memory/usuals/{restaurant_id}/cart", tags=["memory"])
def order_usual(restaurant_id: str, user: CurrentUser, session: SessionDep, now: Now) -> CartView:
    return memory.order_again(session, user, restaurant_id, now)


def _weather(user: CurrentUser) -> WeatherView | None:
    return weather.current(user.city)


@router.get("/suggestions", tags=["catalogue"])
def get_suggestions(
    user: CurrentUser,
    outside: Annotated[WeatherView | None, Depends(_weather)],
    session: SessionDep,
    now: Now,
) -> SuggestionsView:
    return suggestions.view(session, user, outside, now)


@router.get("/restaurants", tags=["catalogue"])
def search_restaurants(
    filters: Annotated[SearchFilters, Query()], user: CurrentUser, session: SessionDep, now: Now
) -> SearchResult:
    return catalog.search(session, user, filters, now)


@router.get("/restaurants/{restaurant_id}", tags=["catalogue"])
def get_restaurant(
    restaurant_id: str, user: CurrentUser, session: SessionDep, now: Now
) -> RestaurantView:
    return catalog.get_restaurant(session, user, restaurant_id, now)


@router.get("/restaurants/{restaurant_id}/menu", tags=["catalogue"])
def get_menu(restaurant_id: str, user: CurrentUser, session: SessionDep, now: Now) -> Menu:
    return catalog.get_menu(session, user, restaurant_id, now)


@router.get("/dishes/{dish_id}", tags=["catalogue"])
def get_dish(dish_id: str, user: CurrentUser, session: SessionDep) -> MenuDish:
    return catalog.get_dish(session, user, dish_id)


@router.get("/cart", tags=["cart"])
def view_cart(user: CurrentUser, session: SessionDep, now: Now) -> CartView:
    return carts.view_cart(session, user, now)


@router.post("/cart/items", tags=["cart"])
def add_item(data: ItemInput, user: CurrentUser, session: SessionDep, now: Now) -> CartView:
    return carts.change_item(session, user, data.dish_id, data.quantity, now)


@router.patch("/cart/items/{dish_id}", tags=["cart"])
def set_quantity(
    dish_id: str, data: QuantityInput, user: CurrentUser, session: SessionDep, now: Now
) -> CartView:
    return carts.change_item(session, user, dish_id, data.quantity, now, mode="update")


@router.delete("/cart/items/{dish_id}", tags=["cart"])
def remove_item(dish_id: str, user: CurrentUser, session: SessionDep, now: Now) -> CartView:
    return carts.remove_item(session, user, dish_id, now)


@router.delete("/cart", tags=["cart"])
def clear_cart(user: CurrentUser, session: SessionDep, now: Now) -> CartView:
    return carts.clear(session, user, now)


@router.get("/cart/delivery-times", tags=["cart"])
def cart_delivery_times(
    user: CurrentUser, session: SessionDep, now: Now, address_id: uuid.UUID | None = None
) -> DeliveryTimes:
    """When this cart could be delivered as a pre-order. Each time can go in `deliver_at`."""
    return preorders.times_for_cart(session, user, address_id, now)


@router.post("/orders/preview", tags=["orders"])
def preview_order(
    data: PreviewRequest, user: CurrentUser, session: SessionDep, now: Now
) -> OrderPreview:
    return orders.preview_order(
        session,
        user,
        now,
        address_id=data.address_id,
        max_total=data.max_total,
        deliver_at=data.deliver_at,
    )


@router.post("/orders", tags=["orders"], status_code=201, response_model=OrderView)
def place_order(
    data: PlaceRequest, user: CurrentUser, session: SessionDep, now: Now
) -> OrderView | Response:
    """201 with the order, or 409 with a second confirmation id for a high-value order."""
    result = orders.place_order(session, user, data.confirmation_id, now)
    if result.order:
        return result.order
    # Returned, not raised: the second confirmation must be committed.
    error = DomainError(
        ErrorCode.HIGH_VALUE_CONFIRMATION_REQUIRED,
        result.message,
        **result.model_dump(mode="json", include={"confirmation_id", "expires_at", "total"}),
    )
    return JSONResponse(error.body(), status_code=error.http_status)


@router.get("/orders", tags=["orders"])
def order_history(
    user: CurrentUser,
    session: SessionDep,
    now: Now,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[OrderView]:
    return orders.order_history(session, user, now, limit, offset)


@router.get("/orders/{order_id}", tags=["orders"])
def track_order(order_id: uuid.UUID, user: CurrentUser, session: SessionDep, now: Now) -> OrderView:
    return orders.track_order(session, user, order_id, now)


@router.post("/orders/{order_id}/cancel", tags=["orders"])
def cancel_order(
    order_id: uuid.UUID, user: CurrentUser, session: SessionDep, now: Now
) -> OrderView:
    return orders.cancel_order(session, user, order_id, now)


@router.get("/orders/{order_id}/delivery-times", tags=["orders"])
def order_delivery_times(
    order_id: uuid.UUID, user: CurrentUser, session: SessionDep, now: Now
) -> DeliveryTimes:
    return preorders.times_for_order(session, user, order_id, now)


@router.patch("/orders/{order_id}/schedule", tags=["orders"])
def reschedule_order(
    order_id: uuid.UUID, data: RescheduleRequest, user: CurrentUser, session: SessionDep, now: Now
) -> OrderView:
    """Move a waiting pre-order to another delivery time."""
    return preorders.reschedule(session, user, order_id, data.deliver_at, now)


@router.post("/orders/{order_id}/change", tags=["orders"])
def change_order(
    order_id: uuid.UUID, data: ChangeOrderRequest, user: CurrentUser, session: SessionDep, now: Now
) -> CartView:
    """Put a waiting pre-order's dishes in the cart. Placing that cart changes the same order."""
    return preorders.change_dishes(session, user, order_id, data.replace_cart, now)


@router.get("/kitchen/orders", tags=["restaurant"])
def kitchen_queue(session: SessionDep, now: Now, token: BearerToken) -> KitchenQueue:
    """A restaurant's active queue and its pre-orders to come. Needs that restaurant's own key."""
    return kitchen.queue(session, kitchen.authenticate(session, token), now)


@router.get("/internal/advance-orders", include_in_schema=False)
def advance_orders(token: BearerToken) -> dict[str, int]:
    """For the host's scheduler, where no thread moves the orders."""
    secret = get_settings().cron_secret
    if not secret or not secrets.compare_digest(token.encode(), secret.get_secret_value().encode()):
        raise DomainError(ErrorCode.UNAUTHENTICATED, "This address is for the scheduler only.")
    return {"steps": order_status.run_pass()}


def _read_order(user: accounts.Principal, order_id: uuid.UUID) -> OrderView:
    order_status.catch_up()
    with transaction() as session:
        return orders.track_order(session, user, order_id, clock.utc_now())


@router.get("/orders/{order_id}/events", tags=["orders"])
async def order_events(
    order_id: uuid.UUID, user: CurrentUser, request: Request
) -> StreamingResponse:
    """Server-Sent Events: the order now, then again after each change, until it is finished."""
    first = await run_in_threadpool(_read_order, user, order_id)  # 404 before the stream starts

    async def stream() -> AsyncIterator[str]:
        order, last_sent = first, time.monotonic()
        yield f"event: status\ndata: {order.model_dump_json()}\n\n"
        while order.estimated_delivery_at is not None and not await request.is_disconnected():
            # A pre-order can wait for days, so it is looked at less often until it is released.
            await asyncio.sleep(3 if order.status is OrderStatus.SCHEDULED else 1)
            latest = await run_in_threadpool(_read_order, user, order_id)
            if latest != order:
                order, last_sent = latest, time.monotonic()
                yield f"event: status\ndata: {order.model_dump_json()}\n\n"
            elif time.monotonic() - last_sent > 15:
                last_sent = time.monotonic()
                yield ": keep-alive\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers=_STREAM_HEADERS,
    )


@router.post("/chat", tags=["genie"])
async def chat(
    data: ChatRequest, user: CurrentUser, token: BearerToken, request: Request
) -> StreamingResponse:
    """Talk to Genie. Server-Sent Events: conversation, text, tool, cart, preview, confirm_again,
    order, and finally done or error."""
    limiter.check(f"chat:{user.user_id}", get_settings().chat_messages_per_minute)
    service: ChatService = request.app.state.chat
    events = await service.send(
        user, token, data.message, data.conversation_id, data.approve_message_id
    )

    async def stream() -> AsyncIterator[str]:
        async for kind, body in events:
            yield f"event: {kind}\ndata: {json.dumps(body, ensure_ascii=False)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers=_STREAM_HEADERS)


@router.get("/conversations", tags=["genie"])
def list_conversations(user: CurrentUser, session: SessionDep) -> list[ConversationSummary]:
    return chat_service.list_conversations(session, user)


@router.get("/conversations/{conversation_id}", tags=["genie"])
def get_conversation(
    conversation_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> ConversationView:
    return chat_service.get_conversation(session, user, conversation_id)


@router.delete("/conversations/{conversation_id}", tags=["genie"], status_code=204)
def delete_conversation(conversation_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> None:
    chat_service.delete_conversation(session, user, conversation_id)
