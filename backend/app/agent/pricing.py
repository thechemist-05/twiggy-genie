"""Published Gemini prices, used only to estimate cost. Source: aistudio.google.com/docs/pricing,
paid tier, read on 2026-12-22. US dollars per million tokens: input, cached input, output."""

from datetime import UTC, date, datetime

from app.agent.provider import Usage

_PRICES: dict[str, list[tuple[date, tuple[float, float, float]]]] = {
    "gemini-3.8-flash": [
        (date(2026, 1, 1), (0.75, 0.075, 3.75)),
        (date(2027, 1, 1), (1.50, 0.15, 7.50)),
    ],
    "gemini-3.6-flash": [
        (date(2026, 1, 1), (0.75, 0.075, 3.75)),
        (date(2027, 1, 1), (1.50, 0.15, 7.50)),
    ],
    "gemini-3.5-flash-lite": [(date(2026, 1, 1), (0.30, 0.03, 2.50))],
}


def estimate_usd(model: str, usage: Usage, at: datetime) -> float | None:
    """None when the price is unknown, so a missing price is never reported as free."""
    day = at.astimezone(UTC).date()
    rates = [rate for start, rate in _PRICES.get(model, []) if start <= day]
    if not rates:
        return None
    fresh, cached, output = rates[-1]
    return (
        (usage.input_tokens - usage.cached_tokens) * fresh
        + usage.cached_tokens * cached
        + usage.output_tokens * output
    ) / 1_000_000
