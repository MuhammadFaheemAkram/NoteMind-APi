# Phase 4 summary: store and index the notes

**Finished:** 27 December 2026

## Goal

The server keeps a copy of the notes, and can find a note by its meaning. The bar: editing one note indexes only that note again.

## What was built

- **Three sync endpoints.** The phone sends its list of ids and times to `POST /api/v1/notes/sync`, and uploads what the server asks for with `PUT /api/v1/notes`. `DELETE /api/v1/notes` removes the copy.
- **Splitting** (`app/ai/splitting.py`): a note up to 1,500 letters stays whole. A longer one is cut between paragraphs, and every piece keeps the title.
- **Embeddings** (`app/ai/embeddings.py`): `gemini-embedding-2` with 768 numbers. A question and a note are sent in different formats, as Google's docs ask.
- **Indexing in the background** (`app/services/indexer.py`): an upload doesn't wait for Gemini. A note with an empty `indexed_at` is waiting, also after a restart.
- **The table `llm_calls`:** every AI call with its tokens, cost and time, never its text. The daily limit now goes on after a restart.
- **The library:** 158 of my public learning notes, in 163 pieces.

| Command | What it does |
|---|---|
| `python -m scripts.try_embeddings "..."` | Compares a sentence with ten made-up notes |
| `python -m scripts.import_library name=file.md` | Imports learning notes, one for each heading |
| `python -m scripts.search "..."` | Prints the five closest pieces of the library |

## What we saw

| Test | Right note first |
|---|---|
| 16 made-up notes, question in the same language | 15 of 15 |
| 16 made-up notes, question in the other language | 15 of 15 |
| The library, first look | 5 of 6 |

This is a first look and not a score. Phase 5 measures it with 30 questions.

## Decisions

- **The phone always wins,** even with an older note from a backup. The server copy can be deleted and rebuilt.
- **The newer embedding model,** $0.20 per million tokens and not $0.15. For 500 notes that is a cent, and changing the model later means indexing everything again.
- **The model's name is saved with every piece.** After a change of the model, the server indexes the old pieces again by itself.
- **No vector index yet.** PostgreSQL can compare some thousand pieces one by one, and that is exact.
- **An app can't write to the library.** Its `device_id` must be a UUID, and the library's is `library`.
- **`questions` and `agent_runs`** are made in phases 6 and 13, when something uses them.

## What we learned

- **Meaning beats shared words.** "How does a blind person use the app?" finds the note about accessibility.
- **Language and style count a little too.** For "Gaari ki service karwani hai", the electricity bill came just before the English note about the mechanic.
- **A small test is too easy.** With 16 notes, Roman Urdu looked perfect. With 158, one question put the right note first in English and at place 13 in Roman Urdu.
- **A note about many topics is close to none of them.** The Flutter notes have many ideas under one heading, and land low.
- **Search always returns something.** Biryani gets 0.54 in a library about programming, and a right note got only 0.62. One fixed limit won't work.

## Checked

- 304 tests, with a pretend phone and a pretend Gemini. Linting is clean, and the tables match the migrations.
- Sync, upload and indexing were tried on a real server. The upload answered in 24 ms.
- Importing the library again sent nothing to Gemini.
- Gemini was busy once during the import. The indexer waited a minute and finished by itself.
- The four imported files are public on GitHub, and were the same as the local ones.

## Known limits

- Only one server process may run, because the daily limit counts in memory while the server runs.
- 30 embedding calls at the same moment were too many, and one was dropped. 5 at once worked.
- A changed note can't be found until it is indexed again. Normally that takes a few seconds.

## Still to learn

Explaining embeddings was part of "done", and I skipped it for now. It is on the "Come back to this" list in `LEARNING_NOTES.md`.
