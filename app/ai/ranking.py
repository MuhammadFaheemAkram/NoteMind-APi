"""Makes one list out of several searches. Plain functions, no AI."""

import re

# Usual for this formula. Higher: being in both lists counts more. Lower: being first does.
SOFTENER = 60


def combine_by_place(*rankings: list[int]) -> list[int]:
    """
    Reciprocal rank fusion: in each list, a note gets 1 / (60 + its place), and the points are
    added. The scores of the searches are not used, because they measure different things.
    """
    points: dict[int, float] = {}
    for ranking in rankings:
        for place, id in enumerate(ranking, start=1):
            points[id] = points.get(id, 0) + 1 / (SOFTENER + place)
    return sorted(points, key=lambda id: -points[id])  # equal points: the first list wins


def any_word(question: str) -> str:
    """
    "When is BRIN better?" -> "When or is or BRIN or better", for websearch_to_tsquery. A note
    rarely has every word of a question. PostgreSQL drops the stop words itself.
    """
    words = re.findall(r"[^\W_]+", question)
    return " or ".join(word for word in words if word.lower() != "or")
