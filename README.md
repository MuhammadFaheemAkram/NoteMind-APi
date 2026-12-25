# NoteMind API

The backend that gives the NoteMind apps a real AI assistant. Built with FastAPI, in small phases: see [PLAN.md](PLAN.md).

**Status:** Phase 1 in progress. The base works; the first AI endpoint is next.

## Run it

```bash
python3.15 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # then fill in ACCESS_TOKEN
uvicorn app.main:app --reload --port 8018
```

Docs: http://127.0.0.1:8018/docs

## Check it

```bash
pytest
ruff check .
ruff format --check .
```

Tests never call a real AI service, and they don't need a `.env`.

## Good to know

- Every endpoint under `/api/v1` needs `Authorization: Bearer <ACCESS_TOKEN>`. `/health` doesn't.
- Every error has the same shape: `detail`, `code` and `requestId`.
- The text of a note is never logged.
