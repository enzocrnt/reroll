"""Write one version's title and notes from CHANGELOG.md, for the release workflow."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def release_notes(tag):
    """Return (title, notes), after checking that the tag matches the app's version."""
    version = re.search(r'__version__ = "(.+)"', (ROOT / "reroll" / "__init__.py").read_text("utf-8"))[1]
    if tag != f"v{version}":
        raise SystemExit(f"The tag is {tag}, but the app's version is {version}.")
    for section in re.split(r"^## ", (ROOT / "CHANGELOG.md").read_text("utf-8"), flags=re.MULTILINE)[1:]:
        title, _, notes = section.partition("\n")
        if title.split(" - ")[0] == tag:
            return title.strip(), notes.strip() + "\n"
    raise SystemExit(f"CHANGELOG.md has no section for {tag}.")


if __name__ == "__main__":
    title, notes = release_notes(sys.argv[1])
    Path("release-title.txt").write_text(title, "utf-8", newline="\n")
    Path("release-notes.md").write_text(notes, "utf-8", newline="\n")
