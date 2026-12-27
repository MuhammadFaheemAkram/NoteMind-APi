# Phase 9 summary: tasks, sync and Ask my notes on Android

**Finished:** 27 December 2026, except two points that need a push and a paid key (see "Still open"). The code is in NoteMind-Android, commits `56e443e`, `4c43b45`, `7548e51` and `930e040`.

## Goal

Everything that the server can do now has a place in the Android app: find tasks and keep them, a copy of the notes on the server, and one question to all notes.

## What was built

- **Find tasks:** suggestions with a date and the words of the note. The user ticks the ones to keep. A Tasks tab shows them by note.
- **The copy on the server** (`ServerNotesCopyRepository`): one-way sync at the start, after every change, and again after an error. The phone sends ids and times, the server says what it needs. Nothing comes back, so there are no conflicts.
- **Ask my notes:** the answer streams in, with only the notes that it points to. Follow-ups, Stop, Try again, and thumbs. A tap on a source opens the note.
- **Room version 3:** a `tasks` table, and a saved answer remembers which engine gave it.
- **`NoteMindApi`:** the one class that talks to the server, also for the five tools of phase 8.
- **The promises:** README, SECURITY and the other docs of the app say what is sent now, and how to delete it.

## Decisions

| Question | Choice |
|---|---|
| When are all notes sent? | Only with a second switch, off at first. "On this phone" switches it off too |
| How is a delete never forgotten? | The random id of the phone stays until the server has confirmed it, also after "Clear all data" |
| Can a round of sync be cancelled? | No. An upload could arrive after the delete that follows it |
| When are two tasks the same? | When their quotes overlap in the note. The AI words a title differently every time |
| Does the phone take over? | Not for tasks and Ask. It knows no dates and can't search by meaning, so the app says that |
| Six tabs? | Too many. Settings moved to a gear on the Notes screen |

## Checked

- 91 unit tests, 40 of them new, and 40 tests on the emulator, with the migration from version 2 to 3. Two mistakes were made on purpose, forgetting the id before the delete and uploads of 51 notes, and the tests noticed both.
- **On my phone, with the real AI and made-up notes:** the update from the old app, Roman Urdu, a slow network, a connection lost during an answer, the app in the background, closed and reopened, a note of 12,500 characters, dark mode and large text. The connection went through the USB cable, because the phone and the Mac were not on the same network. The hotspot worked in phase 8.
- **On the emulator:** switched off without a connection, closed, and opened again: the copy was gone after 2 seconds. A note of 19,550 characters was copied.
- No text of a note and no token was in the log of the server or of the phone.

Seeing it on a screen found what the tests didn't: a new answer grew below the edge of the screen, five tab names broke in large text, the clock was black on black in dark mode, and every screen had a double gap at the top. The last two were older than this phase. All four are fixed.

## Still open

- **CI** has not run, because nothing is pushed. The same checks pass on the Mac.
- **A few days with my own notes.** That needs the paid tier of Gemini first.

## Known limits

- Removing the app while the copy is on leaves the copy on the server. Switch it off first.
- The copy is only updated and deleted while the app runs.
- A new note can be asked about after some seconds, when the server has prepared it. The app doesn't show that moment.
- When a task is found again after its words in the note were changed, it can be suggested a second time.
- A conversation is gone when the app is closed. The server keeps the questions and answers until the copy is deleted.
- With a very long note, Gemini failed in 2 of 3 calls once. The app then offers "Try again".
