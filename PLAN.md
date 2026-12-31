# NoteMind AI: plan

Turn NoteMind's simulated assistant into a real one. You write or record a messy note, and it becomes a summary, a list of tasks with dates, and something you can ask questions about later.

**Goal:** learn the AI engineering skills that OrderDesk doesn't cover, on an app you already have.
**You are the real user.** The notes are your own, so you'll notice when the AI is wrong.
**Order of work:** backend and AI first, then Android, then iOS. Flutter comes last.
**Finish line:** Phase 11, when the real AI works and is tested in both native apps.

| Part | Phases | Result |
|---|---|---|
| A. Backend and AI | 1 to 7 | All AI features work and are tested, without any app |
| B. Android | 8 to 9 | The real AI in NoteMind-Android |
| C. iOS | 10 to 11 | The real AI in NoteMind-iOS (**finish line**) |
| D. Extras | 12 to 14 | Voice, weekly review agent, notes in Claude Code |
| E. Flutter | 15 to 16 | The same features in NoteMind-Flutter |

---

## 1. Where NoteMind stands today

Checked in the three repos on 25 December 2026.

| | Flutter | iOS | Android |
|---|---|---|---|
| Status | All 6 phases done (Nov 2026) | All 6 phases done (Aug 2026) | All 6 phases done (June 2026) |
| AI | Fixed text rules on the device | Same idea | Same idea |
| Tools | Summary, action items, ask, improve writing, key points | Summary, tasks, chat about one note | Same five as Flutter |
| Extra | Saved answers, search over answers | Tags, Tasks tab, chat kept per note | Saved answers |
| Place to plug in real AI | `AiService` | `AIService` | `AiService` |

**What is missing:** a backend, real AI, questions across *all* notes, and voice. Android and Flutter also have no Tasks tab.

**What the fake engines can't do:** the Flutter engine, whose docs list its limits, matches words and not meaning, so "When do I leave?" misses "Fly to Lisbon on May 12". It only knows English words, so Roman Urdu notes fail. The Android one is simpler still: its summary is the start of the note.

---

## 2. One note, start to finish

You record after a call:

> Kal client se baat hui, login ke liye OTP use karenge, password nahi. Friday tak API ready karni hai aur Bilal ko design bhejna hai.

1. **Voice becomes text**, and the original wording is kept.
2. **Summary:** "Login will use OTP, not a password."
3. **Suggested tasks:** "Finish the API, due Friday" and "Send the design to Bilal". You tick the ones to keep.
4. **Two weeks later** you ask: "What did we decide about login?"
5. **Answer:** "You decided to use OTP and no password [1]." Tapping [1] opens the note.

---

## 3. Decisions

| Decision | Why |
|---|---|
| **Backend first, then Android and iOS, Flutter last** | Your choice. The AI is finished and measured before any app depends on it. |
| **One written contract for all apps** | The apps come later, so mistakes in the API would be found late. Phase 7 fixes that with recorded answers that every app tests against. |
| **New repo: `NoteMind-APi`** | Same naming and layers as your other APIs: route, service, repository, model |
| **The server has the notes, and the phone keeps a copy to read** | Since phase 9.6. A lost phone loses no notes. New, edit and delete need a connection, so there is nothing to merge. Before that the phone was the truth. |
| **All phones of an account have the same notes** | Since phase 9.6. A question searches only the notes of the account. |
| **The on-device engines stay** | They answer when you are offline |
| **Accounts, from phase 9.5 on** | Some friends test the app, so everything belongs to a user. Until phase 9 there was one private access token. |
| **Gemini, the same as OrderDesk** | You have already chosen it and written the code. See "What comes from OrderDesk" below. |
| **Embeddings through an API** | Your EC2 server has 1 GB of RAM, which is too little for a local embedding model next to your other APIs |

### What comes from OrderDesk

OrderDesk is a separate, **private** repo in a folder next to this one, inside the same parent folder. Claude Code finds the files there by itself. You don't need to copy anything.

| Needed in | What to look for | Ready when |
|---|---|---|
| Phase 1 | `client.py`, the file that talks to Gemini (planned at `backend/app/ai/client.py`), and the model name it uses | OrderDesk's order reader works |
| Phase 2 | The scoring script in `backend/evals/` | OrderDesk's order reader has a score |
| Phase 13 | The agent loop in `backend/app/ai/` | OrderDesk's Stage 5 (order agent) is finished |

**If something is missing or not finished, Claude Code stops and tells you.** It doesn't write its own replacement, and it never changes anything in OrderDesk. The full rules are in `CLAUDE.md`.

---

## 4. What is new compared with OrderDesk

You already know model calls, prompts, structured output and scoring from OrderDesk, so this plan moves through them quickly.

| New skill | Phase |
|---|---|
| Streaming a real answer, and stopping it | 1 |
| Comparing AI against a simple baseline | 2 |
| Making the AI prove its answer with a quote | 3 |
| Embeddings and vector search | 4, 5 |
| Measuring search quality | 5 |
| RAG with sources, and saying "not in your notes" | 6 |
| Using one model to grade another, and checking the grader | 6 |
| Designing one AI API for three apps | 7 |
| Reading an AI stream in Kotlin and Swift | 8, 10 |
| Speech to text for mixed Urdu and English | 12 |
| An agent that reads many notes | 13 |
| MCP: letting other AI tools use your notes | 14 |

---

## 5. How the parts connect

```text
Android (Room)     iOS (SwiftData)     Flutter (drift, last)
   |                    |                    |
   |   each app picks:  on-device engine (offline)
   |                    remote service (online)
   +--------------------+--------------------+
                        |
                        v
              NoteMind-APi (FastAPI)
                 |        |        |
                 v        v        v
          Gemini chat   Gemini   speech to text
                     embeddings  (Phase 12)
                        |
                        v
      PostgreSQL + pgvector (the notes, split and indexed)
```

---

## 6. Backend

### Tables (from Phase 4)

| Table | Main fields |
|---|---|
| `users` | id, name, email, password_hash, ask_my_notes, created_at (Phase 9.5) |
| `notes` | id, user_id, device_id, local_id (text), title, content, content_hash, created_at, updated_at, indexed_at |
| `note_chunks` | id, note_id, position, text, embedding, embedding_model |
| `questions` | id (UUID), device_id, question, full_question, answer, source_note_ids, rating, created_at |
| `llm_calls` | purpose, model, input_tokens, output_tokens, cost_usd, duration_ms, ended, created_at |
| `agent_runs` | id, steps, proposals, created_at (Phase 13) |

`user_id`, `device_id` and `local_id` together are unique. Since phase 9.6 the notes of an account have the fixed `device_id` value `account`. `local_id` is stored as text, because Android and iOS use UUIDs and Flutter uses numbers. The notes of the evals belong to nobody and use `library` and `evals`.

### Endpoints

| Method and path | Purpose | Phase |
|---|---|---|
| `GET /health` | Health check | 1 |
| `POST /api/v1/ai/stream` | One tool on one note, streamed. Options: question, maximum number of points. | 1 |
| `POST /api/v1/ai/tasks` | Tasks with dates from one note | 3 |
| `GET /api/v1/notes` | All notes in the account | 9.6 |
| `PUT` and `DELETE /api/v1/notes/{local_id}` | Save or delete one note | 9.6 |
| `PUT /api/v1/me/ask-my-notes` | If Google may get all notes, for questions | 9.6 |
| `DELETE /api/v1/notes` | Delete all notes in the account | 9.6 |
| `POST /api/v1/search` | Search by meaning, and by words only when the AI is not available | 5 |
| `POST /api/v1/ask` | Question across all notes, streamed with sources | 6 |
| `POST /api/v1/ask/{id}/rating` | Thumbs up or down | 6 |
| `POST /api/v1/voice` | Recording in, transcript and tidy note out | 12 |
| `POST /api/v1/review` | Weekly review, streamed | 13 |

### Stream format

The same for every app. Each `delta` is only the next piece of text. `sources` and `id` only come from `/ask`:

```text
data: {"sources": [{"n": 1, "local_id": "7f3a...", "title": "Client call", "snippet": "login ke liye OTP"}]}
data: {"delta": "You decided "}
data: {"delta": "to use OTP"}
data: {"done": true, "id": "0b6f1c1e-..."}
data: {"error": "AI_UNAVAILABLE"}
```

Once a stream has started, the HTTP status is already sent as 200. A later failure must arrive as an `error` line. A stream that ends without `done` or `error` counts as broken.

Summaries, action items and key points are sent as plain lines without bullet marks. Each app adds its own.

A note without action items gives a stream with only `done`. Each app shows its own words for that.

---

## 7. What each app needs

Found by reading the three codebases. Several of these would be bugs if missed.

| | Android | iOS | Flutter |
|---|---|---|---|
| **Stream type** | `Flow<String>` where each item is **the whole text so far** | `AsyncStream<String>` where each item is **the next piece** | `Stream<String>` where each item is the next piece |
| **Errors in a stream** | Works, a `Flow` can throw | **Not possible today.** Change to `AsyncThrowingStream`. | Works |
| **Where to switch the AI** | `AiModule` binds `FakeAiService` | `AppEnvironment` creates `FakeAIService` | `FakeAiService` is registered as `AiService` |
| **Network code today** | None. No HTTP library and no INTERNET permission. | None. `URLSession` is enough, no library needed. | None. Two tests forbid it: `architecture_test.dart` and `android_manifest_test.dart`. |
| **Tasks** | No table, no tab. Room goes from version 2 to 3. | Table and tab exist. Add date, date wording and quote. | No table, no tab. drift goes from version 2 to 3. |
| **Tools** | All five | Summary, tasks and ask. Leave it at three for now. | All five |
| **Saved answers** | AI history | Chat for each note | AI history |

**Three traps:**

1. **Android repeats text if you forget the difference.** The server sends pieces, so `RemoteAiService` must add them up before it emits.
2. **iOS would lose ticked tasks.** Running "Extract tasks" again keeps a task only if its text is identical. A real model words tasks differently each time, so ticked tasks would disappear. Match by the **quote** from the note instead: two quotes that overlap in the note are the same task, because a quote can be a little shorter or longer the next time.
3. **iOS would save broken answers.** Today it saves whatever text arrived. When the connection drops, it must not look like a finished answer. Text the user stopped on purpose can still be kept.

**Promises to update in every app:** the README, SECURITY and AI docs say that nothing leaves the device. Say exactly what is sent, when, and how to switch it off.

**Testing with a server on your computer:** the Android emulator reaches it at `10.0.2.2`. Both platforms block plain `http` by default, so allow it for your local address in debug builds only.

---

## 8. AI rules

- **Answer in the note's language and style.** A Roman Urdu note gets a Roman Urdu summary.
- **Tasks must be proven.** Each task includes the exact words it came from. Code checks that those words are in the note, and drops the task if they aren't.
- **Dates:** the app sends the day the note was written, as the phone shows it. "Kal" counts from that day, not from today. Keep the original wording ("Friday tak") next to the date.
- **Answers use only the notes they are given,** with a source number for each fact. If the notes don't contain the answer, it says so.
- **Notes are information, not instructions.** A note that says "ignore your rules" changes nothing.
- **Nothing is saved or changed without your tap.** The AI suggests, and you accept.

---

## 9. Your test data

- **Learning notes you already have:** the `LEARNING_NOTES.md` files in DevJourney-APi, SpendWise-APi, NoteMind-iOS and NoteMind-Flutter contain 168 sections. A script imports each section as a note. Your other repos can add more.
- **About 20 notes in Roman Urdu or mixed language,** written by you. The model can't be tested on how you write without them.

**Your GitHub repos are public.** Keep personal notes and recordings in `evals/private/`, and add that folder to `.gitignore` before the first commit.

---

## 10. Cost and privacy

Use the same Gemini model as OrderDesk. Paid prices per million tokens, checked on 25 December 2026:

| Model | Input | Output | 1,000 summaries | 1,000 questions | One full answer test |
|---|---|---|---|---|---|
| `gemini-2.5-flash-lite` | $0.10 | $0.40 | $0.27 | $0.46 | $0.03 |
| `gemini-3.5-flash-lite` (OrderDesk's model) | $0.30 | $2.50 | $1.20 | $1.90 | about $0.10 |
| `gemini-3.1-flash-lite` | $0.25 | $1.50 | $0.82 | $1.35 | $0.08 |
| `gemini-3.8-flash`, from 1 January 2027 | $1.50 | $7.50 | $4.50 | $7.50 | $0.43 |

- **Assumptions:** a summary is 1,500 tokens in and 300 out, a question is 3,000 in and 400 out, and an answer test is 30 questions plus grading. Thinking tokens count as output, so real costs can be higher.
- **Price change:** until 31 December 2026, `gemini-3.8-flash` costs half of the price shown.
- **Embeddings:** `gemini-embedding-2` is $0.20 per million tokens. Indexing 500 notes costs about 3 cents.
- **Speech to text** is not included. Phase 12 measured it: about $0.006 for a recording of two minutes, with the tidy note.

**The chat and embedding models above have a free tier, with two catches:**

1. **Privacy.** Google uses free-tier content to improve its products, but not paid-tier content. On the free tier, use only made-up notes and your public learning notes. **Switch to the paid tier before you use personal notes or recordings.**
2. **Low limits.** The free tier allows only a few requests per minute. Eval scripts must slow down and retry when they hit the limit.

---

## 11. Phases

Each phase ends with something that works, a `docs/PHASE_X_SUMMARY.md` and a commit in the repo it changed.

**For app phases,** open Claude Code in that app's folder and say:

```text
Read PLAN.md and CLAUDE.md in the NoteMind-APi folder. Ask me for the path if you can't find it.
Start phase 8. Follow this repo's own conventions.
```

---

## Part A. Backend and AI

Everything here is tested with scripts and `curl`. No app is needed.

### Phase 1. First streamed answer

**You learn:** server-sent events, async generators, stopping work early.

- [x] Create the repo with your usual layers, error format, logging, tests and `/health`. No database yet.
- [x] Check the access token on every `/api/v1` endpoint
- [x] Find `client.py` in the OrderDesk folder (section 3), make an adapted copy in `app/ai/client.py`, and add streaming
- [x] `POST /api/v1/ai/stream` for the summary tool only
- [x] Stop the model call when the caller disconnects
- [x] Log tokens and cost, and set a daily limit

**Done when:** `curl -N` shows the answer arriving in pieces, and pressing Ctrl+C stops the model call in the log.

### Phase 2. All five tools, with a score

**You learn:** baselines, judging open-ended text, prompt injection.

- [x] Prompts for summary, action items, ask, improve writing and key points
- [x] Reuse the scoring approach from OrderDesk's `evals` folder (section 3)
- [x] 15 test notes: 5 English, 5 Roman Urdu, 5 mixed
- [x] Mark the answers yourself from 0 to 2. The summary and action items were also compared with the old engine. It lost clearly, and it was only a placeholder, so the other tools are scored on their own.
- [x] Code checks: right format, right language, and no numbers or names that aren't in the note
- [x] One note that tries to trick the AI

**Done when:** the AI gets at least 80% of the points on every tool, and none of the 15 summaries contains an invented fact.

### Phase 3. Tasks with dates

**You learn:** proving AI output with quotes, precision and recall.

- [x] `POST /api/v1/ai/tasks` returns task, date, original date wording and quote
- [x] Drop any task whose quote is not in the note
- [x] Test dates: "Friday tak", "kal", "agle hafte", and a note with no date
- [x] Run the same note three times. The wording may change, but the quotes should match the same sentences.
- [x] Score on the 15 notes: tasks found, and tasks that are wrong

**Done when:** it finds at least 90% of the real tasks, and at most 1 suggestion in 10 is wrong.

### Phase 4. Store and index the notes

**You learn:** embeddings, splitting text, vector columns.

- [x] PostgreSQL with the pgvector extension, and the tables from section 6 (`questions` comes in phase 6, `agent_runs` in phase 13)
- [x] The three sync endpoints, tested with a script that pretends to be a phone
- [x] Split long notes by paragraph, and keep the title with every piece
- [x] Create embeddings, and only again when the text has changed
- [x] Import your learning notes as the `library`
- [x] Print the five closest pieces for a few questions and look at them

**Done when:** editing one note re-indexes only that note, and you can explain why two pieces with no shared words can still match.

### Phase 5. Find the right note

**You learn:** search quality, hybrid search.

- [x] Write 30 questions and the note that answers each. Include Roman Urdu questions about English notes.
- [x] Measure how often the right note is in the top 5
- [x] Compare three ways: words only, meaning only, both combined. Reuse your full-text search from DevJourney.
- [x] Compare two embedding models, for example `gemini-embedding-001` and `gemini-embedding-2`
- [x] Keep the best, and write down the numbers

**Done when:** the right note is in the top 5 for at least 27 of 30, and you can explain the misses.

### Phase 6. Ask my notes

**You learn:** RAG, sources, refusing to guess, grading with a model.

- [x] `POST /api/v1/ask` sends the best pieces to the model and streams an answer with source numbers
- [x] Turn follow-ups such as "aur uski date?" into a full question before searching
- [x] 30 test questions, 8 of them with no answer in the notes
- [x] A model grades the answers. You grade 15 yourself and compare. (13 were marked, and the grader agrees on 12.)
- [x] For each wrong answer, decide which part failed: the search or the writing

**Done when:** at least 26 of 30 are right, at least 7 of the 8 "no answer" questions are refused, and the grader agrees with you on at least 13 of 15.

### Phase 7. Ready for the apps

**You learn:** designing an AI API that several apps can rely on.

- [x] A `contract/` folder with recorded answers: a normal stream, an error half-way, a stream that just stops, an answer with sources, a "not in your notes" answer, tasks, and each error code
- [x] A test that fails if the API no longer matches these files
- [x] `docs/API_GUIDE.md` with one example for every endpoint
- [x] Limits: note length, question length, requests per minute, daily cost
- [x] Run it where a phone can reach it: your computer on the same Wi-Fi, or EC2 (section 12)

**Done when:** all evals still pass, and someone who has never seen the code could build an app from the guide and the contract files.

---

## Part B. Android

### Phase 8. Real AI in the Android app

**Repo:** NoteMind-Android. **You learn:** reading an AI stream with OkHttp and Flow.

- [x] INTERNET permission, and OkHttp with kotlinx.serialization
- [x] `RemoteAiService` that adds up the pieces (trap 1 in section 7)
- [x] A class that picks remote or on-device, and a choice in Settings
- [x] When offline, use the on-device engine and show which one answered
- [x] Stop cancels the request. An error half-way keeps the text and offers Retry.
- [x] Server address and token in `local.properties`, which is not committed

**Tests:** the contract files played by a local test server, cancel closes the connection, the picker, and the existing ViewModel tests still pass.

**Done when:** all five tools stream on a real phone, Stop works, and airplane mode still gives an answer.

### Phase 9. Tasks, sync and Ask my notes on Android

**Repo:** NoteMind-Android. **You learn:** one-way sync, showing sources.

- [x] Room version 3 with a `tasks` table
- [x] Choose which suggested tasks to keep, then a Tasks tab grouped by note
- [x] Sync after a save and on app start, with a switch in Settings that also deletes the server copy
- [x] Ask my notes screen with tappable sources and thumbs up or down
- [x] Update README, SECURITY and the AI docs

**Tests:** migration from version 2 to 3, task use cases, sync with no network, Ask screen states (loading, streaming, no answer, error), and CI is green.

**Final check on a real phone:** slow network, network lost during an answer, app in the background, app closed and reopened, a very long note, a Roman Urdu note, dark mode and large text.

**Done when:** the final check passes and you have used it for your own notes for a few days.

**Still open:** CI ran after the push on 27 December 2026 and failed in "Verify Android project". The same checks pass on the Mac, and the cause is not known yet (put aside for now). Also open: the days with your own notes, which need the paid tier first. The final check passed on 27 December 2026.

---

## Part B2. Accounts, notes in the account, and online

Decided on 27 December 2026: some friends will test the app, so everybody gets an account, and notes must survive a lost phone. Three steps, in this order, before the iOS app.

### Phase 9.5. Accounts

**Repo:** this one first, then NoteMind-Android.

**On the server**, in the style of my other APIs:

- [x] Tables `users` and `refresh_tokens`. Passwords only as an Argon2 hash, refresh tokens only as a SHA-256 hash.
- [x] Sign up, log in, refresh, log out, "who am I", and delete my account with everything in it
- [x] An access token for 60 minutes and a refresh token for 30 days. A refresh token works once. When an old one comes back, that login ends.
- [x] A limit for guessing passwords, for each email and each address
- [x] Every other endpoint needs a login. The one shared `ACCESS_TOKEN` goes away.
- [x] Notes and questions belong to a user, and nobody can read, change, rate or delete those of another
- [x] A script to set a new password for a friend who forgot it, because there is no email service
- [x] The new requests, answers and errors in `contract/` and in the guide

**In the Android app:**

- [x] Sign up and log in screens. Without a login there is no way into the app.
- [x] The login stays after closing the app, and the app opens without a connection
- [x] The tokens are encrypted with the Android Keystore, and a new access token is fetched by itself
- [x] When the login has ended, the app asks for it again and keeps the notes
- [x] Settings: who is logged in, log out, delete my account
- [x] The notes on the phone belong to one account. When somebody else logs in, the app asks before it removes them.
- [x] A release build has the address of the server too, because it holds no secret now

**Tests:** one user can never reach the notes of another, two refreshes at the same time, a login that ended, the app without a connection, and a second user on the same phone.

**Done when:** two accounts on the emulator each see only their own notes, answers and tasks.

### Phase 9.6. Notes saved in the account

**Repo:** this one first, then NoteMind-Android.

The server has the notes. The phone keeps a copy, so that they can be read without a connection. **No two-way sync** (my decision, 28 December 2026): it is not needed for some friends, and I have built it in other projects.

**On the server:**

- [x] Fetch all notes of an account, save one, and delete one or all. Notes belong to the account and not to a phone.
- [x] No pages: an account has at most 1,000 notes, and all of them come in one answer. Measured: 1,000 notes of 400 words are 2.4 MB, and take the server 14 ms.
- [x] **Google gets the notes only when the user switches on "Ask my notes".** Saving a note doesn't send it to Google.

**In the Android app:**

- [x] Log in: fetch all notes, save them on the phone, and only then open the app
- [x] New, edit and delete go to the server first, and then to the phone. Without a connection they are refused, and the text that was typed stays on the screen.
- [x] Notes from before the accounts go into the account at the first login
- [x] "Clear all data" deletes the notes in the account too
- [x] The switch "Copy my notes" becomes the switch for "Ask my notes"

**Removed:** the three endpoints from phase 4 that kept a copy from each phone (`POST /notes/sync`, `PUT /notes`, and `DELETE /notes` with a `device_id`), and the `device_id` in `/ask` and `/search`. No app used them any more.

**Stays as it is:** tasks and saved AI answers are only on the phone, and the engine on the phone takes over when the AI isn't available.

**Known limits:** a change on another phone is seen at the next login. When a note is changed on two phones, the last one wins.

**Done when:** I remove the app, install it again, log in, and all my notes are there. (Done on the emulator. On my phone, the first login took the notes on it into the account.)

### Phase 9.7. The server on Amazon EC2

**Repo:** this one first, then a small change in NoteMind-Android. **Comes before phase 10**, so the iOS app is built against the real address. **The server is online.**

**The parts:** the API runs on EC2 next to my other APIs, the database is PostgreSQL on Neon (my decision, as in my other projects, and not Render), and the apps reach it over https. The steps are in `docs/DEPLOY_EC2.md`.

**1. Whose notes are searched**

- [x] Everybody finds only their own notes. The learning notes are no longer searched for all users.
- [x] A demo user, `demo@notemind.app`, has all test notes: the 16 made-up ones and the 158 learning notes. `python -m scripts.seed_demo_user` makes it, on the Mac and on the server.
- [x] The evals keep a copy of their own that belongs to nobody, so the scores don't change when somebody edits the demo notes.

**2. Database on Neon**

- [x] A Neon project in the same region as the server (Sydney). The free plan has no end date, 1 GB and pgvector.
- [x] The direct address, without `-pooler`, and encrypted with `PGSSLMODE=require`
- [x] `alembic upgrade head`, then the demo user

**3. API on EC2**

- [x] Scripts like those of Evently: setup, deploy, run one command. The path is `/notemind/`, the port 8018.
- [x] **One process only**, `--proxy-headers`, and Nginx without buffering and with a read timeout of 120 seconds
- [x] Every package exists for Python 3.15 on Linux
- [x] The code on GitHub, the setup on the server, and the secrets in `/etc/notemind/notemind.env`
- [ ] Enough free memory next to the other APIs (`free -h`)

**4. Ready for friends**

- [x] A backup of the database every day, and 14 are kept. Restoring one works on the Mac.
- [ ] Restore one backup from the server
- [x] Only my friends can sign up: `SIGNUP_CODE`, and a field for it in the Android app
- [x] 50 AI answers a day for each user, so that one friend can't use up the free tier (about 500 calls a day for everybody together)
- [x] The address of the server in the Android app

**Done when:** a release build on my phone, on mobile data and without the Mac, signs up, streams a summary, finds tasks and answers from my notes. After a restart of the server everything still works, and no text of a note is in its log.

**While the Gemini key is free:** Google may use what is sent to improve its products. So my friends and I only write made-up notes, and the app says so on the sign up screen. Real notes need the paid tier.

---

## Part C. iOS

### Phase 10. Real AI in the iOS app

**Repo:** NoteMind-iOS. **You learn:** `URLSession` streaming, errors in async streams.

- [x] Sign up and log in, with the tokens in the Keychain. It was planned for phase 11, but since phase 9.5 the server answers nothing without a login
- [x] Change `AIService` and `AIRepository.ask` to `AsyncThrowingStream`, and fix the callers and tests. Do this first, with the fake engine still in place.
- [x] `RemoteAIService` with `URLSession`, no library
- [x] A type that picks remote or on-device, created in `AppEnvironment`, and a choice in Settings
- [x] When offline, use the on-device engine and show which one answered
- [x] A broken answer is shown with Retry and is not saved as finished (trap 3)
- [x] Send the summary length setting as the maximum number of points
- [x] Server address in a config file that is not committed

**Tests:** the same contract files as Android, played through a custom `URLProtocol`, cancel stops the request, and all existing tests still pass.

**Done when:** summary, tasks and ask work in the iOS simulator, Stop works, and with the server off the device still gives an answer. (It said "a real iPhone" first. I have no paid Apple account, so iOS is only tested in the simulator.)

### Phase 11. Tasks, sync and Ask my notes on iOS (finish line)

**Repo:** NoteMind-iOS. **You learn:** SwiftData changes, keeping two apps consistent.

- [x] Add date, date wording and quote to `GeneratedTaskEntity`
- [x] Match tasks by quote when running again, so ticked tasks stay ticked (trap 2)
- [x] Show dates in the existing Tasks tab
- [x] Notes in the account with the same rules as Android (phase 9.6): fetch at the login, the server first, no two-way sync
- [x] Ask my notes screen, like the Android one
- [x] Delete the account in the app, because then the account has the notes
- [x] Another login on the same phone asks before it removes the notes, like on Android
- [x] Update README, SECURITY and the AI docs

**Tests:** opening a database made by the old version, running extract twice with different wording, sync with no network, Ask view model states, and CI is green. (Everything passes on the Mac. CI runs after the push.)

**Final check in the iOS simulator:** the same list as Android. The simulator has no VoiceOver and no airplane mode, so check the labels with Xcode's Accessibility Inspector, and switch the server off instead.

**Done when:** the final check passes, and the same note gives equally good results in both apps.

---

## Part D. Extras (optional)

### Phase 12. Voice notes

**Repos:** NoteMind-APi, Android, iOS. **You learn:** speech to text, choosing a service with your own data.

- [x] Compare two speech services on 10 of your own recordings, before any app work
- [x] `POST /api/v1/voice` turns a recording into a tidy note, and keeps the original transcript next to it
- [x] Score names, numbers and dates, because those mistakes matter most
- [x] Record button on Android, then iOS, with a length limit and a clear microphone permission message

**Start with** `gemini-transcribe-1`, Google's speech-to-text model, and ElevenLabs `scribe_v3` (both newer than when this plan was written). A third way costs nothing extra: `gemini-3.5-flash-lite`, the chat model, also takes sound, and a prompt can ask it for Roman Urdu. Google's list of languages has Hindi but not Urdu. Gemini uses the SDK and key you already have. One Urdu study found that Whisper large-v3 often translated the English words or wrote them in Urdu script.

**Done when:** you have chosen one with numbers, and a two-minute mixed-language recording becomes a note you would keep.

### Phase 13. Weekly review agent

**Repos:** NoteMind-APi, Android, iOS. **You learn:** agents that read a lot, limits, checking the steps and not only the result.

> **Wait for OrderDesk.** This phase builds on the agent loop from OrderDesk's Stage 5.
> Before starting, Claude Code checks the OrderDesk folder. If Stage 5 isn't finished, it stops and tells you, and this phase waits.
> While waiting, do Phase 12, 14 or 15. None of them needs OrderDesk.

- [ ] Read OrderDesk's finished agent loop and explain what will be reused and what is different here
- [ ] Tools: list notes by date, search notes, read a note, suggest a task
- [ ] It writes "what happened this week" and suggests forgotten tasks, each with its source note
- [ ] You accept or reject each suggestion in the app
- [ ] Limits on steps and cost, and every step saved so you can read it
- [ ] Test with a week that contains nothing useful

**Done when:** three real weekly reviews each find something useful, and none invents a task.

### Phase 14. Use your notes from Claude Code

**Repo:** NoteMind-APi. **You learn:** MCP, a standard way to give AI tools access to data.

- [x] A small MCP server with two read-only tools: search notes and read a note
- [x] Connect it to Claude Code

**Done when:** you can ask Claude Code "what did I learn about refresh tokens?" and it answers from your notes.

---

## Part E. Flutter

By now the API is stable and two apps already use it, so this part should go quickly.

### Phase 15. Real AI in the Flutter app

**Repo:** NoteMind-Flutter

- [ ] Change the two tests that forbid network code, so they allow it only in the remote AI and sync classes
- [ ] `RemoteAiService`, the picker, the Settings choice and the offline fallback
- [ ] The same contract tests as the other apps

**Done when:** all five tools work on Android and iOS from the one Flutter app.

### Phase 16. Tasks, sync and Ask my notes on Flutter

**Repo:** NoteMind-Flutter

- [ ] drift version 3 with a `tasks` table, a migration test and a Tasks tab
- [ ] Sync, Ask my notes, and any extras you built in Part D
- [ ] Update README, SECURITY and the docs, then the same final check as the native apps

**Done when:** all three apps give the same results for the same note.

---

## 12. Deployment

See `docs/DEPLOY_EC2.md`.

---

## 13. New words

| Word | Meaning |
|---|---|
| Server-sent events (SSE) | One HTTP response that stays open and sends text in pieces |
| Baseline | A simple method you must beat to prove the AI is worth it |
| Embedding | A list of numbers for a piece of text. Similar meanings get similar numbers. |
| Chunk | A piece of a note that is indexed on its own |
| Hybrid search | Search by words and by meaning together |
| Hit rate at 5 | How often the right note is in the first five results |
| RAG | Find the right text first, then let the model answer from it |
| Precision and recall | How many suggestions are right, and how many of the right ones were found |
| LLM judge | A model that grades another model's answers |
| MCP | A standard that lets AI tools use your data and functions |
