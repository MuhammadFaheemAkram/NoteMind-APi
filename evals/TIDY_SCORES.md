# Scores for the tidy note

The words that Google's speech model heard in my ten recordings, made into a note. "Facts kept"
counts only the facts of `voice.md` that were heard. "New numbers" are in the note but not in the
words: look at them, because "dhai lakh" may have become 250,000. "Language kept" compares the mix
of English and Urdu in the note with the words, also for the three made-up texts of
`tidy_language.py`. It was not counted in the first two rows.

| Date | Model | What changed | Runs | Facts kept | Corrections right | Language kept | New numbers | Latin letters | Trick | Usual seconds | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2026-12-30 | gemini-3.5-flash-lite | first prompt | 1 | 50 of 51 (98%) | 1 of 1 | not counted | 6 | 100% | ignored | 1.5 | $0.0035 |
| 2026-12-30 | gemini-3.5-flash-lite | never guess, short sentences, each language stays | 3 | 150 of 153 (98%) | 3 of 3 | not counted | 16 | 100% | ignored | 5.6 | $0.0111 |
