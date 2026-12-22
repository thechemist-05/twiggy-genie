"""Ideas for right now. They only choose among dishes that already fit the person's profile."""

from datetime import datetime

from sqlalchemy.orm import Session

from app.domain import mealtimes
from app.repositories import catalog as catalog_rows
from app.schemas import SearchFilters, SuggestedDish, SuggestionsView, WeatherView
from app.services import catalog, memory
from app.services.accounts import Principal

HOW_MANY = 6


def view(
    session: Session, who: Principal, weather: WeatherView | None, now: datetime
) -> SuggestionsView:
    period = mealtimes.period(now)
    limits = SearchFilters(max_price=who.default_budget, limit=50, dishes_per_restaurant=25)
    candidates = catalog.search(session, who, limits, now).restaurants
    if not candidates:  # everything is closed, so suggest what can be ordered for later
        anywhere = limits.model_copy(update={"open_only": False})
        candidates = [
            r for r in catalog.search(session, who, anywhere, now).restaurants if r.taking_preorders
        ]
    liked = _liked_cuisines(session, who, now)
    restaurants = sorted(candidates, key=lambda r: (r.cuisine not in liked, -r.rating))
    picks: list[SuggestedDish] = []
    used: set[str] = set()
    for idea in mealtimes.ideas(period, weather.kind if weather else None):
        match = next(
            (
                SuggestedDish(
                    **d.model_dump(),
                    restaurant_name=r.name,
                    cuisine=r.cuisine,
                    preorder=r.taking_preorders,
                )
                for r in restaurants
                if r.restaurant_id not in used
                for d in r.dishes
                if idea in d.name
            ),
            None,
        )
        if match:
            used.add(match.restaurant_id)
            picks.append(match)
    return SuggestionsView(period=period, city=who.city, weather=weather, dishes=picks[:HOW_MANY])


def _liked_cuisines(session: Session, who: Principal, now: datetime) -> set[str]:
    found = (
        catalog_rows.dish(session, u.items[0].dish_id)
        for u in memory.view(session, who, now).usuals
        if u.items
    )
    return {d.restaurant.cuisine for d in found if d}
