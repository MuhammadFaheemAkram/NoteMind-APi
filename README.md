# NoteMind API

The backend that gives the NoteMind apps a real AI assistant. Built with FastAPI, in small phases: see [PLAN.md](PLAN.md).

**Status:** the backend works and is online: accounts, five AI tools and a task finder for one note, search by meaning, and questions to all notes with sources. The Android and iOS apps use all of it, and the notes are saved in the account. Claude Code can read the notes of the demo user on my own computer. See [the last summary](docs/PHASE_14_SUMMARY.md).

## Run it

```bash
python3.15 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # then fill in JWT_SECRET_KEY
createdb notemind_db && alembic upgrade head
uvicorn app.main:app --reload --port 8018
```

Docs: http://127.0.0.1:8018/docs

## Build an app with it

- [The API guide](docs/API_GUIDE.md) has one example for every endpoint, the errors and the limits.
- [`contract/`](contract/README.md) has recorded answers to test an app against. A test fails when the API doesn't match them any more.

To reach the server from a phone on the same Wi-Fi, let it listen to more than this computer:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8018
```

`ipconfig getifaddr en0` prints the address of the Mac. Then http://ADDRESS:8018/health must open in the browser of the phone. Only do this in a network that you trust: without https, others in it could read the passwords and the notes.

## A demo user

Set `DEMO_USER_PASSWORD` in `.env`, then:

```bash
python -m scripts.seed_demo_user
```

`demo@notemind.app` then has 174 test notes: the 16 made-up ones of the evals and 158 learning notes from my other public projects. Run it again to put back what is missing, or with `--reset` to start again.

## Put it online

[docs/DEPLOY_EC2.md](docs/DEPLOY_EC2.md): the API on EC2, the database on Neon, and a backup every day.

## Check it

```bash
pytest
ruff check .
ruff format --check .
```

Tests never call a real AI service, and they don't need a `.env`. They do need an empty database of their own: `createdb notemind_test_db`.

## Try the AI

Add `GEMINI_API_KEY` to `.env` and start the server. It can have more than one key, with commas between them: when Google refuses one, the same call goes out again with the next (`app/ai/gemini_keys.py`). Make an account, and put the `access_token` of the answer in `ACCESS_TOKEN`. It works for an hour, then log in again with `/auth/login`:

```bash
curl http://127.0.0.1:8018/api/v1/auth/register -H "Content-Type: application/json" \
  -d '{"name": "Sara", "email": "sara@example.com", "password": "at least 8 characters"}'
```

Then try a tool:

```bash
curl -N http://127.0.0.1:8018/api/v1/ai/stream \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"tool": "summary", "content": "Login ke liye OTP use karenge, password nahi."}'
```

The other tools are `action_items`, `ask` (also send a `question`), `improve_writing` and `key_points`.

Each `data:` line is one event: pieces of text (`delta`), then one `done` or `error`. Press Ctrl+C half-way, and the log says `summary stopped`. `python -m scripts.try_stream` shows the pieces with their times, without a server.

Tasks with dates come back all at once. `written_on` is the day the note was written:

```bash
curl http://127.0.0.1:8018/api/v1/ai/tasks \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"content": "Friday tak API ready karni hai.", "written_on": "2027-03-03"}'
```

## Search the notes

Finds the notes in the account, when the user has switched on "Ask my notes" (`PUT /me/ask-my-notes`). Never the notes of somebody else. `found_by` is `meaning`, or `words` when the AI is not available:

```bash
curl http://127.0.0.1:8018/api/v1/search \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"query": "Cache ko kab saaf karna chahiye?"}'
```

## Ask all notes

The first event has the notes that were found, and `[1]` in the answer is the source with `n` 1:

```bash
curl -N http://127.0.0.1:8018/api/v1/ask \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"question": "What is a tombstone?"}'
```

For a follow-up, send the last questions and answers too, at most three, the oldest first. The server keeps no conversation:

```json
{"question": "Aur online?",
 "history": [{"question": "Nayi laptop battery kitne ki hai?", "answer": "Service centre mein 32,000 ki."}]}
```

The answer is saved, and the last event has its `id`. Use it for a thumbs `up` or `down`, or `null` to take it back:

```bash
curl http://127.0.0.1:8018/api/v1/ask/$ID/rating \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" -d '{"rating": "down"}'
```

A saved answer has the text of notes in it. So it is deleted when one of its notes is deleted, and with `DELETE /notes`.

`python -m scripts.ask "Mera BP kitna tha?"` does the same without a server, on the notes of the evals. With `--talk`, each question follows the last one.

## Use the notes in Claude Code

`mcp_server/` lets Claude Code search and read the notes, with MCP. It runs on your own computer, and needs the database and the demo user (`python -m scripts.seed_demo_user`), but not the API.

```bash
pip install -r requirements-mcp.txt
```

Then open Claude Code in this folder, and allow the server `notemind` when it asks. `.mcp.json` tells it how to start the server. Ask something like "What did I learn about refresh tokens?".

- There are two tools, `search_notes` and `read_note`. Both only read, and the database refuses to write for them.
- It shows the notes of `MCP_USER_EMAIL`, normally the demo user, and only when "Ask all my notes" is on for that user. **What Claude reads goes to Anthropic, and the question goes to Google.** The notes of the demo user are all made up or public.
- After a change in `mcp_server/`, open a new session: Claude Code starts the server only once.

## Score the AI

The AI is scored on the made-up notes in `evals/notes.md`.

```bash
python -m evals.run summary --note "what changed"   # real answers and the checks by code
python -m evals.mark summary                        # my marks
```

The scores are saved in `evals/SCORES.md`. Tasks with dates are scored by code, against the list in `evals/tasks.md`:

```bash
python -m evals.run_tasks --note "what changed"     # saved in evals/TASK_SCORES.md
```

Answers from all notes are scored on the 37 questions in `evals/ask_questions.md`:

```bash
python -m evals.run_ask --note "what changed"       # about five minutes
python -m evals.mark_ask                            # my marks for 15 of them
python -m evals.grade_ask                           # a second AI marks them all
python -m evals.grade_ask --check                   # does it agree with my marks?
python -m evals.run_ask --slow --note "what changed"  # follow-ups when the first call is too slow
python -m evals.grade_ask --slow
```

Speech to text is compared on ten recordings of my own voice, which stay in `evals/private/voice`. What to say is in `evals/voice.md`:

```bash
python -m evals.run_voice --note "what changed"     # saved in evals/VOICE_SCORES.md
python -m evals.run_tidy --note "what changed"      # the tidy notes from those words, three minutes
```

## Good to know

- Every endpoint under `/api/v1` needs `Authorization: Bearer <access_token>`, except `/auth/...`. `/health` doesn't.
- Passwords are saved as an Argon2 hash and refresh tokens as a SHA-256 hash. Notes and questions belong to a user, and are deleted with the account.
- With a `SIGNUP_CODE` in `.env`, only people who have it can sign up. Each user has 50 AI answers a day (`AI_REQUESTS_PER_USER_PER_DAY`).
- Somebody forgot the password? `python -m scripts.set_password friend@example.com` prints a new one.
- Every error has the same shape: `detail`, `code` and `requestId`.
- The text of a note is never logged, and no email or password either.
- The notes are saved in the account, and a phone keeps a copy to read. The app fetches all of them at the login with `GET /notes`, and changes one at a time. No pages: 1,000 notes, the most in one account, are about 2 MB.
- Saving a note doesn't send it to Google. Only "Ask my notes" does, and switching it off deletes what was prepared.
- New AI calls stop for the day after `DAILY_LIMIT_USD`. Every call is saved in `llm_calls`, so a restart goes on counting. Run only one server process.
- After that, notes are split and indexed in the background. A note with an empty `indexed_at` is still waiting.
- `python -m scripts.import_library name=file.md` imports learning notes for the evals, one for each heading. They belong to nobody, so no user finds them, and `python -m scripts.search "question"` prints the closest pieces.
- `python -m evals.run_search --note "what changed"` scores three ways to search on 30 questions. `python -m evals.compare_models` tries an older embedding model on the same questions, and takes about two minutes on the free tier.
