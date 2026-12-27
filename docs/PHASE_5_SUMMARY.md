# Phase 5 summary: find the right note

**Finished:** 27 December 2026

## Goal

Measure the search, and keep the best way. The bar: a right note in the first five for at least 27 of 30 questions.

## Result

| Search | In the first 5 | First | English | Roman Urdu |
|---|---|---|---|---|
| **By meaning, `gemini-embedding-2`** | **28 of 30** | **24** | **17 of 17** | **11 of 13** |
| Both, words count half | 27 of 30 | 20 | 16 of 17 | 11 of 13 |
| Both, words count the same | 26 of 30 | 19 | 16 of 17 | 10 of 13 |
| By meaning, `gemini-embedding-001` (older) | 25 of 30 | 22 | 16 of 17 | 9 of 13 |
| By words | 19 of 30 | 13 | 12 of 17 | 7 of 13 |

We keep the search by meaning, with the model that we already had. Nothing had to be indexed again.

## What was built

- **30 questions** (`evals/search_questions.md`) about 174 notes: the library and the 16 made-up notes. They were written before any search was tried on them, except question 12.
- **A search by words** in PostgreSQL, after the one in DevJourney. It looks for any word of the question, because a note rarely has all of them.
- **Both together** (`evals/combine.py`): a note gets points for its place in each list. Only for scoring, because the app doesn't use it.
- **`GET /api/v1/search`:** this phone's notes and the library, by meaning. When the AI is busy, down, used up for today or needs more than 5 seconds, it searches by words, and `found_by` says so.

| Command | What it does |
|---|---|
| `python -m evals.run_search --note "..."` | Scores words, meaning and both, in some seconds |
| `python -m evals.compare_models` | Scores the older model too. About two minutes on the free tier |

## The misses

| Question | Place | Why, as far as we can see |
|---|---|---|
| 12. User ne naya sawal likh diya, purana jawab kaise rokun? | 13 | The note talks about "cancellation". In English, the same question finds it first |
| 30. Launch late kyun hua? | 6 | Very short, and the five notes above it all contain Roman Urdu. The right one is in English |

Both are Roman Urdu questions about English notes.

## What we learned

- **More is not always better.** "Mera BP kitna tha?" had the right note first by meaning. The word search only knew "mera" and "tha", and pulled it down to 5.
- **Words help when a word is rare.** "Launch" is in one note, so for question 30 the word search was the only one that put it first.
- **The two models differ on short, everyday notes,** and hardly on the learning notes.
- **Don't fit the settings to the questions.** After one change we stopped. With 30 questions, one or two more can be luck.

## Checked

- 344 tests, with a pretend Gemini. Linting is clean, and the tables match the migrations.
- The endpoint was tried on a real server, with the AI and without it. By meaning it answered in about a second, by words in 0.07.
- The question is never in our log.
- All embedding calls of this phase cost less than two cents.

## Known limits

- With `GET`, the question is part of the address. A proxy such as nginx logs it by default, so switch that off there, or change to `POST` before phase 7.
- Search by meaning always returns something, even when no note has the answer. Phase 6 has to notice that.
- The word search knows English word endings and filler words, but no Roman Urdu ones.
- The older model got the title in another form, because it has no place for one title per piece. That may cost it a little.

## Still to learn

Explaining the misses was part of "done", and I skipped it for now. It is on the "Come back to this" list in `LEARNING_NOTES.md`.
