"""Where Reroll keeps its settings, photo index and Chrome session."""

import os
import sys

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(PACKAGE_DIR, "web")


def data_dir():
    """Use the project folder for a downloaded copy, or the user's app folder once installed."""
    project = os.path.dirname(PACKAGE_DIR)
    if os.path.isfile(os.path.join(project, "pyproject.toml")):
        return project
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "Reroll")
