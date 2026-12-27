# Phase 9.5 summary: accounts

**Finished:** 28 December 2026, except the check on my phone (see "Still open"). The server is in this repo, commit `50ee11e`. The app is in NoteMind-Android, commit `830dec5`.

## Goal

Some friends will test the app. So everybody gets an account, and sees only their own things. The one shared `ACCESS_TOKEN` is gone.

## What was built

**On the server:**

- **Accounts:** sign up, log in, refresh, log out, who am I, and delete my account with everything in it.
- **Tokens:** an access token for 60 minutes, and a refresh token for 30 days that works once.
- **Notes and questions belong to a user.** The library and the notes for the evals belong to nobody (`user_id` is NULL).
- **A limit for guessing passwords:** 5 tries a minute for each email, 20 for each address.
- **`scripts/set_password.py`** for a friend who forgot the password.
- **The promise:** new requests, answers and errors in `contract/`, and a section in the guide.

**In the Android app:**

- **Sign up and log in screens.** The sign up says to write only made-up notes, because of the free plan of Gemini.
- **`LoginStore`:** who is logged in. The tokens are encrypted with a key from the Android Keystore.
- **`NoteMindApi`** gets new tokens by itself after a 401, and sends the request once more.
- **Settings:** who is logged in, log out, and delete my account.
- **A release build** can have the address of the server now, but only with `https`.

## Decisions

| Question | Choice |
|---|---|
| How is a release build let in? | With a login. The app has no secret inside any more |
| A refresh token comes back a second time? | That login ends, because it could be a copy in the hands of a thief |
| What ends a login in the app? | Only a 401 from our server. No connection or a hotel Wi-Fi page doesn't |
| Two requests fail together? | They share one refresh, because a refresh token works once |
| A login ends while a note is being written? | The open screen is kept, and comes back after the next login |
| Whose notes are on the phone? | Those of one user, also after a log out. When another email logs in, the app asks before it removes them |
| Can a copy go on in the account of the next user? | No. Every request of the copy names its user |
| A build without a server? | Has no login, and works on the phone only |

Three new libraries: `pwdlib` (password hashes), `PyJWT` (access tokens) and `email-validator`.

## Checked

- **Tests:** 486 on the server, 120 unit tests in the app and 49 on the emulator. Three mistakes were made on purpose on the server: search without the user, two refreshes without a lock, and rating the answer of somebody else. The tests noticed all three.
- **The migration** ran up, down and up on a copy, and then on my database after a backup. The 158 library notes and the 16 notes for the evals are still there.
- **On the emulator, with the real AI and two accounts:** the second user got nothing of the first one's notes, answers and tasks. Also tried: opening without a connection, an old access token, a login that ended with an unsaved note open, a wrong password, and deleting both accounts. Nothing was left on the server or the phone.
- **With my own `.env`:** the server starts, and sign up, refresh and delete work.

The evals did not run again. The prompts are the same, and the search only got a filter for the user.

## Still open

- **The check on my phone.** It has notes from before the accounts. The first login should take them over. A unit test covers this, but it was not tried on a real phone.
- **CI** fails on GitHub since phase 9. The cause is unknown, and it is ignored for now.
- **Should friends search my learning notes?** Ask my notes looks in the library for every user. To decide before phase 9.7.

## Known limits

- **The notes are not safe on the server yet.** They come back to a new phone only after phase 9.6.
- When another user logs in, the copy of the first one stays in that account. It goes when the account is deleted.
- When the connection breaks exactly during a refresh, the user has to log in again. The notes stay.
- When Gemini takes longer than 5 seconds, the search goes by words and finds less. Once the app said "The notes do not say it", although a note had the answer. The second try was right.
- No screen to change the password, and no email for a forgotten one.
- Everybody can sign up who has the address. An invitation code and a limit of AI calls for each user come in phase 9.7.
