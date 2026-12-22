"""What suits the hour and the weather. Dish names are the ones on the menus."""

from datetime import datetime

from app.domain.hours import IST

_BY_PERIOD: dict[str, tuple[str, ...]] = {
    "breakfast": ("Idli Sambar", "Masala Dosa", "Rava Upma", "Medu Vada", "Aloo Paratha"),
    "lunch": ("Veg Thali", "Biryani", "Dal Makhani", "Millet Khichdi", "Butter Chicken",
              "Chole Bhature", "Lemon Rice"),
    "evening snacks": ("Vada Pav", "Pav Bhaji", "Bhel Puri", "Pani Puri", "Dabeli",
                       "Chicken Kathi Roll", "Sprouts Chaat"),
    "dinner": ("Paneer Butter Masala", "Biryani", "Butter Chicken", "Kadai Paneer", "Dal Makhani",
               "Veg Hakka Noodles", "Rogan Josh", "Millet Khichdi", "Jeera Rice"),
    "late night": ("Chicken Kathi Roll", "Fried Rice", "Biryani", "Chocolate Brownie",
                   "Gulab Jamun"),
}  # fmt: skip
_BY_WEATHER: dict[str, tuple[str, ...]] = {
    "rain": ("Vada Pav", "Pav Bhaji", "Medu Vada", "Veg Manchurian"),
    "hot": ("Fruit Custard", "Paneer Tikka Salad", "Sprouts Chaat", "Quinoa Salad"),
    "cold": ("Dal Makhani", "Rogan Josh", "Millet Khichdi", "Gulab Jamun"),
}


def period(now: datetime) -> str:
    hour = now.astimezone(IST).hour
    for name, start, end in (("breakfast", 5, 11), ("lunch", 11, 16), ("evening snacks", 16, 19),
                             ("dinner", 19, 23)):  # fmt: skip
        if start <= hour < end:
            return name
    return "late night"


def ideas(period_name: str, weather: str | None) -> tuple[str, ...]:
    """Dish names, best first. Weather leads, but only when it is out of the ordinary."""
    return _BY_WEATHER.get(weather or "", ())[:2] + _BY_PERIOD[period_name]
