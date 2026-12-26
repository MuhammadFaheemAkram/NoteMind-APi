"""The answers of one run, with their flags and marks, saved as JSON next to the scripts."""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

FOLDER = Path(__file__).parent / "answers"
SIDES = ("ai", "engine")


@dataclass
class Mark:
    points: int  # 0 is wrong or useless, 1 is usable with a problem, 2 is good
    invented: bool  # says something that is not in the note


@dataclass
class Answer:
    text: str
    flags: list[str]
    mark: Mark | None = None


@dataclass
class Run:
    tool: str
    model: str
    date: str
    what_changed: str
    cost_usd: str
    answers: dict[str, dict[str, Answer]] = field(default_factory=dict)  # note id, then side
    to_mark: list[str] = field(default_factory=list)  # note ids

    @property
    def unmarked(self) -> list[tuple[str, str]]:
        """Note id and side."""
        pairs = [(id, side) for id in self.to_mark for side in SIDES]
        return [(id, side) for id, side in pairs if not self.answers[id][side].mark]


def path_of(tool: str) -> Path:
    return FOLDER / f"{tool}.json"


def save(run: Run) -> None:
    FOLDER.mkdir(exist_ok=True)
    text = json.dumps(asdict(run), ensure_ascii=False, indent=2)
    path_of(run.tool).write_text(text + "\n", encoding="utf-8")


def load(tool: str) -> Run:
    data = json.loads(path_of(tool).read_text(encoding="utf-8"))
    data["answers"] = {
        id: {side: _answer(value) for side, value in pair.items()}
        for id, pair in data["answers"].items()
    }
    return Run(**{"to_mark": list(data["answers"]), **data})  # older files don't have to_mark


def _answer(value: dict) -> Answer:
    mark = value["mark"]
    return Answer(value["text"], value["flags"], Mark(**mark) if mark else None)
