# Phase 12 summary: voice notes

**Finished:** 31 December 2026. The server is version 0.12.0. The apps are in NoteMind-Android (`da90033`, `5991740`) and NoteMind-iOS (`dca4c88`). The server online still runs an older version without voice notes.

## Goal

I talk for up to three minutes, in Urdu, English or both, and get a tidy note. The names, numbers and dates in it have to be right.

## What was built

- **A comparison** of three ways to turn speech into text, on ten recordings of my own voice with made-up content. Code counts the names, numbers, dates and English words.
- **`POST /api/v1/voice`.** The body is the recording itself, at most 1 MB. The answer has a title, the note and the original words. Silence gives `NO_SPEECH`. The server doesn't keep the recording.
- **`transcript` on a note,** optional, for the original words. An older app that doesn't know it can't delete them by accident. No AI and no search reads them.
- **A microphone button in both apps:** record, check the note next to "What you said", then save. Only with the real AI. A recording that couldn't be sent stays until the screen is left.

## Which service, and why

| | Names | Numbers | Dates | English words | All |
|---|---|---|---|---|---|
| **`gemini-transcribe-1`** | 93% | 95% | 100% | 100% | **96%** |
| ElevenLabs `scribe_v3` | 83% | 92% | 100% | 100% | 92% |
| `gemini-3.5-flash-lite` (the chat model) | 64% | 95% | 96% | 100% | 88% |

**Google's speech model listens, and the chat model writes the note.** Google and ElevenLabs are only two facts apart in each run, so that is no real difference. I chose Google, whose key and SDK are already in the project. The chat model alone was worse with names, and made some up ("Ravi" for Rabia).

The tidy note kept 153 of 153 facts, and the mix of languages in 18 of 18. All runs are in `evals/VOICE_SCORES.md` and `evals/TIDY_SCORES.md`.

## Learned

- **Two models, two jobs.** The speech model is good at hearing, the chat model at writing.
- **More rules didn't keep the languages, a different answer format did.** A mixed recording often became a note in one language. Now the model names the language before each sentence, and writes the title last. The long recording went from 1 of 6 right to 21 of 21. It costs about twice as much, $0.0007 a note.
- **My list was wrong too.** The first scores were 82% and 79%. Part of that was the list of expected facts, which I corrected.
- **A smaller file can cost a name.** With a lower sample rate the AI heard Zara wrong in the noisy recording. So the apps record 44.1 kHz with a small bit rate, and three minutes stay under 1 MB.
- **Ask twice.** Some calls hang for over 30 seconds, and some break off. A second call starts after 4 seconds, and a broken one is asked again.
- **The microphone question is different.** Android can ask again after a no. iOS asks only once, so the app has to say where the switch is.

## Checked

- **Tests:** 614 on the server, 145 on Android and 60 more on my phone (Android 16), 311 on iOS (seven skipped). None of them calls a real AI. On iOS three full runs passed before the commit, but the last one, at the end of the phase, failed with the two word tests below.
- **Android, on my phone:** my long recording gave a note in 7 seconds, and my own live voice (about 50 seconds) in 4.
- **iOS, in the simulator:** the long recording gave a note in 10 seconds, with one broken call that was asked again.
- **In both apps:** the microphone refused, the app left while recording, no server, and turning the phone.
- **Between the apps:** a voice note from Android shows on iOS with the original words.

## Not checked

- **The live server.** It needs 0.12.0 with its new migration first.
- **A phone call during a recording.** The iOS app has code that stops and keeps the recording, tested only with a stand-in for the microphone. On Android nothing special was built.
- **The button to the iOS Settings.** In the simulator it opened only the front page. The message says where the switch is.
- **The update of the Android database with my real notes.** Only a test did it.

## Known limits

- All three services miss "Hina", and "teen testers" becomes "protesters". So the app asks to check before saving.
- Urdu sometimes comes out in English in the note. The original words are below it.
- Two old word tests on iOS fail in some full runs, also in the code from before this phase (`docs/TESTING.md` in that repo). The likely cause is Apple's word analysis in the simulator, not proven.
- The free tier: Google may use the recordings, so only made-up content. Both apps say so.
