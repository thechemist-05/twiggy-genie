"""Restaurant search and menus."""

import re
from datetime import datetime
from typing import Literal

from sqlalchemy.orm import Session

from app.config import get_settings
from app.domain.allergens import is_verifiable
from app.domain.enums import Diet, VegType
from app.domain.geo import CITY_CENTRES, distance_km, travel_minutes
from app.domain.hours import closed_reason, next_opening
from app.domain.suitability import DIET_ALLOWS, Conflict, find_conflicts
from app.errors import DomainError, ErrorCode
from app.models import Dish, Restaurant
from app.repositories import catalog
from app.schemas import (
    ConflictView,
    DishView,
    MatchingDish,
    Menu,
    MenuDish,
    RestaurantMatch,
    RestaurantView,
    SearchFilters,
    SearchResult,
    SortBy,
)
from app.services.accounts import Principal, delivery_address

Point = tuple[float, float]


def closed(restaurant: Restaurant, now: datetime) -> str | None:
    """Why the restaurant cannot take an order now, or None. The only availability decision."""
    return closed_reason(
        name=restaurant.name,
        is_open=restaurant.is_open,
        open_hours=restaurant.open_hours,
        now=now,
        enforce_hours=get_settings().enforce_open_hours,
    )


def distance_to(restaurant: Restaurant, point: Point) -> float:
    return distance_km((restaurant.lat, restaurant.lng), point)


def user_point(session: Session, who: Principal) -> Point:
    """The default address, or the centre of the profile city when there is none yet."""
    address = delivery_address(session, who)
    return (address.lat, address.lng) if address else CITY_CENTRES[who.city]


def conflicts_for(dish: Dish, who: Principal) -> list[Conflict]:
    return find_conflicts(
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        dish_allergens=[a.allergen_code for a in dish.allergens],
        allergens_known=dish.allergens_known,
        diet=who.diet,
        avoid=who.allergens,
    )


def restaurant_view(restaurant: Restaurant, point: Point, now: datetime) -> RestaurantView:
    reason = closed(restaurant, now)
    later = reason is not None and restaurant.is_open
    return RestaurantView(
        restaurant_id=restaurant.id,
        name=restaurant.name,
        city=restaurant.city,
        cuisine=restaurant.cuisine,
        rating=restaurant.rating,
        price_band=restaurant.price_band,
        open_hours=restaurant.open_hours,
        accepting_orders=reason is None,
        closed_reason=reason,
        taking_preorders=later,
        opens_at=next_opening(restaurant.open_hours, now) if later else None,
        distance_km=round(distance_to(restaurant, point), 1),
    )


def dish_view(dish: Dish) -> DishView:
    return DishView(
        dish_id=dish.id,
        restaurant_id=dish.restaurant_id,
        name=dish.name,
        price=dish.price,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=sorted(a.allergen_code for a in dish.allergens),
        allergens_known=dish.allergens_known,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        available=dish.is_available,
    )


def _words(query: str | None) -> list[str]:
    """'Paneer Biryanis' -> ['paneer', 'biryani']."""
    found = re.findall(r"[^\W_]+", (query or "").lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in found]


def _name_has(restaurant: Restaurant, words: list[str]) -> bool:
    parts = _words(restaurant.name)
    return all(word in parts for word in words)


def _veg_types(who: Principal, narrower: Diet | None) -> frozenset[VegType]:
    allowed = DIET_ALLOWS[who.diet]
    return allowed & DIET_ALLOWS[narrower] if narrower else allowed


def search(session: Session, who: Principal, filters: SearchFilters, now: datetime) -> SearchResult:
    city = filters.city or who.city
    centre = CITY_CENTRES[city]
    # Looking at another city: measure from its centre, not from an address far away.
    point = user_point(session, who)
    if distance_km(point, centre) > get_settings().delivery_radius_km * 2:
        point = centre

    in_scope = catalog.restaurants(
        session,
        city=city,
        cuisine=filters.cuisine,
        restaurant_id=filters.restaurant_id,
        min_rating=filters.min_rating,
    )
    candidates = [r for r in in_scope if not (filters.open_only and closed(r, now))]
    avoid = who.allergens | set(filters.exclude_allergens)
    words = _words(filters.query)

    def matching(
        restaurants: list[Restaurant], words: list[str], *, any_price_or_spice: bool = False
    ) -> list[Dish]:
        limits = SearchFilters() if any_price_or_spice else filters
        found = catalog.dishes(
            session,
            restaurant_ids=[r.id for r in restaurants],
            veg_types=_veg_types(who, filters.diet),
            jain_only=Diet.JAIN in (who.diet, filters.diet),
            exclude_allergens=avoid,
            require_known_allergens=bool(avoid),
            min_price=limits.min_price,
            max_price=limits.max_price,
            min_spice=limits.min_spice,
            max_spice=limits.max_spice,
            words=words,
        )
        # SQL narrows the rows. The shared rule has the last word on what is suitable.
        return [
            d
            for d in found
            if not find_conflicts(
                name=d.name,
                veg_type=d.veg_type,
                jain_friendly=d.jain_friendly,
                dish_allergens=[a.allergen_code for a in d.allergens],
                allergens_known=d.allergens_known,
                diet=who.diet,
                avoid=avoid,
            )
        ]

    matched_on: Literal["filters", "dish_or_cuisine", "restaurant_name"]
    matched_on = "dish_or_cuisine" if words else "filters"
    dishes = matching(candidates, words)
    if words and not dishes:
        # Nothing on a menu fits, so the words may be a restaurant's name.
        named = [r for r in candidates if _name_has(r, words)]
        if named:
            matched_on, dishes = "restaurant_name", matching(named, [])

    travel = {r.id: travel_minutes(distance_to(r, point)) for r in candidates}
    grouped: dict[str, list[MatchingDish]] = {}
    for dish in dishes:
        eta = dish.prep_minutes + travel[dish.restaurant_id]
        if filters.max_eta_minutes is None or eta <= filters.max_eta_minutes:
            grouped.setdefault(dish.restaurant_id, []).append(
                MatchingDish(**dish_view(dish).model_dump(), eta_minutes=eta)
            )

    def dish_key(d: MatchingDish) -> tuple[float, ...]:
        if filters.sort is SortBy.PRICE:
            return (d.price, -d.rating)
        if filters.sort is SortBy.ETA:
            return (d.eta_minutes, -d.rating)
        return (-d.rating, d.price)

    matches = []
    for restaurant in candidates:
        options = sorted(grouped.get(restaurant.id, []), key=lambda d: (*dish_key(d), d.dish_id))
        if options:
            view = restaurant_view(restaurant, point, now)
            matches.append(
                RestaurantMatch(
                    **view.model_dump(),
                    matching_dish_count=len(options),
                    dishes=options[: filters.dishes_per_restaurant],
                )
            )
    if filters.sort is SortBy.RATING:
        matches.sort(key=lambda m: (-m.rating, m.restaurant_id))
    else:
        matches.sort(key=lambda m: (*dish_key(m.dishes[0]), -m.rating, m.restaurant_id))

    matches.sort(key=lambda m: (not m.accepting_orders, not m.taking_preorders))  # open first

    notes = []
    unlabelled = sorted(code for code in avoid if not is_verifiable(code))
    if unlabelled:
        notes.append(
            f"The menu data does not label {', '.join(unlabelled)}. Dishes that cannot be shown "
            "to be free of it are left out."
        )
    left_out = [r for r in in_scope if r not in candidates]
    named_but_closed = [r for r in left_out if words and _name_has(r, words)]
    if not matches:
        for r in named_but_closed:
            notes.append(
                f"{r.name} is closed now but takes pre-orders for later."
                if r.is_open
                else f"{r.name} is closed now and cannot take orders."
            )
    if left_out and not matches:
        hours = ", ".join(sorted({r.open_hours for r in left_out if r.is_open}))
        notes.append(
            f"{len(left_out)} of {len(in_scope)} restaurants in this search are closed now"
            + (
                f". Hours are {hours} India time. Set open_only to false to see those that take "
                "pre-orders for later."
                if hours
                else "."
            )
        )
    if filters.cuisine and not words and not matches:
        # Without this a caller cannot tell "no such food here" from "nothing here at all".
        everywhere = catalog.restaurants(
            session, city=city, cuisine=None, restaurant_id=None, min_rating=None
        )
        others = {
            d.restaurant_id
            for d in matching([r for r in everywhere if not closed(r, now)], [])
            if d.restaurant_id not in {r.id for r in candidates}
        }
        notes.insert(
            0,
            f"{len(candidates)} {filters.cuisine} restaurants are open in {city}, but none has a "
            f"dish that fits. {len(others)} restaurants with other cuisines do. Search without "
            "the cuisine to see them.",
        )
    if words and not matches and candidates:
        # Tells a caller whether trying again with other limits could help.
        wider = matching(candidates, words, any_price_or_spice=True)
        notes.insert(
            0,
            f"{len(wider)} suitable dishes match these words but not the price, spice or time "
            f"limits. The cheapest is ₹{min(d.price for d in wider)}."
            if wider
            else "No suitable dish at these restaurants matches these words at any price.",
        )
    return SearchResult(
        city=city,
        total_restaurants=len(matches),
        matched_on=matched_on,
        restaurants=matches[: filters.limit],
        notes=notes,
    )


def get_restaurant(
    session: Session, who: Principal, restaurant_id: str, now: datetime
) -> RestaurantView:
    return restaurant_view(
        _existing_restaurant(session, restaurant_id), user_point(session, who), now
    )


def _existing_restaurant(session: Session, restaurant_id: str) -> Restaurant:
    restaurant = catalog.restaurant(session, restaurant_id)
    if restaurant is None:
        raise DomainError(ErrorCode.NOT_FOUND, f"There is no restaurant {restaurant_id}.")
    return restaurant


def _menu_dish(dish: Dish, who: Principal) -> MenuDish:
    conflicts = conflicts_for(dish, who)
    return MenuDish(
        **dish_view(dish).model_dump(),
        suitable_for_you=not conflicts,
        conflicts=[ConflictView(code=c.code, message=c.message) for c in conflicts],
    )


def get_menu(session: Session, who: Principal, restaurant_id: str, now: datetime) -> Menu:
    restaurant = _existing_restaurant(session, restaurant_id)
    return Menu(
        restaurant=restaurant_view(restaurant, user_point(session, who), now),
        dishes=[_menu_dish(d, who) for d in catalog.menu(session, restaurant_id)],
    )


def get_dish(session: Session, who: Principal, dish_id: str) -> MenuDish:
    dish = catalog.dish(session, dish_id)
    if dish is None:
        raise DomainError(ErrorCode.NOT_FOUND, f"There is no dish {dish_id}.")
    return _menu_dish(dish, who)
