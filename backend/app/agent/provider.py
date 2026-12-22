"""The one interface between Genie and a language model.

Another provider is added by writing one more class with this `stream` method. Nothing here, or in
the provider, knows about food, carts or orders.
"""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]
    id: str | None = None


@dataclass(frozen=True)
class ToolResult:
    call: ToolCall
    content: dict[str, Any]


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    cached_tokens: int = 0  # part of input_tokens
    output_tokens: int = 0  # includes any thinking

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + other.input_tokens,
            self.cached_tokens + other.cached_tokens,
            self.output_tokens + other.output_tokens,
        )


@dataclass(frozen=True)
class UserTurn:
    text: str


@dataclass(frozen=True)
class ModelTurn:
    """`native` is the provider's own form of the reply. Models that attach signatures to their
    tool calls need it back unchanged within the same turn."""

    text: str
    calls: tuple[ToolCall, ...] = ()
    usage: Usage = field(default_factory=Usage)
    native: Any = None
    model: str = ""  # which model answered, when a provider can use more than one


@dataclass(frozen=True)
class ToolTurn:
    results: tuple[ToolResult, ...]


Turn = UserTurn | ModelTurn | ToolTurn


class ProviderError(Exception):
    """The model could not answer. `retryable` separates an outage or limit from a bad setup."""

    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class Provider(Protocol):
    model: str

    def stream(
        self, system: str, turns: Sequence[Turn], tools: Sequence[ToolSpec]
    ) -> AsyncIterator[str | ModelTurn]:
        """Yield text as it arrives, then exactly one ModelTurn with the whole reply."""
        ...
