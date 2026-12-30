"""
Checks if the names, numbers, dates and English words of voice.md are in a transcript. No AI.

It does not look at the other words: a transcript can have all facts and still read badly.
"""

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

FILE = Path(__file__).parent / "voice.md"
LINE = re.compile(r"- (?P<kind>[a-z]+): (?P<spellings>.+)")
# Marks that people write or leave out: Urdu vowel signs, and the dot under a Hindi letter.
OPTIONAL_MARKS = re.compile("[\u064b-\u0652\u0670\u093c\u200b-\u200f]")
SAME_LETTERS = str.maketrans({"ي": "ی", "ك": "ک", "ى": "ی", "ہ": "ه", "ۃ": "ه", "أ": "ا"})
# "3.2" and "3:30" stay one word, and so does everything else between spaces or signs.
WORD = re.compile(r"\d+(?:[.:]\d+)*|[^\W\d]+(?:[\u0900-\u097f]+[^\W\d]*)*|%")


class Kind(StrEnum):
    NAME = "name"
    NUMBER = "number"
    DATE = "date"
    WORD = "word"


@dataclass(frozen=True)
class Fact:
    kind: Kind
    spellings: tuple[str, ...]  # the first one is shown

    def is_in(self, transcript: str) -> bool:
        words = split_words(transcript)
        return any(_contains(words, split_words(spelling)) for spelling in self.spellings)


def load_facts(file: Path = FILE) -> dict[str, list[Fact]]:
    """The id of a recording with its facts. Every line that starts like a fact has to be one."""
    facts: dict[str, list[Fact]] = {}
    current: list[Fact] | None = None
    for line in file.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            current = facts.setdefault(line.removeprefix("## ").split(":")[0].strip(), [])
        elif current is not None and line.startswith("- "):
            match = LINE.fullmatch(line.strip())
            if match is None or match["kind"] not in list(Kind):
                raise ValueError(f"Can't read this line in {file.name}: {line}")
            spellings = tuple(part.strip() for part in match["spellings"].split("|"))
            if not all(split_words(spelling) for spelling in spellings):
                raise ValueError(f"An empty spelling in {file.name}: {line}")
            current.append(Fact(Kind(match["kind"]), spellings))
    return facts


def split_words(text: str) -> list[str]:
    """Without what is only a different way to write the same: 45,000 and ۴۵۰۰۰, 14th and 14."""
    text = OPTIONAL_MARKS.sub("", unicodedata.normalize("NFKD", text)).casefold()
    text = unicodedata.normalize("NFC", text).translate(SAME_LETTERS)
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text)
    text = re.sub(r"(?<=\d)[,٬](?=\d)", "", text)
    text = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b(?: of\b)?", "", text)
    return WORD.findall(text)


def latin_share(text: str) -> float:
    """How much is in the letters in which my notes are written, from 0 to 1."""
    letters = [c for c in text if c.isalpha()]
    latin = sum(unicodedata.name(c, "").startswith("LATIN") for c in letters)
    return latin / len(letters) if letters else 0.0


def _contains(words: list[str], part: list[str]) -> bool:
    return any(words[i : i + len(part)] == part for i in range(len(words) - len(part) + 1))
