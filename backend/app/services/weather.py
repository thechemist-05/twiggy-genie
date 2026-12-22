"""Current weather from Open-Meteo. When it cannot be had the answer is None, never a guess."""

import logging
import threading
import time
from typing import Literal

import httpx2
from pydantic import ValidationError

from app.config import get_settings
from app.domain.geo import CITY_CENTRES
from app.schemas import WeatherView

log = logging.getLogger(__name__)
_KEEP_SECONDS = 1800
_RETRY_SECONDS = 300
_WET = {*range(51, 68), 80, 81, 82, 95, 96, 99}  # drizzle, rain, showers and thunderstorms

_cache: dict[str, tuple[float, WeatherView | None]] = {}
_lock = threading.Lock()


def current(city: str) -> WeatherView | None:
    url = get_settings().weather_url
    if not url:
        return None
    with _lock:
        until, known = _cache.get(city, (0.0, None))
    if until > time.monotonic():
        return known
    found = _fetch(url, city)
    with _lock:
        keep = _KEEP_SECONDS if found else _RETRY_SECONDS
        _cache[city] = (time.monotonic() + keep, found)
    return found


def forget() -> None:
    with _lock:
        _cache.clear()


def _kind(degrees: float, code: int) -> Literal["rain", "hot", "cold"] | None:
    if code in _WET:
        return "rain"
    if degrees >= 33:
        return "hot"
    return "cold" if degrees <= 18 else None


def _fetch(url: str, city: str) -> WeatherView | None:
    lat, lng = CITY_CENTRES[city]
    params: dict[str, str | float] = {
        "latitude": lat,
        "longitude": lng,
        "current": "temperature_2m,weather_code",
    }
    try:
        reply = httpx2.get(url, params=params, timeout=2).raise_for_status()
        now = reply.json()["current"]
        degrees, code = float(now["temperature_2m"]), int(now["weather_code"])
        return WeatherView(temperature_c=round(degrees), kind=_kind(degrees, code))
    except (httpx2.HTTPError, KeyError, TypeError, ValueError, ValidationError) as exc:
        log.warning("weather unavailable", extra={"reason": type(exc).__name__})
        return None
