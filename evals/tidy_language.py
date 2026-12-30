"""
Did the note stay in the languages that were spoken? Code counts small words of both languages.

Only for words that were heard in Latin letters: in "ارڈر" code can't see that it is English.
"""

import re

from app.ai.language import ENGLISH_WORDS, URDU_WORDS

# More words than the app uses. "is", "to", "in", "me" and "so" can be in both languages.
ENGLISH = ENGLISH_WORDS | set(
    "a an of for it its was were be been will would has have had can could should need needs "
    "we i you he she his her our their them if because at on by or not no".split()
)
URDU = URDU_WORDS | set(
    "ye yeh wo woh jo mein ne se pe par phir fir usi uski uska uske usko usne unki unka unke "
    "unko iska iske iski sab bohot bahut kuch hi hum mujhe apna apni wajah tak jab".split()
)
# Made-up words that switch between English and Urdu. "mixed-3" does it in the middle of a sentence,
# which is where notes went wrong. Not recordings, so no facts are counted.
MIXED_TEXTS = {
    "mixed-1": (
        "Okay so I talked to the landlord today and he said the rent will be 52,000 from "
        "March and he wants a deposit of two months. The kitchen needs some repair and he "
        "will send a plumber on Monday at 11. I also asked him about the parking and he has "
        "only one spot for us. Lekin yaar Sana keh rahi thi ke wo area raat ko safe nahi hai "
        "aur school bhi door hai. So we need to decide before 15 January because another "
        "family is also looking at it."
    ),
    "mixed-2": (
        "I watched the talk about databases and the main point was that you should never add "
        "an index if you have not measured the query. The speaker had a table with 3 million "
        "rows and the query was 40 times faster after the change. Mujhe ye wala hissa samajh "
        "nahi aaya ke wo cache kab saaf karta hai, Hamza se poochna hai. And there was a book "
        "that they recommended but I did not write down the name. I will watch it again on "
        "Saturday and make my own notes."
    ),
    "mixed-3": (
        "Hello Danish, so I had a meeting with the school and they said that the new term is "
        "they will start the new term on 12 January and the fee will be 18,000 and they were "
        "very happy with her work but you know teacher jo hai wo chah rahi hai ke Hania math "
        "mein thori aur practice kare and I have to find a tutor for that also. Yes and they "
        "said that the bus will not come to our street because unka purana driver chala gaya "
        "hai aur naya abhi mila nahi so we need to drop her for two weeks and okay also the "
        "uniform has changed but purana bhi chalega is saal tak. So due to that we should not "
        "buy a new one now."
    ),
}
MOST_CHANGE = 0.2  # a note leaves out some words, so a little change is normal
FEWEST_WORDS = 8  # below that, one word changes everything


def urdu_part(text: str) -> float | None:
    """0 is all English, 1 is all Urdu. None when there are other letters or few small words."""
    words = re.findall(r"[^\W\d_]+", text.casefold())
    if any(not word.isascii() for word in words):
        return None
    urdu = sum(word in URDU for word in words)
    english = sum(word in ENGLISH for word in words)
    return urdu / (urdu + english) if urdu + english >= FEWEST_WORDS else None


def language_kept(spoken: str, note: str) -> bool | None:
    """None when code can't tell."""
    before, after = urdu_part(spoken), urdu_part(note)
    if before is None or after is None:
        return None
    return abs(after - before) <= MOST_CHANGE
