import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scripts import backup as module
from scripts.backup import backup, connection

NOW = datetime(2027, 1, 2, 3, 4, 5, tzinfo=UTC)
URL = "postgresql+asyncpg://ali:p%40ss@db.example.com/notes"


def test_the_address_becomes_settings() -> None:
    assert connection(URL) == {
        "PGHOST": "db.example.com",
        "PGUSER": "ali",
        "PGPASSWORD": "p@ss",
        "PGDATABASE": "notes",
    }


def test_the_password_is_not_in_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(command: list[str], *, env: dict[str, str], check: bool) -> None:
        assert "p@ss" not in " ".join(command) and env["PGPASSWORD"] == "p@ss"
        Path(command[-1].removeprefix("--file=")).write_text("new")

    monkeypatch.setattr(module.subprocess, "run", run)
    for day in range(10, 26):
        (tmp_path / f"notemind-2026-12-{day}-000000.dump").touch()

    file = backup(tmp_path, URL, NOW)

    assert file.name == "notemind-2027-01-02-030405.dump"
    assert len(list(tmp_path.iterdir())) == 14
    assert not (tmp_path / "notemind-2026-12-12-000000.dump").exists()


def test_a_failed_backup_leaves_the_old_ones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(command: list[str], **_: object) -> None:
        Path(command[-1].removeprefix("--file=")).write_text("half")
        raise subprocess.CalledProcessError(1, "pg_dump")

    monkeypatch.setattr(module.subprocess, "run", run)
    (tmp_path / "notemind-2026-12-10-000000.dump").touch()

    with pytest.raises(subprocess.CalledProcessError):
        backup(tmp_path, URL, NOW)

    assert [file.name for file in tmp_path.iterdir()] == ["notemind-2026-12-10-000000.dump"]
