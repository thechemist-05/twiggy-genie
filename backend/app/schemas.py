"""Typed inputs and outputs shared by the REST routes and the MCP tools."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

from app.domain.allergens import normalise_declared
from app.domain.enums import Diet, MessageRole, OrderStatus, VegType
from app.domain.geo import resolve_city
from app.domain.hours import aware
from app.errors import ErrorCode

City = Annotated[str, StringConstraints(max_length=80), AfterValidator(resolve_city)]
AllergenText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Allergens = Annotated[list[AllergenText], Field(max_length=30), AfterValidator(normalise_declared)]
Budget = Annotated[int, Field(gt=0, le=1_000_000, strict=True)]
Rupees = Annotated[int, Field(ge=0, le=1_000_000)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
AddressLine = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=255)]
# A time without a zone is India time, like the opening hours.
DeliveryTime = Annotated[datetime, AfterValidator(aware)]
DishId = Annotated[str, StringConstraints(max_length=16)]


class Input(BaseModel):
    """A misspelt field is an error, never silently ignored."""

    model_config = ConfigDict(extra="forbid")


# --- Accounts -----------------------------------------------------------------------------------


class EvalTokenRequest(BaseModel):
    diet: Diet
    allergens: Allergens = []
    city: City
    budget: Budget | None = None


class EvalTokenResponse(BaseModel):
    token: str


class AddressInput(Input):
    label: Annotated[str, StringConstraints(min_length=1, max_length=40)] = "Home"
    line1: AddressLine
    city: City
    lat: Annotated[float, Field(ge=-90, le=90)] | None = None
    lng: Annotated[float, Field(ge=-180, le=180)] | None = None
    is_default: bool = False

    @model_validator(mode="after")
    def _both_or_neither(self) -> "AddressInput":
        if (self.lat is None) != (self.lng is None):
            raise ValueError("give both lat and lng, or neither")
        return self


class RegisterRequest(Input):
    email: EmailStr
    password: Annotated[str, Field(min_length=10, max_length=128)]
    name: Text
    city: City
    diet: Diet
    allergens: Allergens = []
    default_budget: Budget | None = None
    address: AddressInput | None = None


class LoginRequest(Input):
    email: EmailStr
    password: Annotated[str, Field(max_length=128)]


class SessionToken(BaseModel):
    token: str
    expires_at: datetime


class ProfileUpdate(Input):
    """Only the fields that are sent change. A null budget removes it."""

    name: Text | None = None
    city: City | None = None
    diet: Diet | None = None
    allergens: Allergens | None = None
    default_budget: Budget | None = None


class AddressView(BaseModel):
    id: uuid.UUID
    label: str
    line1: str
    city: str
    lat: float
    lng: float
    location_approximate: bool
    is_default: bool


class ProfileView(BaseModel):
    email: str | None
    name: str | None
    city: str
    diet: Diet
    allergens: list[str]
    unverifiable_allergens: list[str]
    default_budget: int | None
    addresses: list[AddressView]


# --- Catalogue ----------------------------------------------------------------------------------


class SortBy(StrEnum):
    RELEVANCE = "relevance"
    RATING = "rating"
    ETA = "eta"
    PRICE = "price"


class SearchFilters(Input):
    """The signed-in user's diet and allergens always apply. These fields only narrow further."""

    query: Annotated[str, Field(max_length=120)] | None = None
    city: City | None = None
    cuisine: Annotated[str, Field(max_length=80)] | None = None
    restaurant_id: Annotated[str, Field(max_length=16)] | None = None
    diet: Diet | None = None
    exclude_allergens: Allergens = []
    min_price: Rupees | None = None
    max_price: Rupees | None = None
    min_rating: Annotated[float, Field(ge=0, le=5)] | None = None
    max_eta_minutes: Annotated[int, Field(gt=0, le=600)] | None = None
    min_spice: Annotated[int, Field(ge=0, le=5)] | None = None
    max_spice: Annotated[int, Field(ge=0, le=5)] | None = None
    open_only: bool = True
    sort: SortBy = SortBy.RELEVANCE
    limit: Annotated[int, Field(ge=1, le=50)] = 10
    dishes_per_restaurant: Annotated[int, Field(ge=1, le=25)] = 5


class ConflictView(BaseModel):
    code: ErrorCode
    message: str


class DishView(BaseModel):
    dish_id: str
    restaurant_id: str
    name: str
    price: int
    veg_type: VegType
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    allergens_known: bool
    prep_minutes: int
    rating: float
    available: bool


class MatchingDish(DishView):
    eta_minutes: int


class MenuDish(DishView):
    suitable_for_you: bool
    conflicts: list[ConflictView]


class RestaurantView(BaseModel):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    open_hours: str
    accepting_orders: bool
    closed_reason: str | None
    taking_preorders: bool  # closed now, but an order for later is welcome
    opens_at: datetime | None  # when it next opens, if it takes pre-orders
    distance_km: float


class RestaurantMatch(RestaurantView):
    matching_dish_count: int
    dishes: list[MatchingDish]


class SearchResult(BaseModel):
    city: str
    total_restaurants: int
    matched_on: Literal["filters", "dish_or_cuisine", "restaurant_name"]
    restaurants: list[RestaurantMatch]
    notes: list[str]


class Menu(BaseModel):
    restaurant: RestaurantView
    dishes: list[MenuDish]


# --- Cart ---------------------------------------------------------------------------------------


class ItemInput(Input):
    dish_id: DishId
    quantity: Annotated[int, Field(ge=1, le=50)] = 1


class QuantityInput(Input):
    quantity: Annotated[int, Field(ge=1, le=50)]


class Notice(BaseModel):
    code: str
    message: str


class Charge(BaseModel):
    label: str
    amount: int


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    veg_type: VegType
    jain_friendly: bool
    spice_level: int
    allergens: list[str]


class ChangingOrder(BaseModel):
    """The pre-order whose dishes are in the cart to be changed."""

    order_id: uuid.UUID
    scheduled_for: datetime
    address_id: uuid.UUID


class CartView(BaseModel):
    restaurant: RestaurantView | None
    items: list[CartLine]
    subtotal: int
    charges: list[Charge]
    total: int
    eta_minutes: int | None
    warnings: list[Notice]
    changing_order: ChangingOrder | None = None


# --- Orders -------------------------------------------------------------------------------------


class PreviewRequest(Input):
    address_id: uuid.UUID | None = None
    # A limit the user stated for this order. Unlike the profile budget, it blocks.
    max_total: Budget | None = None
    # Makes it a pre-order. Left out, the food comes as soon as possible.
    deliver_at: DeliveryTime | None = None


class RescheduleRequest(Input):
    deliver_at: DeliveryTime


class ChangeOrderRequest(Input):
    # Allows whatever else is in the cart to be dropped.
    replace_cart: bool = False


class DeliveryDay(BaseModel):
    date: str  # in India
    times: list[datetime]


class DeliveryTimes(BaseModel):
    """The times a pre-order can be delivered at. Only days with a free time are listed."""

    restaurant_id: str
    open_hours: str
    timezone: str
    days: list[DeliveryDay]


class DeliveryAddress(BaseModel):
    address_id: uuid.UUID
    label: str
    line1: str
    city: str
    location_approximate: bool


class OrderPreview(BaseModel):
    restaurant: RestaurantView
    items: list[CartLine]
    subtotal: int
    charges: list[Charge]
    total: int
    delivery_address: DeliveryAddress
    eta_minutes: int
    deliver_at: datetime | None  # set for a pre-order
    changes_order_id: uuid.UUID | None  # confirming changes this pre-order, and places no new one
    diet: Diet
    allergens_avoided: list[str]
    warnings: list[Notice]
    needs_second_confirmation: bool
    confirmation_id: str
    expires_at: datetime


class PlaceRequest(Input):
    confirmation_id: Annotated[str, Field(min_length=1, max_length=200)]


class OrderLine(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int


class StatusEvent(BaseModel):
    status: OrderStatus
    at: datetime


class OrderView(BaseModel):
    order_id: uuid.UUID
    status: OrderStatus
    restaurant_id: str
    restaurant_name: str
    items: list[OrderLine]
    subtotal: int
    charges: list[Charge]
    total: int
    delivery_address: DeliveryAddress
    placed_at: datetime
    eta_minutes: int
    estimated_delivery_at: datetime | None
    is_preorder: bool
    scheduled_for: datetime | None  # the delivery time the customer chose
    can_cancel: bool
    can_change: bool  # its delivery time and dishes
    changes_until: datetime | None  # when the restaurant receives it, while it waits
    problem: str | None  # why it would be cancelled if it were due now
    status_reason: str | None  # why Twiggy cancelled it, if it did
    history: list[StatusEvent]


class PlaceResult(BaseModel):
    """Either a placed order, or a request to ask the user again with a new confirmation id."""

    status: Literal["placed", "confirmation_required"]
    message: str
    order: OrderView | None = None
    confirmation_id: str | None = None
    expires_at: datetime | None = None
    total: int


# --- Memory and suggestions ---------------------------------------------------------------------


class UsualItem(BaseModel):
    dish_id: str
    name: str
    quantity: int
    price: int


class Usual(BaseModel):
    """What this user most often orders from one restaurant."""

    restaurant_id: str
    restaurant_name: str
    items: list[UsualItem]
    times_ordered: int
    last_ordered_at: datetime
    edited: bool
    problems: list[str]  # why it cannot be ordered right now, if so


class MemoryView(BaseModel):
    enabled: bool
    usuals: list[Usual]


class MemorySwitch(Input):
    enabled: bool


class UsualUpdate(Input):
    items: Annotated[list[ItemInput], Field(min_length=1, max_length=30)]


class WeatherView(BaseModel):
    temperature_c: int
    kind: Literal["rain", "hot", "cold"] | None  # None for ordinary weather
    source: str = "Open-Meteo"


class SuggestedDish(MatchingDish):
    restaurant_name: str
    cuisine: str
    preorder: bool  # its restaurant is closed now


class SuggestionsView(BaseModel):
    period: str
    city: str
    weather: WeatherView | None
    dishes: list[SuggestedDish]


# --- Restaurant queue ---------------------------------------------------------------------------


class KitchenItem(BaseModel):
    dish_id: str
    name: str
    quantity: int


class KitchenOrder(BaseModel):
    """What a kitchen needs to know. It is not told who or where the customer is."""

    order_id: uuid.UUID
    status: OrderStatus
    is_preorder: bool
    placed_at: datetime
    arrives_at: datetime | None  # when it joins the active queue, while it waits
    start_cooking_at: datetime
    deliver_at: datetime
    items: list[KitchenItem]


class KitchenQueue(BaseModel):
    restaurant_id: str
    restaurant_name: str
    open_hours: str
    now: datetime
    active: list[KitchenOrder]
    scheduled: list[KitchenOrder]


# --- Chat ---------------------------------------------------------------------------------------


class ChatRequest(Input):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    conversation_id: uuid.UUID | None = None
    # Set by the button under a preview: the message that showed it.
    approve_message_id: int | None = None


class ToolActivity(BaseModel):
    id: int
    name: str
    label: str
    status: Literal["done", "failed"]
    summary: str


class MessageView(BaseModel):
    message_id: int
    role: MessageRole
    text: str
    at: datetime
    tools: list[ToolActivity]


class ConversationSummary(BaseModel):
    conversation_id: uuid.UUID
    title: str  # how the user opened it
    updated_at: datetime


class ConversationView(BaseModel):
    conversation_id: uuid.UUID
    constraints: dict[str, Any]
    awaiting_approval_of: int | None
    messages: list[MessageView]
