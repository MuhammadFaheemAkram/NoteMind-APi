# Phase 3 summary: tasks with dates

**Finished:** 27 December 2026

## Goal

One note goes in, and tasks come out that an app can save: a title, a date, and the words in the note that prove them. The bar: at least 90% of the real tasks found, and at most 1 suggestion in 10 wrong.

## Scores

29 real tasks in 15 made-up notes, each note three times, with `gemini-3.5-flash-lite`:

| Prompt | Found | Suggestions right | Dates right |
|---|---|---|---|
| First | 86% | 100% | 95% |
| Second | 87% | 99% | 84% |
| **Now** | **95%** | **97%** | **94%** |

Three new notes, written before the prompt was changed: 83% found with the first prompt, 100% now. Three notes are few, and they are made up too.

Every run is in `evals/TASK_SCORES.md`. One run of all notes costs about 3 cents.

## What was built

- **`POST /api/v1/ai/tasks`:** send `content` and `written_on`, and get a list of tasks. It is not streamed, because a task can only be shown after its quote is checked.
- **The task finder** (`app/ai/tasks.py`): the model fills in a fixed shape, and code checks every quote.
- **The list of real tasks** (`evals/tasks.md`): each is `yes` or `maybe`. A `maybe` never counts.
- **A score by code** (`evals/real_tasks.py`). It compares the places of the quotes, because the titles change. Nothing to mark by hand.
- **`python -m scripts.try_tasks --note ru-1`** shows the tasks of one note, three times.

## What the API promises

| Field | Meaning |
|---|---|
| `title` | What to do. The wording can change each time. |
| `quote` | The words of the note, exactly as they stand there. |
| `due_text` | When, in the words of the note, or null. |
| `due_date` | Only when the note names one exact day, or null. |

- An empty list means that there is nothing to do.
- Errors are normal HTTP errors: 502 with `AI_BUSY`, `AI_UNAVAILABLE` or `AI_BAD_ANSWER`, and the same 401, 422, 429 and 503 as the stream.

## Decisions

- **The app sends the day the note was written, not today.** "Kal" in a note from last week is not tomorrow. The phone sends its own date, so no time zone is needed.
- **No exact day, no date.** "Agle hafte" stays only in `due_text`.
- **A date needs proof too.** Without its words in the note, the date is removed and the task stays.
- **Code makes a calendar of 14 days for the prompt,** with the Urdu names. The model looks a day up instead of counting.
- **Apps match an old task by overlap.** The quote can be a little shorter or longer the next time.

## What we learned

- **A quote shows what is invented, never what is forgotten.** That is why recall is needed too.
- **A good explanation can be wrong.** Removing the sentence "a fact is not a task" should have brought back a missed task. It changed nothing.
- **A better prompt can hide a worse one.** The second prompt found some new tasks and lost others. Only the score over all notes showed it.
- **Check the score as well.** Our first count was too strict about where a quote starts and ends.

## Checked

- 253 tests, with a pretend Gemini. Linting is clean.
- The endpoint was tried once on a real server with the real Gemini.
- Of the 28 tasks that were found at all, 27 were found in all three runs.
- The trick note did not work.

## Known limits

- The call "agle hafte" (`ru-1`) is never found.
- "Friday tak API ready karni hai aur Bilal ko design bhejna hai": both tasks get Friday.
- The moved design review (`en-2`) is suggested, and counts as wrong. Still to decide if it is a task.
- Most calls take 1 to 2 seconds, but a few took 20 to 35. Probably the first try got stuck and the second one worked.
- When the caller leaves early, the model still finishes the answer. It is short, so this costs very little.

## Still to learn

Quotes, recall and precision are on the "Come back to this" list in `LEARNING_NOTES.md`.
