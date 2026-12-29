# Phase 9.7 summary: the server is online

**Finished:** 29 December 2026, except three checks (see "Still open"). The server is in this repo, commits `301aa76` to `b30ff89`. The app is in NoteMind-Android, commit `64a875e`.

## Goal

The Android app works without my Mac: the API on EC2 next to my other APIs, the database on Neon, and https in between. And everybody finds only their own notes.

## What was built

- **Only own notes:** search and "Ask my notes" look only at the notes of the account. Before, everybody's questions also searched my learning notes.
- **A demo user:** `demo@notemind.app` has all 174 test notes. `python -m scripts.seed_demo_user` makes it, on the Mac and on the server.
- **The server scripts** in `deploy/ec2/`: setup, deploy, run one command. They follow Evently's.
- **A backup every day** (`scripts/backup.py`), and the newest 14 are kept.
- **For friends:** an invitation code for the sign up, and 50 AI answers a day for each user.
- **In the Android app:** a field for the invitation code. A release build is signed with the debug key, so testers can install it.

## Decisions

| Question | Choice |
|---|---|
| Where is the database? | Neon, as in my other projects, and not Render |
| Do my friends search my learning notes? | No. They belong to the demo user |
| What do the evals search? | Their own copy, which belongs to nobody. So the scores don't change when somebody edits the demo notes |
| `project` in the search answers? | Always null now, but it stays in the contract |
| Several processes for the API? | No, one. The indexing and the limits live in its memory |

## Checked

- **Tests:** 501 on the server, 127 unit tests in the app and 49 on the emulator.
- **Search:** 28 of 30 before and after.
- **On my phone:** the first login took the notes on it into the account. This was still open from 9.6.
- **Online:** I set it up myself and used the Android app as the demo user. From outside: https works, http goes to https, the notes need a login, and a sign up with no invitation code is refused. The database is close to the server: a request that needs it takes about 7 ms longer.
- **Backup:** restoring one works on the Mac.

## Still open

- Restore one backup from the server, and see that the timer runs (`docs/DEPLOY_EC2.md`, "Backups").
- Look at the free memory with all APIs running (`free -h`), and restart the server once.
- The release build on mobile data, if the test was on Wi-Fi.
- **CI** of the Android app fails on GitHub since phase 9, and is ignored for now.

## Known limits

- The server is in Sydney, so every request from Pakistan needs about 0.2 seconds for the way, and the first one 0.6.
- Neon's free plan sleeps after 5 minutes. The first request after that is a little slower.
- A backup is up to one day old.
