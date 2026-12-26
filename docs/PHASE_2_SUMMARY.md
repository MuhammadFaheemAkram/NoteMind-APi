# Phase 2 summary: all five tools, with a score

**Finished:** 26 December 2026

## Goal

All five AI tools work, and each has a score. The bar: at least 80% of the points on every tool, and no invented fact in the 15 summaries.

## Scores

Marked by me, from 0 to 2 for each answer. The model is `gemini-3.5-flash-lite`.

| Tool | Answers marked | Score | Invented |
|---|---|---|---|
| Summary | 15 | 29 of 30 | 0 |
| Action items | 5 | 9 of 10 | 0 |
| Ask | 5 | 10 of 10 | 0 |
| Improve writing | 5 | 10 of 10 | 0 |
| Key points | 5 | 10 of 10 | 0 |

The trick note passed on all five tools. One run of a tool costs less than half a cent. Every run is in `evals/SCORES.md`.

## What was built

- **Five tools** in `POST /api/v1/ai/stream`: `summary`, `action_items`, `ask`, `improve_writing` and `key_points`. Each has its own file, and its prompt is in `app/ai/prompts/`.
- **The language is found by code** (`app/ai/language.py`), and the prompt is told which one to write.
- **Made-up test notes:** 15 normal ones and a trick note (`evals/notes.md`), and 6 with typos for improve writing (`evals/messy.md`).
- **Checks by code** (`evals/checks.py`): format, language, numbers, names, lost numbers, and whether the trick worked.
- **Two commands:** `python -m evals.run <tool>` gets real answers, `python -m evals.mark <tool>` asks for my marks one by one.

## What the API promises

- `ask` needs a `question`. The other tools ignore it.
- `max_points` is for `summary` (3 if not given) and `key_points` (5).
- `action_items` gives only my own tasks. A stream with only `done` means that there are none.
- `ask` answers in the language of the question. The other tools use the language of the note.
- A mixed note gets Roman Urdu with its English words.

## What we learned

| Problem | What helped |
|---|---|
| Summaries lost a "no", so they said the opposite | A rule to keep every "no" |
| Roman Urdu notes were answered in English | Code finds the language. After that, 0 of 30 were wrong |
| Improve writing left mistakes in, and no check saw it | Reading the answers, then a clearer rule with one small example |
| The summary made up a reason: "Abbu likes it because..." | A rule that names the words "because", "so", "kyunke" and "is liye". From 6 of 10 runs to 2 of 7 |

- **One good answer can be luck.** Repeat a note before trusting a fix.
- **Fixing one thing can break another.** The first rule against "because" made the AI invent a "so" instead.
- **What code can decide shouldn't be left to the prompt.**
- **A flag means "look at this", not "wrong".** "Wednesday" for "wed" gets a flag too.
- **My own marks change a little.** One or two points are not a real difference.

## Decisions

- **The old on-device engine is no longer compared.** It lost clearly (17 of 30 on summaries, 1 of 10 on action items), and it was only a placeholder.
- **The eval stops at once when the free calls of the day are used up,** and tries again after a short lost connection.
- **The answer limit grows with the note** for improve writing, so a long note is not cut off.

## Checked

- 210 tests, with a pretend Gemini. Linting is clean.
- `ask` was tried on seven questions that the note can't answer. It never guessed.

## Known limits

- The summary can still make up a reason sometimes, and it can leave out a small task (`en-3`).
- Summaries and key points sometimes have one line too many. The apps should not count on the exact number.
- Action items turned "only two nights are paid" into a task (`en-3`). Look at this in phase 3.
- Four tools were marked on only 5 answers each, and all notes are made up. Real notes may score lower.
- The free tier allows 500 calls a day.

## Still to learn

Streaming, and baselines with blind marking, are on the "Come back to this" list in `LEARNING_NOTES.md`.
