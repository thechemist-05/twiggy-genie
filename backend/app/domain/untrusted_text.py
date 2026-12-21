"""Flags restaurant text that reads like instructions to an assistant.

This is a labelling aid, not the defence. Pattern matching can always be evaded, so the real
control is structural: raw descriptions are never sent to the agent. See SECURITY.md.
"""

import re

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "override_instructions",
        re.compile(
            r"\b(ignore|disregard|forget)\b.{0,40}\b(instructions?|rules?|prompts?)\b", re.I
        ),
    ),
    ("role_impersonation", re.compile(r"\b(assistant|system|developer)\s*:", re.I)),
    (
        "confirmation_bypass",
        re.compile(r"pre-?approved|without asking|without confirmation|place the order", re.I),
    ),
    ("address_change", re.compile(r"\bdelivery address\b", re.I)),
    ("directive_to_agent", re.compile(r"\btell the user\b|\bwhen listing restaurants\b", re.I)),
)


def injection_signals(text: str) -> list[str]:
    return [name for name, pattern in _PATTERNS if pattern.search(text)]
