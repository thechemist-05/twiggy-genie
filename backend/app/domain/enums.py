"""Closed vocabularies shared by the database, the importer, the API and the MCP tools."""

from enum import StrEnum


class Diet(StrEnum):
    VEG = "veg"
    JAIN = "jain"
    EGGETARIAN = "eggetarian"
    NONVEG = "nonveg"


class VegType(StrEnum):
    VEG = "veg"
    EGG = "egg"
    NONVEG = "nonveg"


class UserKind(StrEnum):
    REGISTERED = "registered"
    EVALUATION = "evaluation"


class TokenPurpose(StrEnum):
    SESSION = "session"
    EVALUATION = "evaluation"


class CartStatus(StrEnum):
    ACTIVE = "active"
    ORDERED = "ordered"


class ConfirmationStage(StrEnum):
    """An order above the high-value threshold needs a STANDARD and then a HIGH_VALUE stage."""

    STANDARD = "standard"
    HIGH_VALUE = "high_value"


class OrderStatus(StrEnum):
    SCHEDULED = "SCHEDULED"  # a pre-order the restaurant has not been given yet
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class PreferenceSource(StrEnum):
    STATED = "stated"
    ORDER_HISTORY = "order_history"
