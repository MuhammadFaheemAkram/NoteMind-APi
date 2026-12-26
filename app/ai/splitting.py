"""
Cuts a long note into pieces, because one embedding for five topics is close to none of them.
Plain functions, no AI.
"""

import re

MOST_CHARS = 1500  # about 400 tokens. Most notes are shorter and stay whole


def split_note(content: str, *, most_chars: int = MOST_CHARS) -> list[str]:
    """
    Whole paragraphs, as many as fit in one piece. Only a paragraph that is too long by itself
    is cut inside: after a line or a sentence, or else after a word.
    """
    pieces: list[str] = []
    for paragraph in re.split(r"\n\s*\n", content.strip()):
        for part in _cut(paragraph.strip(), most_chars):
            if pieces and len(pieces[-1]) + 2 + len(part) <= most_chars:
                pieces[-1] += "\n\n" + part
            else:
                pieces.append(part)
    return [piece for piece in pieces if piece]


def _cut(paragraph: str, most_chars: int) -> list[str]:
    parts: list[str] = []
    while len(paragraph) > most_chars:
        end = _best_end(paragraph[: most_chars + 1], most_chars)
        parts.append(paragraph[:end].rstrip())
        paragraph = paragraph[end:].lstrip()
    return [*parts, paragraph]


def _best_end(start: str, most_chars: int) -> int:
    # Not in the first half, or one early line break would leave a tiny piece.
    for pattern in (r"\n", r"[.!?۔؟]\s", r"\s"):
        ends = [match.end() for match in re.finditer(pattern, start)]
        good = [end for end in ends if most_chars // 2 <= end <= most_chars + 1]
        if good:
            return good[-1]
    return most_chars
