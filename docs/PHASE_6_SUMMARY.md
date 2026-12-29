# Phase 6 summary: ask my notes

**Finished:** 27 December 2026

## Goal

Answer a question from all notes, with sources, and say so when the notes don't have the answer. The bar: 26 of 30 right, 7 of the 8 questions without an answer refused, and a grader that agrees with me on 13 of 15.

## Result

| Version | Right | Refused | Harder follow-ups | Search failed | Writing failed |
|---|---|---|---|---|---|
| First version | 22 of 30 | 8 of 8 | - | 6, 14, 17 | 4, 7, 9, 13, 18 |
| Searches in both languages | 27 of 30 | 8 of 8 | 1 of 4 | 6 | 13, 18 |
| Follow-ups become full questions | 24 of 30 | 8 of 8 | 4 of 4 | 6 | 4, 9, 13, 18, 22 |
| **Names the condition, the cause and what is open** | **27 of 30** | **8 of 8** | **4 of 4** | **6** | **8, 18** |

**One run is only sure to about 3 answers.** Questions 4, 9 and 22 were asked three more times with the same code, and were right 1, 2 and 2 times.

**The grader** agrees with me on 12 of 13. I skipped two of the 15, because I don't know the topic (4 and 22). So 13 of 15 was not measured exactly, but 12 of 13 is the slightly better rate.

## How a question is answered

1. A small AI call makes the question complete ("Aur online?" becomes "Online naya laptop battery kitne ka hai?") and writes it in the other language too. About one second.
2. Search by meaning with both, and combine the two lists by place (`app/ai/ranking.py`).
3. The five best notes go to the AI, numbered. It answers from them only, with `[1]` after each fact.
4. The answer is saved, and can be rated.

When step 1 fails or needs more than 5 seconds, the search uses the plain question. Since 30 December a second call starts after 2 seconds, and a follow-up goes to the AI next to the conversation, not in one text with it (`evals/ASK_SLOW_SCORES.md`).

## What was built

- **`POST /api/v1/ask`:** the sources first, then the answer, then `done` with an `id`. The app sends the last three questions and answers as `history`. The server keeps no conversation.
- **`POST /api/v1/ask/{id}/rating`:** `up`, `down` or `null`, and the table `questions`.
- **34 questions** (`evals/ask_questions.md`): 30 for the score, and four harder follow-ups that were added later and are counted apart.
- **A grader** (`evals/grader.md`): a second AI call splits the right answer into parts and says which ones are there. Code adds them up.

| Command | What it does |
|---|---|
| `python -m scripts.ask --talk "..." "..."` | A real conversation, without a server |
| `python -m evals.run_ask --note "..."` | Asks all 34, about five minutes |
| `python -m evals.grade_ask` | Marks them, about two minutes. `--check` compares with my marks |

## What we learned

- **Search in both languages** fixed the most. The first misses were questions in one language about a note in the other.
- **A wrong answer has two possible causes.** Was the right note among the five? If not, it is the search, and no prompt can help.
- **A grader needs marks from a person first.** The first version was too kind: it gave 28 of 30, when the real score was 22.
- **A new rule can say too much.** "Say what is still open" also added "buy a travel adapter" to a question about the airline. Now it only counts when the question asks if something is done, decided or confirmed.

## Decisions

- **Saved answers have the text of notes in them.** So deleting a note also deletes the answers that got it, and `DELETE /notes` deletes all questions of that phone.
- **The ids of notes are saved, not of pieces** as first planned, because the pieces change with every edit.
- **The grader uses the same model as the app.** `gemini-3.8-flash` is stronger and free, but only 20 calls a day.

## Checked

- 398 tests, with a pretend Gemini. Linting is clean, and the tables match the migrations.
- Saving, rating and deleting were tried on a real server and database, but with a pretend AI answer, because the daily money limit was reached.
- The question is never in our log.

## Known limits

- Question 6 is still missed: the note talks about "cancellation", and the question doesn't.
- 18 is a good answer that the grader marks wrong every time.
- The two new rules were written after seeing questions 4, 9 and 13. Four questions outside the list were tried too, but only by eye.
- The eval runs count for `DAILY_LIMIT_USD`. A day with many runs uses it up, and then the server refuses questions until 05:00 in Pakistan.

## Still to learn

Explaining RAG in my own words was skipped for now. It is on the "Come back to this" list in `LEARNING_NOTES.md`.
