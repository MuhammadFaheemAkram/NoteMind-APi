# Phase 1 summary: first streamed answer

**Finished:** 25 December 2026

## Goal

Send one note, and see its summary arrive in pieces. When the caller leaves, the model stops too.

## What was built

- **The base:** config, logging with a request id, one error format, `/health`, and a token check on every `/api/v1` endpoint. No database yet.
- **The Gemini client** (`app/ai/client.py`): gives the answer piece by piece, explains failures, and records every call.
- **The summary tool:** a prompt in its own file, with the note marked as information and not as instructions.
- **`POST /api/v1/ai/stream`:** pieces of text (`delta`), then exactly one `done` or `error`.
- **Stop on disconnect:** the connection to Gemini closes as soon as the caller has gone.
- **A log line for every call:** tokens, cost, time to the first piece and total time. Never any words.
- **A daily limit:** $0.25 by default, set with `DAILY_LIMIT_USD`.

## How a request flows

```text
curl or app
  -> middleware       request id, one log line at the end
  -> token, input, daily limit    problems here are normal HTTP errors
  -> status 200, the stream starts
  -> ai_service       turns pieces and failures into events
  -> summary          prompt + marked note
  -> client           Gemini, piece by piece
  -> log and daily limit get the numbers
```

| When it goes wrong | What the caller gets |
|---|---|
| Before the stream | 401 `UNAUTHORIZED`, 422 `VALIDATION_ERROR`, 429 `DAILY_LIMIT_REACHED`, 503 `AI_UNAVAILABLE` |
| After the stream has started | An `error` line: `AI_BUSY`, `AI_UNAVAILABLE`, `AI_BAD_ANSWER` or `INTERNAL_ERROR` |
| The connection breaks | No `done` and no `error`, so the answer is not finished |

## What we measured

One made-up Roman Urdu note, `gemini-3.5-flash-lite`, average of three runs each:

| Thinking | First piece | Tokens out | Cost |
|---|---|---|---|
| `minimal` (used) | 1.3 s | 50 | $0.0002 |
| `high` | 4.0 s | 850 | $0.0022 |

Both gave correct facts. Thinking comes before the first piece, so streaming can't hide it, and it is billed as output. This is one short note, so other tools may need another level.

## Decisions

- **The stream starts at once,** before the first piece. Otherwise nobody would notice a caller who leaves while the model is thinking.
- **Plain ASGI middleware,** because the usual FastAPI wrapper gets in the way of stopping a stream.
- **Own response class** instead of FastAPI's built-in one, which adds keep-alive lines that are not in our format.
- **A stopped call is estimated,** on the high side. Gemini sends the token counts last, so we never get them.
- **No waiting on "too many requests".** The caller hears `AI_BUSY` right away.

## Checked

- 61 tests, with a pretend Gemini. Three of them hang up on a real server: while the model thinks, half-way, and while a lot is being sent.
- The stopping code was broken on purpose in three ways, and the tests caught each one.
- With the real Gemini: a full answer, and Ctrl+C before the first piece and half-way. Both show `summary stopped` in the log.

## Known limits

- The daily limit is in memory. A restart sets it back to zero, and it needs a single server process. The database in phase 4 fixes this.
- Calls that run at the same time can go a little over the limit, because a call is counted when it ends.
- Summary quality is not measured yet. "Kal" was left out every time, and some summaries start with filler like "Client se baat hui hai". Phase 2 scores this.
- Notes that try to trick the model are not tested yet. That is phase 2 too.

## Still to learn

Streaming is on the "Come back to this" list in `LEARNING_NOTES.md`.
