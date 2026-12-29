"""Makes one list out of several searches. Plain functions, no AI."""

from collections.abc import Sequence
from itertools import chain, zip_longest

# Usual for this formula. Higher: being in all lists counts more. Lower: being first does.
SOFTENER = 60


def combine_by_place(
    rankings: Sequence[Sequence[int]], counts: Sequence[float] | None = None
) -> list[int]:
    """
    Reciprocal rank fusion: in each list, a note gets 1 / (60 + its place), and the points are
    added. The scores of the searches are not used, because they can measure different things.
    `counts` says how much each list is worth: 0.5 is half the points.
    """
    points: dict[int, float] = {}
    for ranking, count in zip(rankings, counts or [1.0] * len(rankings), strict=True):
        for place, id in enumerate(ranking, start=1):
            points[id] = points.get(id, 0) + count / (SOFTENER + place)
    return sorted(points, key=lambda id: -points[id])  # equal points: the first list wins


def take_turns(rankings: Sequence[Sequence[int]]) -> list[int]:
    """
    The first of each list, then the second of each. For searches that can be wrong as a whole:
    one good list is enough here, and with points a note has to be high in all of them.
    """
    rows = chain.from_iterable(zip_longest(*rankings))
    return list(dict.fromkeys(id for id in rows if id is not None))
