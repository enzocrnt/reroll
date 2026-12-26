import os

import pytest

from reroll import paths


def test_downloaded_copy_keeps_data_in_the_project():
    assert os.path.isfile(os.path.join(paths.data_dir(), "pyproject.toml"))


@pytest.mark.parametrize("platform", ["win32", "darwin", "linux"])
def test_installed_app_uses_the_users_folder(tmp_path, monkeypatch, platform):
    monkeypatch.setattr(paths, "PACKAGE_DIR", str(tmp_path / "site-packages" / "reroll"))
    monkeypatch.setattr(paths.sys, "platform", platform)
    folder = paths.data_dir()
    assert os.path.basename(folder) == "Reroll"
    assert str(tmp_path) not in folder
