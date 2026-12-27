from app.ai.ranking import any_word, combine_by_place


def test_a_note_in_both_lists_beats_the_first_of_one_list() -> None:
    a, b, c = 1, 2, 3
    meaning = [c, b, *range(10, 37), a]  # a is at place 30
    words = [a, 40, b]

    assert combine_by_place(meaning, words, words_count=1)[:3] == [b, a, c]


def test_with_one_empty_list_the_other_one_decides() -> None:
    assert combine_by_place([3, 1, 2], [], words_count=1) == [3, 1, 2]
    assert combine_by_place([], [], words_count=1) == []


def test_with_equal_points_meaning_wins() -> None:
    assert combine_by_place([1, 2], [2, 1], words_count=1) == [1, 2]


def test_words_can_count_less() -> None:
    right, wrong = 1, 2
    meaning, words = [right, *range(10, 20), wrong], [wrong]

    assert combine_by_place(meaning, words, words_count=1)[0] == wrong
    assert combine_by_place(meaning, words, words_count=0.1)[0] == right


def test_a_question_becomes_any_of_its_words() -> None:
    assert any_word('Is "If-Match" OR -async/await better?') == (
        "Is or If or Match or async or await or better"
    )
    assert any_word("?!") == ""
