# Phase 10 summary: the real AI in the iOS app

**Finished:** 29 December 2026. The code is in NoteMind-iOS, commits `eed2c80` and `7d30eda`.

## Goal

Summary, tasks and questions in the iOS app get their answers from this server, piece by piece. Without a connection the app must still answer.

## What was built

- **Streams that can fail.** `AIService` returned an `AsyncStream`, which has no errors. Now it is an `AsyncThrowingStream`, and each piece says who gave it.
- **Login.** Sign up, log in and log out, with the tokens in the Keychain. All requests share one refresh, because a refresh token works only once. This was planned for phase 11, but the server answers nothing without a login.
- **The real AI** with `URLSession` and no library. Only `done` is a good end.
- **Who answers** is a choice in Settings. The engine on the device is the default, so nothing of a note is sent before the user chooses the real AI.
- **On the screen:** who answered and why, a Stop button, and after an error "Try again" or "Answer on this device".
- **The server address** is in `Config/Local.xcconfig`, which git ignores. Without it the app has no login and works as before.
- **The promises:** README, SECURITY and the AI docs of the app said "no network code". Now they say what is sent, when and where to.

| What happens | Who answers |
|---|---|
| No connection, no AI today, or the text is too long | The device, and the answer says why |
| The AI is busy, or the answer breaks | Nobody: the user chooses |
| Something broke after the first words | Never the device by itself, because that would mix two answers |

## Decisions

| Question | Choice |
|---|---|
| Where is iOS tested? | Only in the simulator, because I have no paid Apple account |
| Where are the notes? | On the device until phase 11, also after a log out or another login |
| What if the server ends the login? | The login screen comes in front, and the app behind it stays as it was |
| Ticked tasks (trap 2)? | The real AI never removes a ticked task. Matching by the quote comes in phase 11 |

## Learned

- **Cancelled looks like finished.** When a task is cancelled, its `for try await` loop just ends, without an error. So half a summary would be saved as a whole one. `Task.checkCancellation()` before saving prevents that.
- **`bytes.lines` splits too often.** It also cuts at U+2028, which can stand inside an answer. The app has its own line reader.
- **iOS keeps the Keychain** when an app is removed. After a new installation the old tokens are thrown away.

## Checked

- **Tests:** 248 in the app, 53 of them new. 241 pass and 7 are skipped (see below). The contract files are played in pieces, down to one byte at a time. 501 tests pass on the server.
- **In the simulator (iOS 27.3), with a server on the Mac:** sign up, login, login after a restart, a summary in 4 seconds, tasks in 1 second, and a correct answer in Roman Urdu. Stop also stopped the AI on the server.
- **With the server off,** the device answered and said why.
- **With a pretend server:** an answer that broke in the middle was shown but not saved. When the login ended, the login screen came up behind the open Ask sheet. That was a real mistake, and it is fixed.
- **The update from version 1.0:** a note written with the old app was still there.

## Not checked

- **A real iPhone.** The signing, the Keychain on a device and mobile data are never tried.
- **Airplane mode.** The simulator has none. Switching the server off is the closest test.
- **A login on the live server from iOS.** The release build has the right address, and the server answers there. But the login was only tried with the server on the Mac.

## Known limits

- **The simulators of iOS 27 have no word analysis from Apple.** Seven tests of the engine on the device need it and are skipped there. They failed before this phase too, and their expected results didn't change. In these simulators that engine also finds fewer tasks.
- Another person who logs in on the same phone sees the same notes, until phase 11.
- A saved answer remembers which engine gave it, but not why the device answered.
- The real AI is on the free tier, so only made-up notes.
