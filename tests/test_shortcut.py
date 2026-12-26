import os
import subprocess
import sys

import pytest

from reroll import app, shortcut


@pytest.mark.skipif(sys.platform != "win32", reason="shortcuts are only made on Windows")
def test_shortcut_starts_reroll_without_a_console(tmp_path):
    folder = tmp_path / "Mga larawan ñ & 'co'"
    folder.mkdir()
    (path,) = shortcut.create_shortcuts(folder)
    assert os.path.isfile(path)
    read = "$l = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK); $l.TargetPath; $l.Arguments; $l.IconLocation"
    lines = subprocess.run(
        ["powershell", "-NoProfile", "-Command", read],
        env={**os.environ, "LINK": path}, capture_output=True, text=True, check=True,
    ).stdout.splitlines()  # fmt: skip
    assert lines[0].lower().endswith("pythonw.exe")
    assert lines[1] == "-P -m reroll"
    assert os.path.isfile(lines[2].rsplit(",", 1)[0])


def test_other_systems_get_a_clear_message(monkeypatch):
    monkeypatch.setattr(shortcut.sys, "platform", "linux")
    with pytest.raises(OSError, match="only be made on Windows"):
        shortcut.create_shortcuts()


def test_without_a_console_messages_go_to_a_log(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "data_dir", lambda: str(tmp_path / "Reroll"))
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    app.use_log_when_hidden()
    print("hello")
    sys.stdout.close()
    assert "hello" in (tmp_path / "Reroll" / "reroll.log").read_text("utf-8")
