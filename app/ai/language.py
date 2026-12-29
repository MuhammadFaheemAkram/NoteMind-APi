"""
Finds the language of a note or a question by counting small, common words. No AI.

The model sometimes answered a Roman Urdu note in English when it had to find out by itself.
"""

import re
from enum import StrEnum

# Only words that other languages don't use: "se", "ne", "mein" and "tak" are missing on purpose.
URDU_WORDS = set(
    "hai hain ka ki ke ko nahi nahin nai aur tha thi thay hua hui huay gaya gayi karna karni "
    "karne kar raha rahi rahe bhi lekin abhi baad liye wala wali hoga hogi "
    "kya kab kaun kyun kyon kahan kitna kitne kitni".split()
)
ENGLISH_WORDS = set(
    "the and with my they this that are from but what when which who where why how did does".split()
)
ENOUGH = 0.05  # of all words


class Language(StrEnum):
    """The value goes into the prompt, after "Write in"."""

    ENGLISH = "English"
    ROMAN_URDU = (
        "Roman Urdu, which is Urdu in Latin letters. Keep the English words that the note uses, "
        "but never translate its Urdu into English"
    )
    UNKNOWN = "the language and script of the note"


def find_language(text: str) -> Language:
    """A note that mixes both counts as Roman Urdu."""
    if share_of(URDU_WORDS, text) >= ENOUGH:
        return Language.ROMAN_URDU
    if share_of(ENGLISH_WORDS, text) >= ENOUGH:
        return Language.ENGLISH
    return Language.UNKNOWN


def find_first_language(*texts: str) -> Language:
    """ "Online?" alone has no language that code can see, but the question before it has one."""
    for text in texts:
        if (language := find_language(text)) is not Language.UNKNOWN:
            return language
    return Language.UNKNOWN


def share_of(common: set[str], text: str) -> float:
    words = re.findall(r"[^\W\d_]+", text.casefold())
    return sum(word in common for word in words) / len(words) if words else 0
