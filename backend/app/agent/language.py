"""Enough language detection to keep the fixed messages in the user's own style."""

import re

_WORDS = """
kuch kya hai hain karo kar dikhao chahiye nahi nahin mera meri mujhe mein andar achha accha aur
ek toh haan bhai kahan tak pahucha khana wala wali batao isme iska thoda zyada kam teekha teekhi
hata dena bhejo mangao lao ho gaya raha abhi sasta
"""
_HINGLISH = frozenset(_WORDS.split())


def is_hinglish(text: str) -> bool:
    if re.search(r"[\u0900-\u097f]", text):
        return True
    words = re.findall(r"[a-z]+", text.lower())
    hits = sum(word in _HINGLISH for word in words)
    return hits >= 2 or (hits == 1 and len(words) <= 4)
