# Phase 9.6 summary: notes saved in the account

**Finished:** 28 December 2026, except the check on my phone (see "Still open"). The server is in this repo, commits `934804b` and `005d104`. The app is in NoteMind-Android, commits `370c473` and `572bac6`.

## Goal

A new phone gets all notes back after a login. Until now the notes were only safe on one phone, and the server had a copy that could be thrown away. Now it is the other way round: the server has the notes, and the phone keeps a copy to read.

It is simple on purpose: **no two-way sync**.

## How it works

| Action | With a connection | Without a connection |
|---|---|---|
| Log in | Fetches all notes and saves them on the phone | Not possible |
| Read notes | From the phone | From the phone |
| New, edit, delete | The server first, then the phone | Refused. The text that was typed stays on the screen |

## What was built

**On the server:**

- **Four endpoints:** get all notes, save one, delete one, delete all.
- **`PUT /me/ask-my-notes`:** the user decides if Google may get all notes. The choice is saved in the account, and the server checks it before it indexes or searches.
- **Removed:** `POST /notes/sync`, `PUT /notes` for many notes, and the `device_id` in `/ask`, `/search` and `DELETE /notes`. No app used them any more. The files for them are gone from `contract/` too.

**In the Android app:**

- **`ServerFirstNotesRepository`:** the only way to change a note. The phone changes only when the server said yes.
- **The first login** takes the notes that are already on the phone into the account.
- **"Ask all my notes"** in Settings replaces "Copy my notes". It is off at first.
- **"Clear all data"** deletes the notes in the account too, and says so.

## Decisions

| Question | Choice |
|---|---|
| Pages for the notes? | No. 1,000 notes of 400 words are 2.4 MB and take the server 14 ms. An account can have at most 1,000 |
| The fetch after a login fails? | Then there is no login. Better than an empty app that looks as if the notes are lost |
| The answer to a save gets lost? | The app makes the id of a note, so saving again makes no second one |
| Does saving a note send it to Google? | No. Only after "Ask all my notes" is switched on |
| "Ask all my notes" goes off? | The notes stay. The prepared pieces and the saved questions are deleted |
| An old app sends a `device_id` with `DELETE /notes`? | Refused with a 422. It means only its own copy, and without the check it would delete the whole account |

An old rule changed: "the phone is the source of truth" is now "the server has the notes". It is changed in `CLAUDE.md`, in `PLAN.md` and in the documents of the app.

## Checked

- **Tests:** 485 on the server, 125 unit tests in the app and 49 on the emulator. The 49 ran before the old endpoints were removed. After that only a test and the contract files changed in the app.
- **The migration** ran on my database after a backup. The 158 library notes and the 16 notes for the evals are still there.
- **On the emulator, with the real AI:** the app was removed and installed again, and after the login all notes were back. Also tried: new, edit, delete and clear without a connection, a login with the server stopped, a second user on the same phone, a question with a source from my own notes, and deleting the account.

The evals did not run again. The prompts, the splitting and the order of the search are the same.

## Still open

- **The check on my phone.** It has notes from before the accounts, and the first login should take them into the account. This works on the emulator, but was not tried on a real phone.
- **Should friends search my learning notes?** To decide before phase 9.7.
- **CI** fails on GitHub since phase 9, and is ignored for now.

## Known limits

- **The database needs backups now.** It can't be rebuilt from the phones. This is a step of phase 9.7.
- A change on another phone is seen at the next login. When a note is changed on two phones, the last one wins.
- Tasks and saved AI answers are only on the phone. They are gone when the app is removed.
