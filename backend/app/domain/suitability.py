"""Whether a dish suits a person. The single definition used by search, cart and orders."""

from collections.abc import Collection
from dataclasses import dataclass

from app.domain.allergens import is_verifiable
from app.domain.enums import Diet, VegType
from app.errors import ErrorCode

DIET_ALLOWS: dict[Diet, frozenset[VegType]] = {
    Diet.VEG: frozenset({VegType.VEG}),
    Diet.JAIN: frozenset({VegType.VEG}),  # and the dish must be marked jain_friendly
    Diet.EGGETARIAN: frozenset({VegType.VEG, VegType.EGG}),
    Diet.NONVEG: frozenset(VegType),
}


@dataclass(frozen=True)
class Conflict:
    code: ErrorCode
    message: str
    allergens: tuple[str, ...] = ()


def diet_allows(diet: Diet, veg_type: VegType, jain_friendly: bool) -> bool:
    return veg_type in DIET_ALLOWS[diet] and (diet is not Diet.JAIN or jain_friendly)


def find_conflicts(
    *,
    name: str,
    veg_type: VegType,
    jain_friendly: bool,
    dish_allergens: Collection[str],
    allergens_known: bool,
    diet: Diet,
    avoid: Collection[str],
) -> list[Conflict]:
    conflicts: list[Conflict] = []
    present = tuple(sorted(set(avoid) & set(dish_allergens)))
    if present:
        conflicts.append(
            Conflict(ErrorCode.ALLERGEN_CONFLICT, f"{name} contains {', '.join(present)}.", present)
        )
    unproven = tuple(
        code
        for code in sorted(avoid)
        if code not in present
        and not (is_verifiable(code) and allergens_known)
        # Fish has no label in the menu data, but a dish classed veg or egg contains none.
        and not (code == "fish" and veg_type is not VegType.NONVEG)
    )
    if unproven:
        message = f"The menu data cannot confirm that {name} is free of {', '.join(unproven)}."
        conflicts.append(Conflict(ErrorCode.ALLERGEN_UNVERIFIABLE, message, unproven))
    if not diet_allows(diet, veg_type, jain_friendly):
        conflicts.append(
            Conflict(ErrorCode.DIET_CONFLICT, f"{name} does not fit a {diet.value} diet.")
        )
    return conflicts
