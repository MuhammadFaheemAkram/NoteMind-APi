# Phase 14 summary: my notes in Claude Code

**Finished:** 30 December 2026. Phases 12 and 13 are not done: 14 doesn't need them, and 13 waits for OrderDesk.

## Goal

I ask Claude Code "What did I learn about refresh tokens?", and it answers from my notes.

## What was built

- **`mcp_server/`,** a small program with two tools. `search_notes` gives titles, ids and short snippets, and `read_note` gives one whole note. It uses the search that was already there.
- **`.mcp.json`** tells Claude Code how to start it. There is no port, no login and no deploy: they talk over stdin and stdout.
- **Read-only twice.** The tools are marked as read-only, and the database refuses writes in their transactions.
- **Only the notes of one user,** `MCP_USER_EMAIL`, and only while "Ask all my notes" is on for that user.
- **One new package,** `mcp` 2.4.1, the official SDK. It is in `requirements-mcp.txt`, so the server online doesn't install it.

## Different from Ask

| | `POST /ask` | MCP |
|---|---|---|
| Who decides what to search | Our code, always the same steps | The AI, as often as it wants |
| Who writes the answer | Gemini, with our prompt | Claude |
| Who checks the sources | Our code | Nobody. The server only asks for the titles |

## Decisions

- **The notes of the demo user in the local database,** not the ones on the live server. What Claude reads goes to Anthropic, and the question goes to Google. These notes are all made up or public. The live server would need a password in `.env` and a new endpoint.
- **The log goes to stderr.** stdout is the line to Claude Code, and one log message on it can break the conversation.

## Learned

- **The description of a tool is a prompt.** It is all the AI knows when it chooses a tool. So it says when to use the tool, and to read a note before answering.
- **A mark is not a protection.** "Read-only" in MCP is a hint for the AI. Only the database can really refuse.
- **A search always finds something,** also for "What is my shoe size?". So the description says that the best note may not have the answer.

## Checked

- **Tests:** 530 pass, 8 of them new: the notes of another user, the switch, no database, a write that is refused, and the program started like Claude Code does it.
- **With an MCP client and the real search:** it starts in about 1 second, and a search takes about 1 second. The right note was first for refresh tokens.
- **The log** had no question and no note id in it, also with `LOG_LEVEL=DEBUG`.
- **In a real Claude Code session,** by me: it works.

## Not checked

- **The note with an instruction in it** (`trick-1`, the chairs) in a real session. The tools do return its text, and it is marked as information, but whether Claude ignores the instruction was not written down.
- **Scores.** There are no evals for this phase: Claude chooses the searches and writes the answers.

## Known limits

- It needs PostgreSQL on the Mac, and doesn't show the notes from the phone.
- After a change in `mcp_server/`, a new session is needed.
- The learning steps are skipped for now. MCP is in "Come back to this" in `docs/LEARNING_NOTES.md`.
