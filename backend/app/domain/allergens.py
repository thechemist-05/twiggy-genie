"""Allergen vocabulary and normalisation.

The dataset labels exactly seven allergens. A user can declare any other allergen, for example
sesame, but the menu data cannot prove a dish free of it. `is_verifiable` tells them apart: an
unverifiable allergen must never be read as "safe".
"""

import re
from collections.abc import Iterable

DATASET_ALLERGENS: dict[str, str] = {
    "dairy": "Dairy",
    "egg": "Egg",
    "gluten": "Gluten",
    "peanut": "Peanut",
    "shellfish": "Shellfish",
    "soy": "Soy",
    "tree_nut": "Tree nuts",
}

_SYNONYMS: dict[str, str] = {
    "dairy": "milk lactose butter ghee cheese paneer curd cream",
    "egg": "eggs",
    "gluten": "wheat",
    "peanut": "peanuts groundnut groundnuts",
    "shellfish": "prawn prawns shrimp shrimps crab crabs lobster",
    "soy": "soya soybean soybeans",
    "tree_nut": "tree_nuts treenut treenuts almond almonds cashew cashews walnut walnuts "
    "pistachio pistachios hazelnut hazelnuts",
}
_ALIASES = {alias: code for code, words in _SYNONYMS.items() for alias in words.split()}

# Broad words cover more than one allergen. Each is expanded to everything it could mean.
_GROUPS: dict[str, tuple[str, ...]] = {
    "nut": ("peanut", "tree_nut"),
    "nuts": ("peanut", "tree_nut"),
    "seafood": ("fish", "shellfish"),
}
_NO_ALLERGY = {"none", "nil", "no", "n/a", "na"}


def normalise_allergen(value: str) -> str:
    """Return the canonical code: 'Peanuts' -> 'peanut', 'Tree nuts' -> 'tree_nut'."""
    key = re.sub(r"[\s\-]+", "_", value.strip().lower())
    if not key:
        raise ValueError("allergen must not be blank")
    return _ALIASES.get(key, key)


def normalise_declared(values: Iterable[str]) -> list[str]:
    """Normalise what a user declares: 'nuts' becomes both nut allergens, 'none' disappears."""
    codes: set[str] = set()
    for value in values:
        code = normalise_allergen(value)
        if code not in _NO_ALLERGY:
            codes.update(_GROUPS.get(code, (code,)))
    return sorted(codes)


def is_verifiable(code: str) -> bool:
    return code in DATASET_ALLERGENS
