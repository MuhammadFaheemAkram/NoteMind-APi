from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Note
from app.services.library import Imported, Section, import_project, read_sections

WHEN = datetime(2026, 12, 27, tzinfo=UTC)


def test_one_section_for_each_heading_with_text() -> None:
    markdown = """# Learning notes

What this file is.

## Phase 1

### Upsert
Add or replace.

```sql
# not a heading
---
```

---

### `@State` holding a model

#### A detail
stays inside
## Money ##
Cents.
"""
    assert read_sections(markdown) == [
        Section("Upsert", "Add or replace.\n\n```sql\n# not a heading\n---\n```"),
        Section("`@State` holding a model", "#### A detail\nstays inside"),
        Section("Money", "Cents."),
    ]


async def notes_in(db: AsyncSession) -> dict[str, Note]:
    db.expire_all()
    return {f"{n.local_id.split('.')[0]}: {n.content}": n for n in await db.scalars(select(Note))}


async def test_importing_again_changes_only_what_is_different(db: AsyncSession) -> None:
    await import_project(db, "one", "## A\nsame\n## B\nold\n## C\ngone\n## A\ntwice", WHEN)
    await import_project(db, "two", "## A\nother project", WHEN)
    await db.execute(update(Note).values(indexed_at=WHEN))
    await db.commit()

    result = await import_project(db, "one", "## A\nsame\n## B\nnew\n## A\ntwice", WHEN)

    notes = await notes_in(db)
    assert result == Imported(saved=3, deleted=1)
    assert set(notes) == {"one: same", "one: new", "one: twice", "two: other project"}
    assert [name for name, note in notes.items() if note.indexed_at is None] == ["one: new"]
    assert {note.device_id for note in notes.values()} == {"library"}


async def test_an_empty_file_empties_only_its_project(db: AsyncSession) -> None:
    await import_project(db, "one", "## A\ntext", WHEN)
    await import_project(db, "one-more", "## A\ntext", WHEN)

    assert await import_project(db, "one", "", WHEN) == Imported(saved=0, deleted=1)
    assert set(await notes_in(db)) == {"one-more: text"}
