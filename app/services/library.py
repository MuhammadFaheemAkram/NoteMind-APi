"""
Learning notes from my other projects: one Markdown file for each project, and one note for each
heading in it. The evals search a copy that belongs to nobody, called "library", so their scores
don't change when somebody edits the notes of the demo user (scripts/seed_demo_user.py).
"""

import hashlib
import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.note_repository import NoteRepository
from app.services.note_service import hash_text

LIBRARY = "library"


@dataclass(frozen=True)
class Section:
    title: str
    content: str


@dataclass(frozen=True)
class Imported:
    saved: int
    deleted: int


def read_sections(markdown: str) -> list[Section]:
    """
    Every ## or ### with its own text. A heading with nothing below it is left out, and so is
    the introduction under the # title.
    """
    sections: list[tuple[str | None, list[str]]] = [(None, [])]
    in_code = False
    for line in markdown.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        # In a code block, "# create the user" is a comment and not a heading.
        heading = None if in_code else re.match(r"(#{1,3})\s+(.+?)\s*#*$", line)
        if heading:
            sections.append((heading[2] if len(heading[1]) > 1 else None, []))
        elif in_code or line.strip() != "---":
            sections[-1][1].append(line)
    return [
        Section(title, content)
        for title, lines in sections
        if title and (content := "\n".join(lines).strip())
    ]


async def import_project(
    db: AsyncSession, project: str, markdown: str, updated_at: datetime
) -> Imported:
    """Makes the library the same as this file. Notes of other projects are not touched."""
    notes = NoteRepository(db)
    prefix = f"{project}."
    seen: Counter[str] = Counter()
    rows: dict[str, dict[str, object]] = {}
    for section in read_sections(markdown):
        seen[section.title] += 1  # the same heading can come twice in one file
        name = f"{section.title}\n{seen[section.title]}"
        local_id = prefix + hashlib.sha256(name.encode()).hexdigest()[:16]
        rows[local_id] = {
            "device_id": LIBRARY,
            "local_id": local_id,
            "title": section.title,
            "content": section.content,
            "content_hash": hash_text(section.title, section.content),
            "updated_at": updated_at,
        }

    ours = await notes.get_versions(None, LIBRARY)
    gone = [id for id in ours if id.startswith(prefix) and id not in rows]
    if gone:
        await notes.delete(None, LIBRARY, gone)
    if rows:
        await notes.save(list(rows.values()))
    await db.commit()
    return Imported(saved=len(rows), deleted=len(gone))
