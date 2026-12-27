# Phase 8 summary: the real AI in the Android app

**Finished:** 27 December 2026. The code is in NoteMind-Android, commits `cbf61c6` and `1c4fddc`.

## Goal

The five tools of the Android app get their answers from this server, piece by piece. Without a connection the app must still answer.

## What was built

- **`RemoteAiService`** reads the stream with OkHttp. It adds the pieces up, because the app expects the whole text so far. Only `done` is a good end.
- **`SwitchingAiRepository`** picks who answers, by a new choice in Settings. The engine on the phone is the default, so nothing is sent before the user chooses the real AI.
- **On the screen:** who answered and why, a Stop button, and after an error Retry or "Answer on this phone".
- **The server address and the token** are in `local.properties`, and only debug builds have them. Only debug builds may use plain `http`.
- **The promises:** README, SECURITY and the AI docs of the app now say what is sent, when, and how to switch it off.

| What happens | Who answers |
|---|---|
| No connection, no AI today, or the text is too long | The phone, and the label says why |
| The AI is busy, or the answer breaks | Nobody: the user chooses |
| Something broke after the first words | Never the phone by itself, because that would mix two answers |

## Also changed

- **The libraries of the app** (Kotlin 2.4, Compose, Gradle 9.6). They needed `compileSdk` 37 and Hilt 2.60.1.
- **`targetSdk` stays 36.** With 37, Android 17 asks the user before an app may reach a computer on the same Wi-Fi.
- **New libraries:** OkHttp and its test server, and kotlinx.serialization.

## Checked

- 51 unit tests, 22 of them new, and 23 tests on the emulator. The contract files are played one byte at a time. Two mistakes were made on purpose, not closing the connection and not adding up, and the tests noticed both.
- **On my phone:** all five tools with the real AI, usually in 1 to 3 seconds. Stop during a real answer: the server stopped the AI after 0.6 seconds. With the server off, and in airplane mode, the phone answered.
- **On the emulator, with a slow pretend server:** a connection that breaks half-way keeps the text and offers both ways out.
- No text of a note was in the log of the server or of the app.

## Known limits

- A saved answer doesn't remember which engine gave it. That needs a change of the database, which comes in phase 9.
- Only the text of a note is sent, not its title. So the AI doesn't know something that is only in the title.
- The address of the Mac can change with the Wi-Fi. Then `local.properties` needs the new one, and the app has to be built again.
- A release build only has the engine on the phone, until the server is online with https.
- The real AI is on the free tier, so only made-up notes.
