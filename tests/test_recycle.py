import sys

import pytest

from reroll import recycle as module
from reroll.recycle import CannotRecycle, recycle

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


@pytest.fixture
def sent(monkeypatch):
    sent = []
    monkeypatch.setattr(module, "send2trash", sent.append)
    monkeypatch.setattr(module, "_bin_settings", lambda drive: (1000, False))
    return sent


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "batch"
    folder.mkdir()
    (folder / "a.jpg").write_bytes(b"x" * 500)
    return folder


def test_normal_folder_is_recycled(sent, folder):
    recycle(str(folder))
    assert sent == [str(folder)]


@pytest.mark.parametrize("settings, reason", [((499, False), "larger"), ((None, True), "turned off")])
def test_refuses_when_the_bin_would_be_skipped(sent, folder, monkeypatch, settings, reason):
    monkeypatch.setattr(module, "_bin_settings", lambda drive: settings)
    with pytest.raises(CannotRecycle, match=reason):
        recycle(str(folder))
    assert sent == []


def test_refuses_a_path_that_is_too_long(sent, folder, monkeypatch):
    monkeypatch.setattr(module, "_LONGEST_PATH", len(str(folder)) + 3)
    with pytest.raises(CannotRecycle, match="too long"):
        recycle(str(folder))
    assert sent == []


def test_reads_the_real_settings_of_this_computer(tmp_path):
    limit, turned_off = module._bin_settings(tmp_path.drive + "\\")
    assert (limit is None or limit > 0) and isinstance(turned_off, bool)
