"""The user's two folders: where photos come from and where batches go."""

import json
import os
import tempfile


class ConfigError(Exception):
    """A folder choice that can't be used. The message is shown in the app."""


class Config:
    def __init__(self, path):
        self.path = str(path)
        self.source_dir = ""
        self.destination_dir = ""
        try:
            with open(self.path, encoding="utf-8") as file:
                saved = json.load(file)
            self.source_dir = str(saved.get("source_dir") or "")
            self.destination_dir = str(saved.get("vault_dir") or "")
        except (OSError, ValueError, AttributeError):
            pass

    @property
    def is_complete(self):
        return bool(self.source_dir and self.destination_dir)

    def update(self, source_dir, destination_dir):
        """Check both folders, then save them."""
        source_dir, destination_dir = _clean(source_dir), _clean(destination_dir)
        _check_source(source_dir)
        _check_separate(source_dir, destination_dir)
        _check_destination(destination_dir)
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as file:
            json.dump({"source_dir": source_dir, "vault_dir": destination_dir}, file, indent=4)
        os.replace(temporary, self.path)
        self.source_dir, self.destination_dir = source_dir, destination_dir


def _clean(path):
    path = str(path or "").strip().strip('"')
    if not path:
        raise ConfigError("Choose both a source and a destination folder.")
    path = os.path.expanduser(path)
    if not os.path.isabs(path):
        raise ConfigError(f"Use the full path to the folder, not “{path}”.")
    return os.path.normpath(path)


def _check_source(path):
    if not os.path.isdir(path):
        raise ConfigError("The source folder doesn't exist. Check that its drive is connected.")
    try:
        with os.scandir(path):
            pass
    except OSError:
        raise ConfigError("The source folder can't be read. Choose another one.") from None


def _check_separate(source, destination):
    source, destination = (os.path.normcase(os.path.realpath(path)) for path in (source, destination))
    if source == destination:
        raise ConfigError("The source and destination must be different folders.")
    try:
        shared = os.path.commonpath([source, destination])
    except ValueError:  # Different drives.
        return
    if shared in (source, destination):
        raise ConfigError("The source and destination can't be inside each other.")


def _check_destination(path):
    try:
        os.makedirs(path, exist_ok=True)
        with tempfile.TemporaryFile(dir=path):
            pass
    except OSError:
        raise ConfigError("Files can't be saved in the destination folder. Choose another one.") from None
