"""A short record of what the app did, shown in Settings and kept in reroll.log."""

import datetime
from collections import deque

_recent = deque(maxlen=300)


def note(message):
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}  {message}"
    _recent.append(line)
    print(line)


def recent():
    """Return recent activity, newest first."""
    return list(_recent)[::-1]


def restore(lines):
    """Bring back lines saved by earlier runs."""
    _recent.extendleft(reversed([line for line in lines if line[:2] == "20"]))
