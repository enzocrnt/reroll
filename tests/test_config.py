import json
import os

import pytest

from reroll import config as module
from reroll.config import Config, ConfigError


@pytest.fixture
def folders(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    return str(source), str(tmp_path / "destination")


def test_new_users_have_no_default_folders(tmp_path):
    config = Config(tmp_path / "config.json")
    assert (config.source_dir, config.destination_dir, config.is_complete) == ("", "", False)


def test_folders_are_saved_and_destination_created(tmp_path, folders):
    Config(tmp_path / "config.json").update(*folders)
    saved = Config(tmp_path / "config.json")
    assert (saved.source_dir, saved.destination_dir) == folders
    assert os.path.isdir(folders[1])


def test_config_from_older_versions_is_read(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"source_dir": "X:\\a", "vault_dir": "X:\\b"}))
    assert Config(tmp_path / "config.json").destination_dir == "X:\\b"


@pytest.mark.parametrize("content", ["", "not json", "[]", "null"])
def test_damaged_config_means_set_up_again(tmp_path, content):
    (tmp_path / "config.json").write_text(content)
    assert not Config(tmp_path / "config.json").is_complete


def test_unusable_choices_are_refused_and_not_saved(tmp_path, folders):
    source, destination = folders
    choices = [
        ("", destination),
        (source, " "),
        ("relative/folder", destination),
        (str(tmp_path / "missing"), destination),
        (source, source),
        (source, os.path.join(source, "inside")),
        (source, str(tmp_path)),
    ]
    config = Config(tmp_path / "config.json")
    for choice in choices:
        with pytest.raises(ConfigError):
            config.update(*choice)
    assert not (tmp_path / "config.json").exists()
    assert os.listdir(source) == []


def test_read_only_destination_is_refused(tmp_path, folders, monkeypatch):
    def fail(**kwargs):
        raise PermissionError("read-only")

    monkeypatch.setattr(module.tempfile, "TemporaryFile", fail)
    with pytest.raises(ConfigError, match="can't be saved"):
        Config(tmp_path / "config.json").update(*folders)


def test_preferences_are_kept_when_other_settings_change(tmp_path):
    config = Config(tmp_path / "config.json")
    config.update_preferences({"theme": "light"})
    (tmp_path / "source").mkdir()
    config.update(str(tmp_path / "source"), str(tmp_path / "destination"))
    config.update_clock_corrections({"Cam": 3})
    saved = Config(tmp_path / "config.json")
    assert saved.preferences == {"theme": "light"} and saved.clock_corrections == {"Cam": 3}
    with pytest.raises(ConfigError):
        saved.update_preferences({"x": "y" * 20_000})
