"""The user's two folders: where photos come from and where batches go."""

import json
import os
import tempfile

MAX_CORRECTION_HOURS = 50 * 366 * 24


class ConfigError(Exception):
    """A folder choice that can't be used. The message is shown in the app."""


class Config:
    def __init__(self, path):
        self.path = str(path)
        self.source_dir = ""
        self.destination_dir = ""
        self.preferences = {}  # Choices made in the interface, such as the theme.
        self.clock_corrections = {}  # {"camera model": hours to add}
        try:
            with open(self.path, encoding="utf-8") as file:
                saved = json.load(file)
            self.source_dir = str(saved.get("source_dir") or "")
            self.destination_dir = str(saved.get("vault_dir") or "")
            self.preferences = _clean_preferences(saved.get("preferences") or {})
            self.clock_corrections = _clean_corrections(saved.get("clock_corrections") or {})
        except (OSError, ValueError, AttributeError, ConfigError):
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
        self._save(source_dir=source_dir, destination_dir=destination_dir)

    def update_clock_corrections(self, corrections):
        self._save(clock_corrections=_clean_corrections(corrections))

    def update_preferences(self, preferences):
        self._save(preferences=_clean_preferences(preferences))

    def _save(self, **changes):
        values = {
            name: changes.get(name, getattr(self, name))
            for name in ("source_dir", "destination_dir", "clock_corrections", "preferences")
        }
        settings = {
            "source_dir": values["source_dir"],
            "vault_dir": values["destination_dir"],
            "clock_corrections": values["clock_corrections"],
            "preferences": values["preferences"],
        }
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as file:
            json.dump(settings, file, indent=4)
        os.replace(temporary, self.path)
        for name, value in values.items():
            setattr(self, name, value)


def _clean_preferences(preferences):
    if not isinstance(preferences, dict) or len(json.dumps(preferences)) > 10_000:
        raise ConfigError("These choices can't be saved.")
    return preferences


def _clean_corrections(corrections):
    cleaned = {}
    for camera, hours in corrections.items():
        if isinstance(hours, bool) or not isinstance(hours, int) or abs(hours) > MAX_CORRECTION_HOURS:
            raise ConfigError("Enter whole days and hours, up to 50 years.")
        if hours:
            cleaned[str(camera)] = hours
    return cleaned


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
