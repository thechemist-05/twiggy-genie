"""What Genie carries from one message to the next, kept as data rather than left to the model."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import Diet
from app.schemas import Allergens, Budget, Rupees

MAX_KNOWN_DISHES = 60
Spice = Annotated[int, Field(ge=0, le=5)]


class Constraints(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_total: Budget | None = None
    max_price_per_dish: Rupees | None = None
    min_spice: Spice | None = None
    max_spice: Spice | None = None
    max_eta_minutes: Annotated[int, Field(gt=0, le=600)] | None = None
    cuisine: Annotated[str, Field(max_length=80)] | None = None
    diet: Diet | None = None
    exclude_allergens: Allergens = []
    servings: Annotated[int, Field(ge=1, le=50)] | None = None


ConstraintName = Literal[
    "max_total", "max_price_per_dish", "min_spice", "max_spice", "max_eta_minutes",
    "cuisine", "diet", "exclude_allergens", "servings",
]  # fmt: skip


class RememberInput(Constraints):
    """Arguments of the `remember_constraints` tool."""

    clear: Annotated[
        list[ConstraintName], Field(description="Constraints the user has dropped")
    ] = []


class KnownDish(BaseModel):
    """A dish some tool returned in this conversation."""

    dish_id: str
    name: str
    restaurant_id: str
    restaurant: str
    price: int
    spice_level: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    allergens_known: bool
    eta_minutes: int | None = None


class PendingOrder(BaseModel):
    """A preview waiting for the user's approval. The model is never shown this."""

    confirmation_id: str
    total: int
    expires_at: datetime
    second: bool = False
    deliver_at: datetime | None = None  # the time of a pre-order
    message_id: int | None = None  # the reply that showed it


class AgentState(BaseModel):
    constraints: Constraints = Constraints()
    known_dishes: list[KnownDish] = []
    pending: PendingOrder | None = None

    def remember(self, data: RememberInput) -> None:
        sent = data.model_dump(exclude_unset=True, exclude={"clear"})
        current = self.constraints.model_dump()
        for dropped in data.clear:
            current[dropped] = [] if dropped == "exclude_allergens" else None
        for name, value in sent.items():
            if name == "exclude_allergens":
                # Allergens add up. One is dropped only when the user takes it back.
                value = sorted({*current[name], *value})
            if value is not None:
                current[name] = value
        self.constraints = Constraints.model_validate(current)

    def learn(self, dishes: list[KnownDish]) -> None:
        fresh = {d.dish_id: d for d in dishes}
        older = [d for d in self.known_dishes if d.dish_id not in fresh]
        self.known_dishes = [*fresh.values(), *older][:MAX_KNOWN_DISHES]

    def find(self, dish_id: str) -> KnownDish | None:
        return next((d for d in self.known_dishes if d.dish_id == dish_id), None)

    def dump(self) -> dict[str, Any]:
        return self.model_dump(mode="json")
