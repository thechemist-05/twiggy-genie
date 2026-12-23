"""Decides whether a message approves an order. Plain code, so no model can be talked into it.

A message approves only if every word in it belongs to a small vocabulary and it says yes. Anything
else ("ok", "yes but add a coke", "is it good?") is not approval, and Genie simply replies.
"""

import re
import unicodedata

_YES_WORDS = """
yes yeah yep yup confirm confirmed approve approved haan han haanji haa हाँ हां कन्फर्म
"""
_FILLER_WORDS = """
please pls the my this it order now ok okay sure ji do go ahead and place book thanks thank you
kar kr kardo krdo karo dijiye de dena bhai abhi theek thik hai जी ऑर्डर कर दो करो दीजिए ठीक है
"""
_YES = frozenset(_YES_WORDS.split())
_VOCABULARY = _YES | frozenset(_FILLER_WORDS.split())

# Clear at any time while a preview is waiting.
_PLACE_THE_ORDER = re.compile(
    r"\b(place|confirm|book)\s+((the|my|this)\s+)?order\b"
    r"|\border\s+(place\s+|confirm\s+|book\s+)?((kar|kr)\s*(do|dijiye|de|dena)|karo|kardo|krdo)\b"
    r"|ऑर्डर\s+(कर\s+दो|करो|कर\s+दीजिए)"
)
# Clear only as an answer to the preview itself.
_GO_ON = re.compile(r"\b(place|book|order)\s+(it|now)\b|\bgo\s+ahead\b")

# A message that could be about money: an amount, or a word for the budget.
_ABOUT_MONEY = re.compile(
    r"\d|\b(budget|limit|price|cost|spend|spending|money|rupees?|rs|hundred|thousand|expensive|"
    r"costlier|pricier|paisa|paise|kharcha|mehenga|mehnga|sau|hazaa?r|zyada|jyada)\b"
)


def _clean(message: str) -> str:
    text = unicodedata.normalize("NFC", message).lower()
    return " ".join(re.sub(r"[.,!।\"'“”‘’]+", " ", text).split())


def approves(message: str, *, preview_just_shown: bool) -> bool:
    """Later in the conversation a bare yes could be answering something else, so the words must
    then mention placing the order."""
    text = _clean(message)
    words = text.split()
    if not words or len(words) > 12 or not _VOCABULARY.issuperset(words):
        return False
    if _PLACE_THE_ORDER.search(text):
        return True
    return preview_just_shown and (not _YES.isdisjoint(words) or bool(_GO_ON.search(text)))


def may_raise_limit(message: str) -> bool:
    """Whether the user's own words can be agreement to spend more than they said. "Yes" can answer
    Genie's question about it. "You choose" and "yes, place the order" cannot."""
    text = _clean(message)
    if approves(message, preview_just_shown=False):
        return False
    return bool(_ABOUT_MONEY.search(text)) or not _YES.isdisjoint(text.split())
