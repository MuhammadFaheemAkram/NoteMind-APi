# Phase 7 summary: ready for the apps

**Finished:** 27 December 2026

## Goal

Three apps will use this API, and an app on a phone can't be changed as quickly as a server. So the API gets a written promise, a guide, and tests that keep both true.

## What was built

- **`contract/`:** 13 streams, 8 answers, 11 errors and the requests that belong to them, recorded from the real app with a pretend Gemini. An error half-way, a broken connection and "not in your notes" are in there too.
- **`tests/test_contract.py`:** the API has to give exactly these bytes. `RECORD=1 pytest tests/test_contract.py` writes them again after a change that was meant.
- **`docs/API_GUIDE.md`:** one example for every endpoint, how to read a stream, the errors and the limits. A test checks that its examples are the recorded ones, and that no endpoint, error or limit is missing or wrong.
- **A limit of 15 AI requests a minute** for all phones together (`TOO_MANY_REQUESTS`), so that a loop by mistake can't use up the free calls.

| Limit | Value |
|---|---|
| A note for an AI tool | 20,000 characters |
| A note in an upload | 100,000 characters |
| A question | 500 characters |
| AI requests | 15 a minute |
| AI cost | $0.25 a day, and 10 in my `.env` while the key is free |

## Changed before the promise

- **Search is `POST` now.** With `GET`, the question was in the address, and a proxy would log it.
- **Answers sent back in `history`** may have 10,000 characters. With 4,000, a long answer of our own could have been refused.
- **Notes that fit equally well** always come in the same order. The search scores are the same as before: 28 of 30.

## Checked

- 452 tests. Linting is clean, and the tables match the migrations.
- The contract test was tested too: four breaking changes, such as a renamed field, were made in a copy, and it noticed all four.
- **A fresh reader** (an AI that only got the guide and the contract) found no contradiction. Its seven open questions are answered in the guide now.
- **My phone** opened the server over Wi-Fi.
- **The whole path with the real AI:** sync, upload, ask, a follow-up, "not in your notes", rating and deleting. Answers took about 2.5 seconds, and nothing of the notes was in the log.

## The rule from now on

Something new is fine: a field, an event, an error code. Removing, renaming or needing more is not, without asking me first.

## Known limits

- Only the search was scored again. No prompt changed in this phase, so the other scores of today should still be right, but they were not measured again.
- Over Wi-Fi there is no https, so only use a network that can be trusted. On the internet it needs nginx in front, see section 12 of the plan.
- `AI_BUSY` means two things: Google's limit per minute, and the free calls of the day being used up. Trying again only helps for the first one.
- The limits count in memory, so only one server process may run.
