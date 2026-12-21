"""Allergen vocabulary and normalisation.

The dataset labels exactly seven allergens. A user can declare any other allergen, for example
fish, but the menu data cannot prove a dish free of it. `is_verifiable` tells callers apart:
an unverifiable allergen must never be read as "safe".
"""

import re

DATASET_ALLERGENS: dict[str, str] = {
    "dairy": "Dairy",
    "egg": "Egg",
    "gluten": "Gluten",
    "peanut": "Peanut",
    "shellfish": "Shellfish",
    "soy": "Soy",
    "tree_nut": "Tree nuts",
}

_ALIASES: dict[str, str] = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "milk": "dairy",
    "lactose": "dairy",
    "eggs": "egg",
    "wheat": "gluten",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
}


def normalise_allergen(value: str) -> str:
    """Return the canonical code: 'Peanuts' -> 'peanut', 'Tree nuts' -> 'tree_nut'."""
    key = re.sub(r"[\s\-]+", "_", value.strip().lower())
    if not key:
        raise ValueError("allergen must not be blank")
    return _ALIASES.get(key, key)


def is_verifiable(code: str) -> bool:
    return code in DATASET_ALLERGENS
