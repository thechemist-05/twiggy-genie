"""Cities, distance and the delivery-time estimate."""

import math

# Straight-line distance is lengthened to approximate roads, then covered at a city average speed.
ROAD_FACTOR = 1.3
AVERAGE_SPEED_KMH = 25
EARTH_RADIUS_KM = 6371.0

CITY_CENTRES: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}
_ALIASES = {"bangalore": "Bengaluru", "bombay": "Mumbai", "new delhi": "Delhi", "madras": "Chennai"}


def resolve_city(value: str) -> str:
    key = " ".join(value.lower().split())
    for city in CITY_CENTRES:
        if city.lower() == key:
            return city
    if key in _ALIASES:
        return _ALIASES[key]
    raise ValueError(f"city must be one of {', '.join(CITY_CENTRES)}")


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def travel_minutes(km: float) -> int:
    return math.ceil(km * ROAD_FACTOR / AVERAGE_SPEED_KMH * 60)
