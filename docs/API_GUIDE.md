# API guide

Everything an app needs to use the NoteMind API. Every answer below is a file from [`contract/`](../contract/README.md), so it is what the server really sends. The examples run from the root of this repo.

## The basics

- **Address:** `http://127.0.0.1:8018` on your own computer. The Android emulator reaches it at `http://10.0.2.2:8018`. A real phone on the same Wi-Fi uses the address of the computer: [the README](../README.md#build-an-app-with-it) says how. There is no server on the internet yet, so make the address a setting of the app. This is plain `http`, which both platforms block: allow it for this address in debug builds only.
- **Token:** every request needs `Authorization: Bearer <access_token>` from a login, except `/auth/...` and `GET /health`. See [Accounts](#accounts).
- **`device_id`:** only for an app that keeps [its own copy](#the-older-way-a-copy-from-each-phone) on the server. An app that saves its notes in the account leaves it out everywhere.
- **`local_id`:** the id of a note in the app: 1 to 64 letters, digits, `.`, `_` or `-`.
- **Times** have a time zone: `2027-03-03T10:15:00Z`. **Dates** are `2027-03-03`.
- **The engine on the phone** is the simple one that each app already has for the five tools. Use it without a connection or without an AI. Everything else here needs the server.
- **Unknown fields and events:** ignore them. New ones can come later.
- **The server has the notes.** The phone keeps a copy, so that they can be read without a connection.

```bash
export SERVER=http://127.0.0.1:8018
export ACCESS_TOKEN=...   # from a login
```

## Accounts

Everybody needs an account, and everything on the server belongs to one user. Sign up, log in and refresh all give the same answer:

| Field | What the app does |
|---|---|
| `access_token` | Send it with every request. It works for 60 minutes (`expires_in`) |
| `refresh_token` | Keep it safe: Android Keystore or iOS Keychain. It works for 30 days (`refresh_expires_in`), and **only once** |
| `user` | Show who is logged in |

**When a request gives 401:** refresh, save **both** new tokens, and send the request again, one time. When the refresh gives 401 too, the login has ended: show the log in screen, and keep the notes on the phone. Any other failure of the refresh, such as no connection, is not the end of the login.

**Only one refresh at a time.** When two requests get a 401 together, the second one waits for the new token of the first. A refresh token that comes back a second time looks like a copy in the hands of a thief, so the server ends that login.

### `POST /api/v1/auth/register`

```bash
curl $SERVER/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d @contract/requests/register.json
```

```json
{
  "name": "Sara Ahmed",
  "email": "sara.ahmed@example.com",
  "password": "kitabein aur chai"
}
```

```json
{
  "access_token": "THE-ACCESS-TOKEN",
  "expires_in": 3600,
  "refresh_token": "THE-REFRESH-TOKEN",
  "refresh_expires_in": 2592000,
  "user": {
    "id": "3c1d5a52-8f0e-4b7e-9a57-0d6f2b1c4e88",
    "name": "Sara Ahmed",
    "email": "sara.ahmed@example.com",
    "ask_my_notes": false
  }
}
```

The status is 201. A name has 1 to 50 characters, a password 8 to 128. An email works once: a second time gives 409 with `EMAIL_TAKEN`.

### `POST /api/v1/auth/login`

```bash
curl $SERVER/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d @contract/requests/login.json
```

```json
{
  "email": "sara.ahmed@example.com",
  "password": "kitabein aur chai"
}
```

The answer is the same as for a sign up, with status 200. A 401 means that the email or the password is wrong. It doesn't say which one.

### `POST /api/v1/auth/refresh`

```bash
curl $SERVER/api/v1/auth/refresh \
  -H "Content-Type: application/json" \
  -d @contract/requests/refresh.json
```

```json
{
  "refresh_token": "THE-REFRESH-TOKEN"
}
```

The answer has the same shape again, with two new tokens.

### `POST /api/v1/auth/logout`

Ends the login on this phone only. The answer is 204, also for an unknown token.

```bash
curl $SERVER/api/v1/auth/logout \
  -H "Content-Type: application/json" \
  -d @contract/requests/refresh.json
```

### `GET /api/v1/me`

```bash
curl $SERVER/api/v1/me -H "Authorization: Bearer $ACCESS_TOKEN"
```

```json
{
  "id": "3c1d5a52-8f0e-4b7e-9a57-0d6f2b1c4e88",
  "name": "Sara Ahmed",
  "email": "sara.ahmed@example.com",
  "ask_my_notes": false
}
```

### `PUT /api/v1/me/ask-my-notes`

Off for a new account. Switch it on only when the user has said yes: from then on, Google's AI gets **all** notes of the account and every change, to prepare them for `/ask` and `/search`. Without it, those two find no notes of the user.

```bash
curl -X PUT $SERVER/api/v1/me/ask-my-notes \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d @contract/requests/ask_my_notes.json
```

```json
{
  "on": true
}
```

```json
{
  "id": "3c1d5a52-8f0e-4b7e-9a57-0d6f2b1c4e88",
  "name": "Sara Ahmed",
  "email": "sara.ahmed@example.com",
  "ask_my_notes": true
}
```

Switching it off deletes what was prepared and all saved answers. The notes stay.

### `POST /api/v1/me/delete`

Deletes the account and everything in it, at once and for ever. It needs the password again, so that nobody can do it who only finds the phone unlocked. The answer is 204.

```bash
curl $SERVER/api/v1/me/delete \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d @contract/requests/delete_account.json
```

```json
{
  "password": "not the right one"
}
```

A wrong password gives 422 with `WRONG_PASSWORD`, and not 401, because the login is still good.

**A forgotten password:** there is no email service, so the app can't send a new one. The owner of the server can set one with `scripts/set_password.py`.

## Reading a stream

`POST /api/v1/ai/stream` and `POST /api/v1/ask` answer piece by piece. Each event is one line that starts with `data: `, then JSON, then an empty line.

| Event | Meaning | What the app does |
|---|---|---|
| `{"sources": [...]}` | Only `/ask`, and always first | Keep them for the links under the answer |
| `{"delta": "..."}` | The next piece of text | **Add it** to the text so far |
| `{"done": true}` | Finished. From `/ask` also with an `id` | Save the answer |
| `{"error": "AI_BUSY"}` | It failed, and the stream ends | Keep the text, offer "Try again", don't save |

- **A stream that ends without `done` or `error` is broken.** Treat it like an error.
- **The status is 200 also when the AI fails later.** Only the last event tells.
- **Stop:** close the connection. The server then stops the AI too, and it costs nothing more.
- **Bytes:** a network can cut anywhere, also inside a letter. Collect bytes until a line is complete, and decode after that.
- **Waiting:** the first piece usually needs 1 to 3 seconds, and sometimes 20 or more. Give up after 60 seconds of silence.

## One note

### `POST /api/v1/ai/stream`

One tool on the text of one note. Nothing is saved on the server.

```bash
curl -N $SERVER/api/v1/ai/stream \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d @contract/requests/summary.json
```

```json
{
  "tool": "summary",
  "content": "Login ke liye OTP use karenge, password (پاس ورڈ) nahi. Friday tak API ready karni hai. Logo Bilal se lena hai.",
  "max_points": 3
}
```

```text
data: {"delta": "Login ke liye OTP use hoga, password (پاس ورڈ) nahi"}

data: {"delta": ".\nAPI Fri"}

data: {"delta": "day tak ready."}

data: {"done": true}
```

| `tool` | Gives | Also send |
|---|---|---|
| `summary` | Short points, one on each line | `max_points`, 1 to 10. Without it, at most 3 |
| `key_points` | The main points, one on each line | `max_points`, 1 to 10. Without it, at most 5 |
| `action_items` | One thing to do on each line | |
| `improve_writing` | The same note, cleaned up | |
| `ask` | A short answer from this note | `question` |

Lines come without bullets, so add your own. When there is nothing to do, `action_items` gives only `done`.

### `POST /api/v1/ai/tasks`

The things to do in one note, with dates. They come all at once and are only suggestions: save one when the user accepts it. `written_on` is the day the note was written, as the phone shows it. "Kal" counts from there.

```bash
curl $SERVER/api/v1/ai/tasks \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d @contract/requests/tasks.json
```

```json
{
  "content": "Login ke liye OTP use karenge, password (پاس ورڈ) nahi. Friday tak API ready karni hai. Logo Bilal se lena hai.",
  "written_on": "2027-03-03"
}
```

```json
{
  "tasks": [
    {
      "title": "API ready karni hai",
      "quote": "Friday tak API ready karni hai",
      "due_text": "Friday tak",
      "due_date": "2027-03-05"
    },
    {
      "title": "Bilal se logo lena",
      "quote": "Logo Bilal se lena hai",
      "due_text": null,
      "due_date": null
    }
  ]
}
```

- **`quote`** is really in the note. When you look for tasks again, two quotes that overlap in the note are the same task. Don't compare titles: the AI words them differently every time.
- **`due_text`** has the words of the note. **`due_date`** is only there when they mean one exact day.

## The notes in the account

The server has the notes, and every phone of the user sees the same ones. No two-way sync is needed:

1. **After a login:** fetch all notes and save them on the phone. Open the app only when that worked.
2. **New, edit, delete:** first the server, and when it says yes, the phone.
3. **Without a connection:** the notes can be read. Refuse the other three, and keep the text that was typed on the screen.

A change on another phone is seen after the next fetch. When a note is changed on two phones, the last one wins.

### `GET /api/v1/notes`

```bash
curl $SERVER/api/v1/notes -H "Authorization: Bearer $ACCESS_TOKEN"
```

```json
{
  "notes": [
    {
      "title": "Client call",
      "content": "Login ke liye OTP use karenge, password (پاس ورڈ) nahi. Friday tak API ready karni hai. Logo Bilal se lena hai.",
      "created_at": "2027-03-03T10:00:00Z",
      "updated_at": "2027-03-03T10:15:00Z",
      "local_id": "7f3a"
    }
  ]
}
```

All of them, the newest first. There are no pages, because an account has at most 1,000 notes.

### `PUT /api/v1/notes/{local_id}`

Saves a new note, or replaces one. The answer is 204, without a body. The app makes the id, so when the answer gets lost, sending it again makes no second note.

```bash
curl -X PUT $SERVER/api/v1/notes/7f3a \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d @contract/requests/save_note.json
```

```json
{
  "title": "Client call",
  "content": "Login ke liye OTP use karenge, password (پاس ورڈ) nahi. Friday tak API ready karni hai. Logo Bilal se lena hai.",
  "created_at": "2027-03-03T10:00:00Z",
  "updated_at": "2027-03-03T10:15:00Z"
}
```

`title` and `content` can be empty (`""`), but not null and not left out. A new note in a full account gives 409 with `TOO_MANY_NOTES`.

### `DELETE /api/v1/notes/{local_id}`

Deletes a note, and the saved answers about it. The answer is 204, also when the note is already gone.

```bash
curl -X DELETE $SERVER/api/v1/notes/7f3a -H "Authorization: Bearer $ACCESS_TOKEN"
```

### `DELETE /api/v1/notes`

Deletes **all** notes in the account, and all saved answers. It can't be undone. The answer is 204, without a body.

```bash
curl -X DELETE $SERVER/api/v1/notes -H "Authorization: Bearer $ACCESS_TOKEN"
```

With `?device_id=...` it only deletes the copy of that phone, and not the notes in the account.

## The older way: a copy from each phone

For an app that keeps its own notes and only wants to ask questions about them. **A new app doesn't need this.** The copy is not part of the account's notes, and always prepared for questions.


`/ask` and `/search` only know notes that were sent. Do this when the app opens and after a change:

1. `POST /api/v1/notes/sync` with the id and time of **all** notes.
2. `PUT /api/v1/notes` with the notes that came back in `needed`, at most 50 at a time.

When it breaks half-way, just start again. Neither step needs the AI, so they also work when its limit is reached. The server prepares new notes for the search in the background: that usually takes some seconds, or until the AI is back.

### `POST /api/v1/notes/sync`

```bash
curl $SERVER/api/v1/notes/sync \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d @contract/requests/sync.json
```

```json
{
  "device_id": "11111111-2222-4333-8444-555555555555",
  "notes": [
    {
      "local_id": "7f3a",
      "updated_at": "2027-03-03T10:15:00Z"
    },
    {
      "local_id": "81bc",
      "updated_at": "2027-03-04T18:00:00Z"
    }
  ]
}
```

```json
{
  "needed": [
    "7f3a",
    "81bc"
  ],
  "deleted": 0
}
```

**Careful:** the server deletes its copy of every note that is not in this list, together with the saved answers about it. Never send only a part of the notes.

A note is needed when its time is **different**, older or newer. So a restored backup or a wrong clock is no problem. The server keeps microseconds and drops the rest.

### `PUT /api/v1/notes`

```bash
curl -X PUT $SERVER/api/v1/notes \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d @contract/requests/upload.json
```

```json
{
  "device_id": "11111111-2222-4333-8444-555555555555",
  "notes": [
    {
      "local_id": "7f3a",
      "updated_at": "2027-03-03T10:15:00Z",
      "title": "Client call",
      "content": "Login ke liye OTP use karenge, password (پاس ورڈ) nahi. Friday tak API ready karni hai. Logo Bilal se lena hai."
    },
    {
      "local_id": "81bc",
      "updated_at": "2027-03-04T18:00:00Z",
      "title": "Laptop",
      "content": "Nayi battery service centre se 32,000 ki hai, 6 months warranty. Online 24,000 ki, lekin warranty nahi."
    }
  ]
}
```

```json
{
  "saved": 2
}
```

Send the same `updated_at` here as in the sync. Otherwise the server asks for the note again every time. `title` and `content` can be empty (`""`), but not null and not left out. An empty title comes back as an empty title in `sources` and in a search.

## All notes

### `POST /api/v1/ask`

```bash
curl -N $SERVER/api/v1/ask \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d @contract/requests/ask_the_account.json
```

```json
{
  "question": "Nayi battery kitne ki hai?"
}
```

```text
data: {"sources": [{"local_id": "81bc", "title": "Laptop", "snippet": "Nayi battery service centre se 32,000 ki hai, 6 months warranty. Online 24,000 ki, lekin warranty nahi.", "project": null, "n": 1}, {"local_id": "7f3a", "title": "Client call", "snippet": "Login ke liye OTP use karenge, password (پاس ورڈ) nahi. Friday tak API ready karni hai. Logo Bilal se lena hai.", "project": null, "n": 2}, {"local_id": "devjourney.ebde93922f671ac1", "title": "Tombstones", "snippet": "A deleted row stays as a mark, so that other phones hear about it.", "project": "devjourney", "n": 3}]}

data: {"delta": "Service centre se 32,000 ki, "}

data: {"delta": "6 months warranty ke saath [1]."}

data: {"done": true, "id": "0b6f1c1e-7d0c-4a52-9a53-5d1f0c1f2a77"}
```

- **`[1]`** in the text is the source with `n` 1. The sources are the notes that were found, not the ones that were used: show only those with a number in the text.
- **Two sources** are usually written `[1][2]`. An AI writes this text, so also read `[1, 2]`, and leave out a number that is not in the sources.
- **`project`** is null for a note of the user, and `local_id` opens it. Otherwise it is a learning note that is only on the server, so it can't be opened.
- **When the notes don't have the answer,** the text says so and has no `[1]`.
- **`id`** is for the rating. When it is null, the answer could not be saved: hide the thumbs.

The notes of the account are only searched after [the user has switched that on](#put-apiv1meask-my-notes). `device_id` in the examples below is for the older way.

For a follow-up, send the last questions and answers on the screen too: at most 3, the oldest first. The server keeps no conversation.

```json
{
  "device_id": "11111111-2222-4333-8444-555555555555",
  "question": "Aur online?",
  "history": [
    {
      "question": "Nayi battery kitne ki hai?",
      "answer": "Service centre se 32,000 ki, 6 months warranty ke saath [1]."
    }
  ]
}
```

### `POST /api/v1/ask/{id}/rating`

`up`, `down`, or null to take it back. The answer is 204, without a body. A 404 means that the answer was deleted, so hide the thumbs.

```bash
curl $SERVER/api/v1/ask/0b6f1c1e-7d0c-4a52-9a53-5d1f0c1f2a77/rating \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d @contract/requests/rating.json
```

```json
{
  "rating": "down"
}
```

### `POST /api/v1/search`

Finds notes by meaning, in any language. `limit` is 1 to 20, and 5 when it is not there.

```bash
curl $SERVER/api/v1/search \
  -H "Authorization: Bearer $ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d @contract/requests/search.json
```

```json
{
  "device_id": "11111111-2222-4333-8444-555555555555",
  "query": "battery kitne ki hai",
  "limit": 2
}
```

```json
{
  "found_by": "meaning",
  "results": [
    {
      "local_id": "81bc",
      "title": "Laptop",
      "snippet": "Nayi battery service centre se 32,000 ki hai, 6 months warranty. Online 24,000 ki, lekin warranty nahi.",
      "project": null
    },
    {
      "local_id": "7f3a",
      "title": "Client call",
      "snippet": "Login ke liye OTP use karenge, password (پاس ورڈ) nahi. Friday tak API ready karni hai. Logo Bilal se lena hai.",
      "project": null
    }
  ]
}
```

`found_by` is `words` when the AI is not available: then only notes with the same words are found. By meaning there is always a result, even when no note really fits.

## Is it running?

### `GET /health`

```bash
curl $SERVER/health
```

```json
{
  "status": "ok",
  "version": "0.9.6"
}
```

## Errors

Every error before a stream starts has the same shape. Use `code` in the app. `detail` is for people, and its words can change.


```json
{
  "detail": "Some fields are invalid.",
  "code": "VALIDATION_ERROR",
  "errors": [
    {
      "field": "written_on",
      "location": "body",
      "message": "Field required"
    }
  ],
  "requestId": "5f2c9a7be1d04c3f"
}
```

`errors` is only there for `VALIDATION_ERROR`. `requestId` is also in the header `X-Request-ID`, and finds the request in the server's log.

| Status | `code` | What the app does |
|---|---|---|
| 401 | `UNAUTHORIZED` | The access token is too old: refresh once and try again. From a log in: the email or the password is wrong |
| 404 | `NOT_FOUND` | It is gone |
| 409 | `TOO_MANY_NOTES` | The account is full. The user has to delete a note first |
| 409 | `EMAIL_TAKEN` | Offer to log in instead |
| 422 | `WRONG_PASSWORD` | Only when deleting the account. Ask again |
| 422 | `VALIDATION_ERROR` | A mistake in the app, or a text that is too long |
| 429 | `TOO_MANY_REQUESTS` | Wait for the seconds in the header `Retry-After` |
| 429 | `DAILY_LIMIT_REACHED` | No AI until tomorrow. Use the engine on the phone |
| 500 | `INTERNAL_ERROR` | A mistake on our side. Offer "Try again" |
| 502 | `AI_BUSY` | Google has too many calls, or our free calls of today are used up. Offer "Try again", and the engine on the phone |
| 502 | `AI_BAD_ANSWER` | The AI gave something we can't use. Offer "Try again" |
| 502 | `AI_UNAVAILABLE` | The AI failed. Offer "Try again" |
| 503 | `AI_UNAVAILABLE` | This server has no AI. Use the engine on the phone |
| 503 | `UNAVAILABLE` | The server has no database. Try again later |

The 502 errors only come from `/ai/tasks`. In a stream, the same codes come in the `error` event. Without a connection, use the engine on the phone.

## Limits

| What | Limit |
|---|---|
| Text of a note for `/ai/stream` and `/ai/tasks` | 20,000 characters |
| Notes in one account | 1,000 |
| Text of a note in an upload, or in the account | 100,000 characters, and 1,000 for the title |
| Notes in one upload | 50 |
| Notes in one sync | 10,000 |
| A question | 500 characters |
| A search | 1,000 characters |
| Questions before this one, in `history` | 3, with answers of at most 10,000 characters |
| Requests to `/ai/stream`, `/ai/tasks` and `/ask` | 15 in one minute, for all phones together |
| Tries to log in | 5 in one minute for one email, and 20 for one address |
| AI cost | $0.25 a day. A new day starts at midnight UTC, 05:00 in Pakistan |

A character is one Unicode code point. In Kotlin, `length` is the same or more, so it is safe. In Swift, use `unicodeScalars.count`, because `count` can be less.

One note that is too long makes the whole upload fail. So cut it in the app before you send it, and tell the user. The last three can be changed on the server, with `AI_REQUESTS_PER_MINUTE`, `LOGINS_PER_MINUTE_PER_EMAIL`, `LOGINS_PER_MINUTE_PER_ADDRESS` and `DAILY_LIMIT_USD`.
