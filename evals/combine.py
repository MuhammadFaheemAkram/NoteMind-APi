"""
Search by words and by meaning together. Scored in phase 5: it was not better than meaning alone,
so the app doesn't use it. Kept here, so it can be scored again with other notes or questions.
"""

# Usual for this formula. Higher: being in both lists counts more. Lower: being first does.
SOFTENER = 60
WORDS_COUNT = 0.5  # next to meaning. Common words such as "tha" find many wrong notes


def combine_by_place(
    meaning: list[int], words: list[int], *, words_count: float = WORDS_COUNT
) -> list[int]:
    """
    Reciprocal rank fusion: in each list, a note gets 1 / (60 + its place), and the points are
    added. The scores of the searches are not used, because they measure different things.
    `words_count` is how much a place in the word list is worth: 0.5 is half the points.
    """
    points: dict[int, float] = {}
    for ranking, count in ((meaning, 1.0), (words, words_count)):
        for place, id in enumerate(ranking, start=1):
            points[id] = points.get(id, 0) + count / (SOFTENER + place)
    return sorted(points, key=lambda id: -points[id])  # equal points: meaning wins
