# Scores for follow-ups when the first call is too slow

The first call makes a follow-up complete. After 5 seconds the server goes on without it, and this
is how good the answers are then. The follow-ups of `ask_questions.md`, three times each. The
number behind a wrong question says how often it was wrong. An answer can be right and still repeat
the old one first: the grader doesn't mind that, so code counts it for the 9 questions with `old`.

| Date | Model | What changed | Right | Repeats the old answer | Search failed | Writing failed | Cost |
|---|---|---|---|---|---|---|---|
| 2026-12-30 | gemini-3.5-flash-lite | the old and the new question in one text | 31 of 33 | 21 | - | 22 (1x), 34 (1x) | $0.0126 |
| 2026-12-30 | gemini-3.5-flash-lite | the conversation apart from the question | 27 of 33 | 0 | 31 (3x), 34 (3x) | - | $0.0125 |
| 2026-12-30 | gemini-3.5-flash-lite | the two searches take turns | 30 of 33 | 0 | - | 22 (2x), 34 (1x) | $0.0128 |
