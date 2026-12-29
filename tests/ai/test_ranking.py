from app.ai.ranking import combine_by_place, take_turns


def test_a_note_in_both_lists_beats_the_first_of_one_list() -> None:
    a, b, c = 1, 2, 3
    meaning = [c, b, *range(10, 37), a]  # a is at place 30
    words = [a, 40, b]

    assert combine_by_place([meaning, words])[:3] == [b, a, c]


def test_with_one_empty_list_the_other_one_decides() -> None:
    assert combine_by_place([[3, 1, 2], []]) == [3, 1, 2]
    assert combine_by_place([[], []]) == []


def test_with_equal_points_meaning_wins() -> None:
    assert combine_by_place([[1, 2], [2, 1]]) == [1, 2]


def test_words_can_count_less() -> None:
    right, wrong = 1, 2
    meaning, words = [right, *range(10, 20), wrong], [wrong]

    assert combine_by_place([meaning, words])[0] == wrong
    assert combine_by_place([meaning, words], [1, 0.1])[0] == right


def test_taking_turns_keeps_the_first_of_a_good_list_high() -> None:
    right = 1
    bad, good = [*range(10, 40), right], [right, 50, 51]

    assert take_turns([bad, good])[:4] == [10, right, 11, 50]


def test_taking_turns_has_each_note_once_and_forgets_none() -> None:
    assert take_turns([[1, 2, 3], [2, 1], []]) == [1, 2, 3]
