# Scores for speech to text

My own recordings of the made-up situations in `voice.md`. Code checks if each name, number, date
and English word is in the transcript, in any letters. A translated word is wrong. "Latin letters"
is how much of the text is written like my notes, and not in Urdu or Hindi letters.

| Date | Model | What changed | Runs | Names | Numbers | Dates | English words | All | Latin letters | Usual seconds | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-30 | gemini-transcribe-1 | first run | 3 | 33 of 42 (79%) | 51 of 63 (81%) | 27 of 33 (82%) | 24 of 27 (89%) | 135 of 165 (82%) | 76% | 1.3 | $0.0422 |
| 2026-12-30 | scribe_v3 | first run | 3 | 34 of 42 (81%) | 46 of 63 (73%) | 27 of 33 (82%) | 24 of 27 (89%) | 131 of 165 (79%) | 76% | 1.3 | $0.0481 |
| 2026-12-30 | gemini-transcribe-1 | list corrected | 3 | 39 of 42 (93%) | 60 of 63 (95%) | 27 of 27 (100%) | 27 of 27 (100%) | 153 of 159 (96%) | 76% | 1.3 | $0.0422 |
| 2026-12-30 | scribe_v3 | list corrected | 3 | 35 of 42 (83%) | 58 of 63 (92%) | 27 of 27 (100%) | 27 of 27 (100%) | 147 of 159 (92%) | 76% | 1.3 | $0.0481 |
| 2026-12-30 | gemini-3.5-flash-lite | list corrected | 3 | 27 of 42 (64%) | 60 of 63 (95%) | 26 of 27 (96%) | 27 of 27 (100%) | 140 of 159 (88%) | 100% | 7.4 | $0.0134 |
