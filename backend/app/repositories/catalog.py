from collections.abc import Collection, Sequence
from typing import Any

from sqlalchemy import ColumnElement, exists, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.domain.enums import VegType
from app.models import Dish, DishAllergen, Restaurant


def restaurant(session: Session, restaurant_id: str) -> Restaurant | None:
    return session.get(Restaurant, restaurant_id)


def restaurants(
    session: Session,
    *,
    city: str,
    cuisine: str | None = None,
    restaurant_id: str | None = None,
    min_rating: float | None = None,
) -> list[Restaurant]:
    statement = select(Restaurant).where(Restaurant.city == city).order_by(Restaurant.id)
    if cuisine:
        statement = statement.where(func.lower(Restaurant.cuisine) == cuisine.strip().lower())
    if restaurant_id:
        statement = statement.where(Restaurant.id == restaurant_id)
    if min_rating is not None:
        statement = statement.where(Restaurant.rating >= min_rating)
    return list(session.scalars(statement))


def dish(session: Session, dish_id: str) -> Dish | None:
    return session.scalar(
        select(Dish)
        .where(Dish.id == dish_id)
        .options(selectinload(Dish.allergens), selectinload(Dish.restaurant))
        .execution_options(populate_existing=True)
    )


def menu(session: Session, restaurant_id: str) -> list[Dish]:
    return list(
        session.scalars(
            select(Dish)
            .where(Dish.restaurant_id == restaurant_id)
            .options(selectinload(Dish.allergens))
            .order_by(Dish.id)
        )
    )


def _word_match(column: Any, word: str) -> ColumnElement[bool]:
    """Match a word at the start of any word in the column. `word` is alphanumeric only."""
    return column.op("~*")(rf"\m{word}")  # type: ignore[no-any-return]


def dishes(
    session: Session,
    *,
    restaurant_ids: Collection[str],
    veg_types: Collection[VegType],
    jain_only: bool,
    exclude_allergens: Collection[str],
    require_known_allergens: bool,
    min_price: int | None,
    max_price: int | None,
    min_spice: int | None,
    max_spice: int | None,
    words: Sequence[str],
) -> list[Dish]:
    """Available dishes that meet every filter. Each word must be in the dish name or cuisine."""
    statement = (
        select(Dish)
        .join(Dish.restaurant)
        .where(
            Dish.restaurant_id.in_(restaurant_ids), Dish.veg_type.in_(veg_types), Dish.is_available
        )
        .options(selectinload(Dish.allergens))
        .order_by(Dish.id)
    )
    if jain_only:
        statement = statement.where(Dish.jain_friendly)
    if exclude_allergens:
        statement = statement.where(
            ~exists().where(
                DishAllergen.dish_id == Dish.id, DishAllergen.allergen_code.in_(exclude_allergens)
            )
        )
    if require_known_allergens:
        statement = statement.where(Dish.allergens_known)
    if min_price is not None:
        statement = statement.where(Dish.price >= min_price)
    if max_price is not None:
        statement = statement.where(Dish.price <= max_price)
    if min_spice is not None:
        statement = statement.where(Dish.spice_level >= min_spice)
    if max_spice is not None:
        statement = statement.where(Dish.spice_level <= max_spice)
    for word in words:
        statement = statement.where(
            or_(_word_match(Dish.name, word), _word_match(Restaurant.cuisine, word))
        )
    return list(session.scalars(statement))
