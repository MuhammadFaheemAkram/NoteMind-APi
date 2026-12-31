# The server: NoteMind on EC2 and Neon

NoteMind runs on the same EC2 server as my other APIs, at its own path: `https://<domain>/notemind/`. The way is the same as for Evently and SpendWise. The server itself (instance, fixed IP, SSH, https) is explained in SpendWise-APi, `docs/DEPLOY_EC2.md`. This page has what is different here.

```
 phone ──https──► Nginx :443
                    ├─ /spendwise/...  ──► 127.0.0.1:8000
                    ├─ /evently/...    ──► 127.0.0.1:8002
                    └─ /notemind/...   ──► notemind-api.service 127.0.0.1:8018 ──► Neon (the notes)
                                                                              └──► Gemini (the AI)
```

| File in `deploy/ec2/` | What it does |
|---|---|
| `setup_server.sh` | Once: packages, the user `notemind`, the code in `/opt/notemind/notemind-api`, the secrets file, the service, the backup timer, the Nginx path. Safe to run again |
| `deploy.sh` | Every deploy: pull, install, migrate, restart, check `/health` |
| `run.sh` | One command with the settings of the server, such as the demo user |
| `notemind-api.service` | The API. **One process, never more**: the indexing and the limits live in its memory |
| `notemind-backup.service`, `.timer` | A backup of the database every day at 03:30 in Pakistan |
| `nginx-location-notemind.conf` | The path, without buffering, so that the answers of the AI are streamed |
| `nginx-apis.conf` | The shared site. The same file as in the other repos |
| `notemind.env.example` | The template for `/etc/notemind/notemind.env` |

## The first time

**1. A database on Neon.** Make a new project in the same region as the server (mine is in Sydney, `ap-southeast-2`), with PostgreSQL 18 or 17. The migration switches pgvector on. Copy the **direct** connection string, the one **without** `-pooler`: `pg_dump` needs it for the backups.

**2. The setup.** The code has to be on GitHub first.

```bash
ssh spendwise-ec2
curl -fsSLo setup_notemind.sh https://raw.githubusercontent.com/MuhammadFaheemAkram/NoteMind-APi/main/deploy/ec2/setup_server.sh
sudo bash setup_notemind.sh
```

**3. The secrets.**

```bash
sudo nano /etc/notemind/notemind.env
```

| Setting | What goes in |
|---|---|
| `DATABASE_URL` | The string from Neon, with `postgresql+asyncpg://` at the start and without everything from the `?` on. `PGSSLMODE=require` stays, so the connection is encrypted |
| `JWT_SECRET_KEY` | A new one, not the one from the Mac |
| `GEMINI_API_KEY` | From Google AI Studio. More than one is possible, with commas and no spaces: when Google refuses one, the next one takes over |
| `DAILY_LIMIT_USD` | 10 while the key is free. **0.25 when the key can cost money** |
| `SIGNUP_CODE` | The code that friends need to sign up |
| `DEMO_USER_PASSWORD` | For the demo user |

This makes one secret value: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`

**4. The first deploy, and the backups.**

```bash
sudo bash /opt/notemind/notemind-api/deploy/ec2/deploy.sh
sudo systemctl start notemind-backup.timer
```

**5. The demo user.** It makes `demo@notemind.app` with 174 test notes: the 16 made-up ones and 158 of my learning notes. Nobody else can find them. Preparing them takes one to two minutes, because the free key allows only so many in one minute.

```bash
sudo bash /opt/notemind/notemind-api/deploy/ec2/run.sh scripts.seed_demo_user
```

**6. The app.** In `local.properties` of NoteMind-Android, then `./gradlew :app:assembleRelease`:

```properties
notemind.server.url=https://<domain>/notemind
```

## After that

Push to GitHub, then:

```bash
ssh spendwise-ec2 'sudo bash /opt/notemind/notemind-api/deploy/ec2/deploy.sh'
```

A change in a `.service`, `.timer` or Nginx file needs `setup_server.sh` again, because only that copies them.

| Task | Command on the server |
|---|---|
| Does it run? | `sudo systemctl status notemind-api` |
| The log | `sudo journalctl -u notemind-api -f` |
| Which migration | `sudo bash /opt/notemind/notemind-api/deploy/ec2/run.sh alembic current` |
| A friend forgot the password | `sudo bash /opt/notemind/notemind-api/deploy/ec2/run.sh scripts.set_password friend@example.com` |
| Another Gemini key | `sudo nano /etc/notemind/notemind.env`, then `sudo systemctl restart notemind-api` |
| Is a key used up? | `sudo journalctl -u notemind-api --since today \| grep "Gemini key"` (only the position, never the key) |
| Demo notes back to the start | `sudo bash /opt/notemind/notemind-api/deploy/ec2/run.sh scripts.seed_demo_user --reset` |
| Memory with all APIs | `free -h` |

## Backups

The notes are only in the database, so it needs backups. Neon's free plan can only go back 6 hours. The timer saves the whole database every day in `/var/backups/notemind` and keeps the newest 14. The files have the text of the notes, so only root and `notemind` can read them.

```bash
systemctl list-timers notemind-backup          # when is the next one?
sudo systemctl start notemind-backup           # one now
sudo ls -lh /var/backups/notemind
sudo journalctl -u notemind-backup -n 20       # did it work?
```

**Try one on the Mac.** This changes nothing on the server:

```bash
ssh spendwise-ec2 'sudo sh -c "cat \$(ls -t /var/backups/notemind/*.dump | head -1)"' > notemind.dump
createdb notemind_restore_test
pg_restore --no-owner --exit-on-error -d notemind_restore_test notemind.dump
psql notemind_restore_test -c "select count(*) from notes"
dropdb notemind_restore_test && rm notemind.dump
```

**Put one back for real:** make a new, empty database on Neon, run `pg_restore` into that one, and change `DATABASE_URL`. So the old database stays until the new one works.

## When something is wrong

| What you see | Why |
|---|---|
| `connect() got an unexpected keyword argument 'sslmode'` | The part from the `?` on is still in `DATABASE_URL` |
| `NOT healthy after 60 s` | `deploy.sh` prints the last lines of the log. Often a missing setting |
| An answer comes all at once and not in pieces | The Nginx path is not ours: run `setup_server.sh` again |
| No backup, `server version mismatch` | Neon has a newer PostgreSQL than `pg_dump`. Change `POSTGRES_VERSION` in `setup_server.sh` and the path in `notemind-backup.service` |
| The first request after a quiet time is slow | Neon's free plan sleeps after 5 minutes and needs a moment to wake up |
| `Out of memory` in `dmesg` | All APIs share the memory of the server. Check `free -h` before and after the setup |
