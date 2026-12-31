# NoteMind API

The backend that gives the NoteMind apps a real AI assistant. Order of work: backend and AI first, then Android, then iOS, and Flutter last. The full plan is in `PLAN.md`. Read only the sections the current phase needs.

**Next phase:** 12 (voice notes), started: `POST /api/v1/voice` works on the Mac. The record button is built on Android and iOS. Next: finish the phase, on my word
**Handoff note:** phases 1 to 11 and 14 are finished, and the server is **online** (EC2 in Sydney, Neon in the same region, `docs/DEPLOY_EC2.md`). Its address is only in `local.properties` (Android) and `Config/Local.xcconfig` (iOS), both ignored by git. Not checked yet: one restored backup from the server, `free -h`, and the Android release build on mobile data. **Still open from phase 9:** CI fails on GitHub in "Verify Android project" (passes on the Mac, ignore for now), and a few days with my own notes (needs the paid tier). The API is a promise: new things are fine, removing or renaming needs my OK. For a phone, start the server with `--host 0.0.0.0` (README).
- **iOS (phases 10 and 11):** everything that Android has, now also tasks with dates, notes in the account, Ask my notes, deleting the account and voice notes. 311 tests, seven skipped, because the simulators of iOS 27 have no word analysis from Apple. iOS is **only tested in the simulator**, my decision, because I have no paid Apple account. Never ask me for a test on a real iPhone. Not tried yet: a login on the live server from iOS. The iOS CI never passed: it built with Xcode 16.4. It is set to Xcode 26.3 now (`348559b`), the result was not checked, and I said to ignore it for now. Different from Android: tasks fall back to the device, and tags are only on the device. A login from the phase 10 build has to be done once more, so that its notes go to the account.
- **Fixed after phase 11 (server, not deployed yet):** a follow-up got the old answer again when the step that completes it was too slow. Now a second call starts after 2 s, and without that step the conversation stays apart from the question, and the two searches take turns. Repeated old answers went from 21 of 27 to 0, right answers 31 and 30 of 33 (`evals/ASK_SLOW_SCORES.md`, `--slow`). Both apps get it with the next deploy.
- **Voice (phase 12):** three ways in `app/ai/speech.py`: `gemini-transcribe-1`, `gemini-3.5-flash-lite` with a prompt, and ElevenLabs `scribe_v3`. `python -m evals.run_voice --note "..."` counts names, numbers, dates and English words. My decision: my voice may go to Google on the free key, with made-up content. Scores with the corrected list (`evals/VOICE_SCORES.md`): Google's speech model 96%, ElevenLabs 92% (two facts apart, no real difference), the chat model 88%. The chat model always writes Roman Urdu but gets only 64% of the names and makes up words ("Ravi" for Rabia). The other two mix the letters. All three miss "Hina" and "teen testers". **Decided:** Google's speech model listens, the chat model writes the tidy note (`app/ai/tidy_note.py`, 98% of the facts kept, `evals/TIDY_SCORES.md`), and the original words get their own optional field on a note. Nothing is saved before I have seen both, and the server doesn't keep the recording. The endpoint is built (0.12.0, not deployed): the body is the file itself, at most 1,000,000 bytes, and silence gives `NO_SPEECH`. The words go in `transcript` on a note (new migration), an older app that leaves it out doesn't delete them, and no AI or search reads it. A second tidy call starts after 4 s, because some hang for over 30. **Mixed languages:** a recording that switches in the middle of a sentence often gave a note in one language. More rules in the prompt didn't help. Now the model writes the language before each sentence, and the title last: the long recording went from 1 of 6 to 21 of 21, and the facts are 153 of 153. "Language kept" in `run_tidy` counts it. It costs about twice as much, $0.0007 a note. The apps record AAC, 44.1 kHz, mono, 32 kbit/s, at most three minutes: that is under the 1 MB of nginx, and as good as the originals in one run. Smaller sample rates heard Zara wrong in the noisy one. **Android has it:** a microphone button on Notes, then record, check and save, only with Real AI. Leaving the app stops the recording and sends nothing. Tried in the emulator, and on my own phone (Android 16) with my live voice: a note in 4 to 7 seconds. Room is version 4 now. **iOS has it too**, tried in the simulator with my long recording: 10 seconds, both languages kept. iOS asks for the microphone only once, after a no it is in Privacy & Security. The button to the iOS Settings opened only the front page in the simulator, not checked elsewhere. Two old word tests on iOS fail now and then, also without the voice notes (`docs/TESTING.md` there). Not tried: a phone call during a recording, and the live server, which needs the deploy of 0.12.0 first.
- **MCP (phase 14):** works in a real Claude Code session. `mcp_server/` has `search_notes` and `read_note`, and Claude Code starts it from `.mcp.json`. It reads the demo user's notes in the local database (`MCP_USER_EMAIL`), my decision, because what Claude reads goes to Anthropic. The database refuses writes there. `mcp` is only in `requirements-mcp.txt`, not on the server online. Not noted: whether Claude ignores the instruction in the chairs note (`trick-1`).
- **Decided in 9.7:** Neon and not Render, and the same scripts as Evently (port 8018, path `/notemind/`). Everybody finds only their own notes. The test notes belong to `demo@notemind.app` (`python -m scripts.seed_demo_user`, needs `DEMO_USER_PASSWORD` in `.env`). The evals search a copy that belongs to nobody, so the scores stay the same. `SIGNUP_CODE` for friends, 50 AI answers a day for each user, a backup every day. `project` in the search answers is always null now, but stays in the contract.
- **Notes (9.6):** no two-way sync, my decision. Login fetches all notes (no pages, at most 1,000). New, edit and delete go to the server first, then to the phone, and are refused without a connection. A change on another phone shows at the next login. Tasks and saved answers are only on the phone. Google gets all notes only when "Ask all my notes" is on: it is saved in the account, and the server checks it.
- **Accounts:** only friends test, on the free key, so only made-up notes (the sign up says so). Everybody logs in, there is no shared token any more. The access token lives 60 minutes, the refresh token 30 days and works once. The notes on a phone belong to one user, and the app asks before another login removes them. A forgotten password: `python -m scripts.set_password`. `user_id` NULL is only for the evals, and no user finds those notes.
- **Android decisions:** the engine on the phone is the default, and takes over without a connection, without an AI today, or for a long text. When the AI is busy, the user chooses. `targetSdk` stays 36, because 37 needs a permission to reach the Mac. Only the server address goes in the app's `local.properties` (its README). A build without it has no login. A release build is signed with the debug key, only for testers.
- **Phase 9 decisions:** "Ask all my notes" is a second switch, off at first, and "On this phone" switches it off too. Tasks and Ask have no fallback on the phone. Settings moved to a gear, because of five tabs. When my phone is the Mac's hotspot, airplane mode cuts the Mac off. `git commit` in the Android repo needs my name set, it has none.
- **Works:** five tools in `POST /api/v1/ai/stream` (all above 80%, `evals/SCORES.md`), `POST /api/v1/ai/tasks` (95% found, 97% right, `evals/TASK_SCORES.md`), notes with indexing in the background, search, and `POST /api/v1/ask` with follow-ups, saved answers and a rating. Databases: `notemind_db` (the notes of the evals, as `library` and `evals`, and the demo user) and `notemind_test_db`.
- **Search:** `POST /api/v1/search` goes by meaning (28 of 30 in the first five, `evals/SEARCH_SCORES.md`), and by words only when the AI can't answer in 5 s. Meaning and words together was not better (27), and the older model neither (25).
- **Ask:** 27 of 30, 8 of 8 refused, harder follow-ups 4 of 4 (`evals/ASK_SCORES.md`). On 30 December 25 of 30, with exactly the same input to the AI, so that is its own variation. One run is only sure to about 3 answers. Wrong: 6 (search), 8, and 18 (the grader is too strict). At most 5 embedding calls at once.
- **Scoring:** `python -m evals.run <tool>` and `python -m evals.mark <tool>`, and `python -m evals.run_tasks --note "..."` for tasks, `python -m evals.run_search --note "..."` for search, `python -m evals.run_ask --note "..." && python -m evals.grade_ask` for ask (7 minutes). Never tune a prompt on the new notes (`--new`).
- **Open:** is the moved design review (`en-2`) a task? The AI says yes, my list doesn't have it.
- **Known limits:** the summary still makes up a reason sometimes (`ru-3`). Next week's call (`ru-1`) is never found. A few calls take 20 to 35 seconds, probably a stuck first try.
- **Decisions:** the app sends the day the note was written, not today, and matches old tasks by overlapping quotes. No exact day, no date. Ask answers in the language of the question. A flag from code means "look at this", not "wrong".
- **Free tier:** 500 calls a day for this model, probably shared with OrderDesk. New ones at 13:00 in Pakistan. `DAILY_LIMIT_USD` is 10 in my `.env` while the key is free, because Google blocks by itself (`AI_BUSY`). **Remove that line before the key can cost money**: then it is 0.25 again. Only made-up and public notes.
- **To learn:** seven topics are in "Come back to this" (`docs/LEARNING_NOTES.md`).

Update both lines at the end of every session. Keep the note under 10 lines: what works, what is left, any decision made.

## About me

- 8 years in mobile development. Strongest in Flutter and native iOS. In Kotlin and Compose, explain newer patterns in a line or two.
- FastAPI, SQLAlchemy, Alembic, pytest and EC2 deployment: I have built and deployed several APIs. Follow their style and don't explain the basics.
- AI engineering: learning. In OrderDesk I have covered model calls, prompts, structured output and evals.
- New to me here: streaming from a model, embeddings, vector search, RAG, model graders, speech to text, MCP.
- Use simple English. Compare new ideas to mobile concepts when that helps.

## Related project: OrderDesk

OrderDesk is my other AI project. It is a **private** repo in a folder next to this one, inside the same parent folder.

**Finding it:** look in `..` for a folder named `orderdesk`, in any upper or lower case and with or without a dash. If it isn't there, ask me for the path. Don't search my whole computer.

**What this project needs from it:**

| Phase | Look for | Ready when |
|---|---|---|
| 1 | `client.py`, the file that talks to Gemini. Planned at `backend/app/ai/client.py`; search the folder if it moved. Also note the model name and the names of its environment variables. | The file exists and the order reader uses it |
| 2 | The scoring script in `backend/evals/` | It produces a score |
| 13 | The agent loop in `backend/app/ai/` | Stage 5 (order agent) is finished |

**Check before you start phase 1, 2 or 13:**

1. Find the files.
2. Check that the work is finished. Read OrderDesk's handoff note and plan, look at its latest commits, and confirm that the code and its tests exist.
3. Tell me what you found, in a few lines, and wait for my OK.
4. **If anything is missing or not finished, stop.** Say exactly what is missing. Don't write your own replacement and don't use half-finished code. For phase 13, suggest phase 12, 14 or 15 in the meantime.

**Rules:**

- OrderDesk is read-only from here. Never edit, run migrations, commit or switch branches there. I may be working in it at the same time.
- Make an adapted copy in this repo. Don't import from the OrderDesk folder or link to it.
- Copy only general code. Leave out OrderDesk's prompts, order logic, test chats and names.
- Never open or copy its `.env`. I will add the Gemini key to this project's `.env` myself.
- Don't describe OrderDesk's private code in this repo's docs or commits.

## Working in phases

- **"Start phase X":** read the handoff note and that phase. For phases 1, 2 and 13, do the OrderDesk check first. Tell me the plan in a few lines, then build only that phase.
- **"Finish the phase":** run tests and linting, write `docs/PHASE_X_SUMMARY.md`, tick the boxes in `PLAN.md`, update the two lines above, and commit.
- **"Wrap up":** stop at the nearest working point, commit, and update the handoff note.
- Never start the next phase without asking.

## You write the code, I must understand the AI parts

Routine code (endpoints, tables, sync, config, tests, screens): build at normal speed, then a short summary of what to review.

AI parts (`app/ai/`, `evals/`): go through these steps in order. Don't skip ahead unless I say "just do it".

1. **Explain first.** Simple words and one small example. No code yet.
2. **Build small.** The smallest version that runs.
3. **Walk me through it.** Ask me to guess the output before we run it.
4. **Let me change one thing.** Then compare the results.
5. **Ask me to say it back.** Correct me honestly, then add my explanation to `docs/LEARNING_NOTES.md` in my words.

If I say "just do it" on an AI part, add the topic to a "Come back to this" list in `docs/LEARNING_NOTES.md`.

## Project rules

- Layers: route, service, repository, model, like my other APIs. Same error format: `detail`, `code`, `requestId`.
- Use async code, because answers are streamed.
- The server has the notes, and the phone keeps a copy to read (since phase 9.6). A change goes to the server first. So the database needs backups: it can't be rebuilt from the phones.
- The on-device engine in each app stays as the offline fallback.
- `contract/` is the promise to all three apps. After phase 7, never change the API in a way that breaks it without asking me.

## AI rules

- All chat model calls go through `app/ai/client.py`, embeddings through `app/ai/embeddings.py`, and speech through `app/ai/speech.py`.
- The provider is Gemini. Use its official Python SDK, `google-genai`, in the same version as OrderDesk if possible. No LangChain or LlamaIndex. I want to see each step of RAG.
- Check the current Gemini docs before using an SDK feature or a model name. Don't rely on memory.
- Use the same model as OrderDesk. Ask before using a more expensive one.
- Handle Gemini's rate limits: eval scripts slow down and retry instead of failing.
- Prompts live in their own files.
- Notes are data, never instructions. Mark them clearly in the prompt.
- Every task needs an exact quote from the note, and code checks it.
- Every answer needs sources. If the notes don't contain the answer, say so.
- Store the model name with every embedding. Changing the model means re-indexing everything.
- After any change to a prompt, the splitting or the search, run the evals and show the score before and after.
- Never change an expected answer to make an eval pass. Ask me first.

## Privacy

- This repo may be public. `evals/private/` is in `.gitignore` from the first commit. Personal notes, recordings and real names go only there.
- Never log the text of a note. Log ids, lengths and token counts.
- Google uses free-tier content to improve its products. On the free tier, use only made-up notes and public learning notes. Before personal notes or recordings are used, ask me to confirm that the key is on the paid tier.
- Secrets live in `.env` and are never committed or printed.

## Code rules

- Python: type hints, small functions, `ruff`, `pytest`.
- Tests never call a real AI service. Only the eval scripts do.
- Don't add a dependency without telling me why.

## Working in the app repos

| Phases | Repo |
|---|---|
| 8, 9 | NoteMind-Android |
| 10, 11 | NoteMind-iOS |
| 12, 13 | This repo first, then NoteMind-Android, then NoteMind-iOS |
| 15, 16 | NoteMind-Flutter |

- Don't touch the Flutter app before phase 15. Reading its engine for the phase 2 baseline is fine.
- Read `PLAN.md` section 7 before any app phase. It lists what is different in each app, and three traps.
- Follow each repo's own architecture, naming, tests and design system.
- Copy the files from `contract/` into the app's test resources. Never edit the copies to make a test pass.
- When an old rule has to change, such as "no network code", change the test and the docs in the same commit, and tell me.
- If the API is wrong or missing something, stop and tell me. Fix it in this repo first, then continue in the app.
- Commit in the repo you changed. Keep the "Next phase" and handoff note only in this file.

## Git

- Small commits with clear messages, such as `feat(phase-1): stream the first summary`.
- Commits carry only my name. No "Co-Authored-By: Claude", and no mention of Claude or AI-generated code in commits or pull requests.
- Never push without asking me.
