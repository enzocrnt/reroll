import pytest

from reroll import __version__
from tools.release_notes import release_notes


def test_current_version_has_release_notes():
    title, notes = release_notes(f"v{__version__}")
    assert title.startswith(f"v{__version__} - ")
    assert "### Known limits" in notes
    assert "\n## " not in notes


def test_a_tag_must_match_the_app_version():
    with pytest.raises(SystemExit, match="app's version"):
        release_notes("v0.0.1")
