import pytest

from reroll import app
from reroll.studio import Studio, StudioError


def test_known_errors_reach_the_interface_quietly(tmp_path, monkeypatch, capfd):
    monkeypatch.setattr(app, "studio", Studio(tmp_path))
    assert app.save_folders("", "") == {
        "ok": False,
        "error": "Choose both a source and a destination folder.",
    }
    assert capfd.readouterr().err == ""


def test_unexpected_errors_are_not_exposed(tmp_path, monkeypatch):
    studio = Studio(tmp_path)
    monkeypatch.setattr(app, "studio", studio)
    monkeypatch.setattr(studio, "state", lambda: 1 / 0)
    result = app.get_state()
    assert not result["ok"] and "division" not in result["error"]


def test_background_work_returns_and_raises():
    assert app.in_background(max, 1, 2) == 2

    def fail():
        raise StudioError("no")

    with pytest.raises(StudioError):
        app.in_background(fail)
