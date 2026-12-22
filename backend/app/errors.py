"""Rule failures. REST and MCP both render these, so a rule has one code everywhere."""

from enum import StrEnum
from typing import Any


class ErrorCode(StrEnum):
    UNAUTHENTICATED = "UNAUTHENTICATED"
    RATE_LIMITED = "RATE_LIMITED"
    NOT_FOUND = "NOT_FOUND"
    VALIDATION = "VALIDATION"
    TOO_LARGE = "TOO_LARGE"
    EMAIL_TAKEN = "EMAIL_TAKEN"
    DIET_CONFLICT = "DIET_CONFLICT"
    ALLERGEN_CONFLICT = "ALLERGEN_CONFLICT"
    ALLERGEN_UNVERIFIABLE = "ALLERGEN_UNVERIFIABLE"
    RESTAURANT_CLOSED = "RESTAURANT_CLOSED"
    DISH_UNAVAILABLE = "DISH_UNAVAILABLE"
    DIFFERENT_RESTAURANT = "DIFFERENT_RESTAURANT"
    OUT_OF_DELIVERY_AREA = "OUT_OF_DELIVERY_AREA"
    ADDRESS_REQUIRED = "ADDRESS_REQUIRED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    CART_EMPTY = "CART_EMPTY"
    CART_CHANGED = "CART_CHANGED"
    SLOT_UNAVAILABLE = "SLOT_UNAVAILABLE"
    ORDER_LOCKED = "ORDER_LOCKED"
    CART_NOT_EMPTY = "CART_NOT_EMPTY"
    CONFIRMATION_INVALID = "CONFIRMATION_INVALID"
    CONFIRMATION_EXPIRED = "CONFIRMATION_EXPIRED"
    CONFIRMATION_USED = "CONFIRMATION_USED"
    HIGH_VALUE_CONFIRMATION_REQUIRED = "HIGH_VALUE_CONFIRMATION_REQUIRED"
    INVALID_TRANSITION = "INVALID_TRANSITION"
    CONVERSATION_BUSY = "CONVERSATION_BUSY"
    AGENT_UNAVAILABLE = "AGENT_UNAVAILABLE"


_STATUS = {
    ErrorCode.UNAUTHENTICATED: 401,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.VALIDATION: 422,
    ErrorCode.TOO_LARGE: 413,
    ErrorCode.DIET_CONFLICT: 422,
    ErrorCode.ALLERGEN_CONFLICT: 422,
    ErrorCode.ALLERGEN_UNVERIFIABLE: 422,
    ErrorCode.OUT_OF_DELIVERY_AREA: 422,
    ErrorCode.ADDRESS_REQUIRED: 422,
    ErrorCode.BUDGET_EXCEEDED: 422,
    ErrorCode.CART_EMPTY: 422,
    ErrorCode.CONFIRMATION_INVALID: 422,
    ErrorCode.AGENT_UNAVAILABLE: 503,
}


class DomainError(Exception):
    def __init__(self, code: ErrorCode, message: str, **details: Any) -> None:
        super().__init__(message)
        self.code, self.message, self.details = code, message, details

    @property
    def http_status(self) -> int:
        return _STATUS.get(self.code, 409)

    def body(self) -> dict[str, Any]:
        return {
            "error": {"code": self.code.value, "message": self.message, "details": self.details}
        }
