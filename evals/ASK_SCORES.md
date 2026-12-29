# Scores for Ask my notes

30 questions from `ask_questions.md`, marked by a second AI call (`grader.md`). The goal: 26 of 30
right, and at least 7 of the 8 that the notes can't answer. A wrong answer is the fault of the
search when the needed notes were not among the five, and otherwise of the writing. The four harder
follow-ups are not in the 30. Since 30 December they are seven, three of them about a new topic.

| Date | Model | What changed | Right | Not in the notes | Search failed | Writing failed | Harder follow-ups | Cost |
|---|---|---|---|---|---|---|---|---|
| 2026-12-27 | gemini-3.5-flash-lite | first version | 22 of 30 | 8 of 8 | 6, 14, 17 | 4, 7, 9, 13, 18 | - | $0.0105 |
| 2026-12-27 | gemini-3.5-flash-lite | searches in both languages | 27 of 30 | 8 of 8 | 6 | 13, 18 | 1 of 4 | $0.0150 |
| 2026-12-27 | gemini-3.5-flash-lite | follow-ups become full questions | 24 of 30 | 8 of 8 | 6 | 4, 9, 13, 18, 22 | 4 of 4 | $0.0182 |
| 2026-12-27 | gemini-3.5-flash-lite | answers name the condition, the cause and what is open | 27 of 30 | 8 of 8 | 6 | 8, 18 | 4 of 4 | $0.0179 |
| 2026-12-30 | gemini-3.5-flash-lite | only slow follow-ups changed, 3 new questions | 25 of 30 | 8 of 8 | 6 | 8, 9, 14, 22, 33, 34 | 5 of 7 | $0.0200 |
