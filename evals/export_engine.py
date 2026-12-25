"""
Save what the old Flutter engine answers for the test notes. The app is only read.

    python -m evals.export_engine "/path/to/the/Flutter/app"

Run it again after a change in notes.md. The answers are saved, so nothing else needs the app.
"""

import argparse
import json
import subprocess
import tempfile
from dataclasses import asdict
from pathlib import Path

from evals.notes import load_notes

SCRIPT = Path(__file__).parent / "engine" / "export.dart"
ANSWERS = Path(__file__).parent / "engine" / "answers.json"


def run_engine(app: Path) -> str:
    # The engine is plain Dart, so this one package is all it needs.
    package = {
        "name": "note_mind",
        "rootUri": app.resolve().as_uri() + "/",
        "packageUri": "lib/",
        "languageVersion": "3.13",
    }
    notes = json.dumps([asdict(note) for note in load_notes()])
    with tempfile.TemporaryDirectory() as folder:
        packages = Path(folder) / "packages.json"
        packages.write_text(json.dumps({"configVersion": 2, "packages": [package]}))
        dart = app / ".fvm" / "flutter_sdk" / "bin" / "dart"  # the version the app uses
        command = [str(dart), f"--packages={packages}", str(SCRIPT)]
        result = subprocess.run(command, input=notes, capture_output=True, text=True, check=False)
    if result.returncode:
        raise SystemExit(result.stderr)
    return result.stdout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, help="the folder of the Flutter app")
    ANSWERS.write_text(run_engine(parser.parse_args().app) + "\n", encoding="utf-8")
    print(f"Saved {len(json.loads(ANSWERS.read_text(encoding='utf-8')))} notes in {ANSWERS.name}")


if __name__ == "__main__":
    main()
