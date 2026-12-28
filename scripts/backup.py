"""
Save the whole database in one file, and keep the newest 14. On the server, a timer runs this
every day (deploy/ec2/notemind-backup.timer).

    python -m scripts.backup /var/backups/notemind

To look at a backup or put it back, see "Backups" in docs/DEPLOY_EC2.md. The files have the text
of the notes, so only their owner can read them.
"""

import argparse
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.engine import make_url

from app.core.config import settings

KEEP = 14


def connection(database_url: str) -> dict[str, str]:
    """For pg_dump, as settings and not as arguments: everybody on a server can see those."""
    url = make_url(database_url)
    parts = {
        "PGHOST": url.host,
        "PGPORT": url.port,
        "PGUSER": url.username,
        "PGPASSWORD": url.password,
        "PGDATABASE": url.database,
    }
    return {name: str(value) for name, value in parts.items() if value is not None}


def delete_old(folder: Path) -> None:
    for old in sorted(folder.glob("notemind-*.dump"), reverse=True)[KEEP:]:
        old.unlink()


def backup(folder: Path, database_url: str, now: datetime) -> Path:
    file = folder / f"notemind-{now:%Y-%m-%d-%H%M%S}.dump"
    unfinished = file.with_suffix(".part")  # so that half a backup never looks like a whole one
    os.umask(0o077)
    try:
        subprocess.run(
            ["pg_dump", "--format=custom", "--no-owner", "--no-acl", f"--file={unfinished}"],
            env={**os.environ, **connection(database_url)},
            check=True,
        )
        unfinished.rename(file)
    finally:
        unfinished.unlink(missing_ok=True)
    delete_old(folder)  # only after a new one worked
    return file


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    try:
        file = backup(folder, settings.database_url, datetime.now(UTC))
    except (OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"No backup: {type(error).__name__}\n")
    print(f"{file.name}: {file.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
