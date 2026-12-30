from pathlib import Path

import pytest

from evals.run_voice import (
    Run,
    Transcript,
    describe,
    load_recordings,
    load_runs,
    save_runs,
    score_line,
)
from evals.voice_facts import Fact, Kind, latin_share, load_facts, split_words

FACTS = load_facts()


def fact(kind: Kind, first: str) -> Fact:
    [found] = {
        f for facts in FACTS.values() for f in facts if (f.kind, f.spellings[0]) == (kind, first)
    }
    return found


def test_ten_situations_with_every_kind_of_fact() -> None:
    assert list(FACTS) == [f"voice-{i}" for i in range(1, 11)]
    assert {f.kind for facts in FACTS.values() for f in facts} == set(Kind)
    assert all(facts for facts in FACTS.values())


def test_every_spelling_finds_itself_and_no_other_fact_of_its_kind() -> None:
    for id, facts in FACTS.items():
        for one in facts:
            for spelling in one.spellings:
                text = f"Haan, {spelling}. Theek hai"
                others = [f for f in facts if f is not one and f.kind == one.kind and f.is_in(text)]
                assert one.is_in(text), (id, spelling)
                assert others == [], (id, spelling)


@pytest.mark.parametrize(
    "text",
    [
        "Bilal ko 45,000 dena hai",
        "Bilal ko 45000 dena hai",
        "بلال کو ۴۵٬۰۰۰ دینا ہے",
        "बिलाल को ४५,००० देना है",
        "Rs.45,000/- advance",
        "45 HAZAAR",
    ],
)
def test_the_same_number_in_other_letters(text: str) -> None:
    assert fact(Kind.NUMBER, "45,000").is_in(text)


@pytest.mark.parametrize("text", ["4,500", "145,000", "45,000,000", "45", "45.000", "450 00", ""])
def test_another_number_is_wrong(text: str) -> None:
    assert not fact(Kind.NUMBER, "45,000").is_in(text)


@pytest.mark.parametrize("text", ["on the 14th of January", "January 14th", "14 جنوری کو"])
def test_the_same_date(text: str) -> None:
    assert fact(Kind.DATE, "14 January").is_in(text)


def test_a_translation_or_a_part_of_a_word_is_wrong() -> None:
    assert not fact(Kind.WORD, "advance").is_in("Bilal ko peshgi deni hai")
    assert not fact(Kind.WORD, "launch").is_in("launched")
    assert not fact(Kind.NAME, "Hina").is_in("China")
    assert fact(Kind.NAME, "Hina").is_in("Hina's phone")


def test_marks_that_people_leave_out_make_no_difference() -> None:
    assert split_words("साढ़े") == split_words("साढे")
    assert split_words("بِلال") == split_words("بلال")
    assert split_words("3:30 ko 15%") == ["3:30", "ko", "15", "%"]


def test_how_much_is_in_latin_letters() -> None:
    assert latin_share("kal 14 بجے") == 0.5
    assert latin_share("123") == 0.0


def test_an_unreadable_line_is_an_error(tmp_path: Path) -> None:
    file = tmp_path / "voice.md"
    for line in ("- nam: Bilal", "- name: Bilal | | Bilaal"):
        file.write_text(f"- not read\n\n## voice-1: Call\n\n{line}\n")
        with pytest.raises(ValueError, match="voice.md"):
            load_facts(file)


def test_finds_the_recordings(tmp_path: Path) -> None:
    (tmp_path / "voice-1.m4a").write_bytes(b"one")
    (tmp_path / "voice-3.wav").write_bytes(b"three")

    found = load_recordings(["voice-1", "voice-2", "voice-3"], tmp_path)
    assert [(id, r.mime_type) for id, r in found.items()] == [
        ("voice-1", "audio/m4a"),
        ("voice-3", "audio/wav"),
    ]

    (tmp_path / "voice-1.mp3").write_bytes(b"two")
    with pytest.raises(ValueError, match="more than one"):
        load_recordings(["voice-1"], tmp_path)


def test_the_score_and_what_was_missed(tmp_path: Path) -> None:
    facts = {"a": [Fact(Kind.NAME, ("Bilal", "بلال")), Fact(Kind.NUMBER, ("45,000",))]}
    transcripts = [Transcript("a", "Bilal 45000"), Transcript("a", "Bilal 4,500")]
    run = Run(times=2, transcripts=transcripts, seconds=1.5, cost_usd=0.01)

    line = score_line("m", "first", facts, run)

    assert "| 2 of 2 (100%) | 1 of 2 (50%) | - | - | 3 of 4 (75%) | 100% | 1.5 | $0.0100 |" in line
    assert "missed in 1 of 2: number 45,000" in describe(facts, {"m": run})


def test_another_way_does_not_replace_the_saved_words(tmp_path: Path) -> None:
    file = tmp_path / "saved.json"
    one, two = (Run(1, [Transcript("a", text)], 1.0, 0.0) for text in ("بلال", "Bilal"))
    assert load_runs(file) == {}

    save_runs({"one": one}, file)
    save_runs({"two": two}, file)
    save_runs({"one": two}, file)

    assert load_runs(file) == {"one": two, "two": two}
