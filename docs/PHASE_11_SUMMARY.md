# Phase 11 summary: tasks, notes in the account and Ask my notes on iOS

**Finished:** 30 December 2026. The code is in NoteMind-iOS, commits `e101f35` and `269fa33`. Nothing changed on the server.

This was the finish line of the plan: the real AI works in both native apps. iOS is tested in the simulator only, because I have no paid Apple account.

## Goal

The iOS app gets what the Android app got in phases 9 and 9.6, and the same note gives equally good results in both.

## What was built

- **Tasks with dates.** The real AI gives each task an exact quote and, if there is one, a day. The Tasks tab shows it. "Friday" counts from the day the note was written.
- **Ticked tasks stay ticked (trap 2).** Two tasks with overlapping quotes are the same task, also in other words.
- **Notes in the account,** with the rules of phase 9.6: a login fetches all notes, a change goes to the server first, and there is no two-way sync.
- **Ask my notes,** a fourth tab: sources, follow-ups, Stop, "Try again" and thumbs. Off until it is switched on in Settings.
- **Delete the account** in Settings, with the password. **Another login** asks before it removes the notes of the user before.
- **The promises:** README, SECURITY and the AI docs of the app say what is sent now, when and where to.

## Different from Android

| | iOS | Android |
|---|---|---|
| Extract Tasks without a connection | The engine on the device finds simple tasks, without dates, and says so | An error, try again later |
| Tags | Only on the device. The server has no place for them | Has none |

iOS had both before there was a server, and taking them away would make the app worse.

## Learned

- **The same id can look different.** iOS writes a UUID in capital letters, Android in small ones, and the server compares text. So the app keeps the id of the server as it came. Otherwise one note becomes two.
- **An old login needs a new start.** The phase 10 build had a login but never uploaded a note. The app treats such a login as ended, so the next one uploads the notes.
- **A very tall text is not drawn.** iOS showed a note of 100,000 characters as an empty screen. Now the text is shown in pieces. This mistake was there since version 1.0.

## Checked

- **Tests:** 293 in the app. 286 pass and 7 are skipped, because the simulators of iOS 27 have no word analysis from Apple. New ones cover a store from an old version, extracting twice with other words, changes without a network, and the states of Ask. 501 tests pass on the server.
- **In the simulator, with a server on the Mac and the real AI:** the update from the phase 10 build, a slow network, a connection cut in the middle of an answer, the app in the background, the app closed and opened again, the server switched off, a very long note, Roman Urdu, dark mode with very large text, and the labels.
- **Same results as Android:** both apps send the same request for the same note.
- **Two old tests changed on purpose.** A failed delete in the list shows a message and keeps the list, it was an error screen before. A chat test failed once because of timing, and now allows one more piece of text after the stop.

## Not checked

- **CI on GitHub.** The commits are not pushed yet. The plan asks for a green CI, so look at it after the push.
- **A login on the live server from iOS.** Only the server on the Mac was used.
- **A real iPhone,** and so also VoiceOver and airplane mode.

## Known limits

- **Fixed on 30 December, after this phase:** a follow-up could get the old answer again. The server first asks the AI to complete the question. When that takes over 5 seconds, it puts the old and the new question together, and the AI may answer the old one. The step was too slow for 5 of 8 questions on 29 December. It is on the server, so both apps have it until the next deploy. The scores of the fix are in `evals/ASK_SLOW_SCORES.md`.
- The AI missed one task in one of five runs of the same note. That fits its score (95% found).
- A change on another phone shows at the next login.
- The real AI is on the free tier, so only made-up notes.
