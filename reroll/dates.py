"""Work out when a photo or video was taken, and with which camera."""

import datetime
import os
import re
from typing import NamedTuple

from PIL import Image

# IMG_20240101_120000, PXL_20240101120000, Screenshot_2024-01-01-12-00-00, IMG-20240101-WA0001
_FILENAME_DATE = re.compile(
    r"(?<!\d)((?:19|20)\d{2})([-_.]?)(0[1-9]|1[0-2])\2(0[1-9]|[12]\d|3[01])(?=\D|$|\d{6}(?!\d)|\d{9}(?!\d))"
)
_FILENAME_TIME = re.compile(r"[-_. ]?([01]\d|2[0-3])([-_.]?)([0-5]\d)\2([0-5]\d)")
# Phones set their own clocks, so these names are trusted without opening the file.
_PHONE_NAME = re.compile(r"^(IMG|VID|PXL|MVIMG|Screenshot|Screen_Recording|WhatsApp)[-_ ]", re.IGNORECASE)

_EXIF_IFD = 0x8769
_DATE_TIME_ORIGINAL = 0x9003
_MODEL = 0x0110
_EARLIEST_YEAR = 1990

# Sony cameras end each video with a short block of XML.
_VIDEO_TAIL = 8192
_VIDEO_MODEL = re.compile(rb'<Device[^>]*\bmodelName="([^"]+)"')
_VIDEO_DATE = re.compile(rb'<CreationDate[^>]*\bvalue="(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)')


class Taken(NamedTuple):
    at: datetime.datetime  # As recorded, before any clock correction.
    camera: str


def _valid(moment):
    tomorrow = datetime.date.today() + datetime.timedelta(days=1)
    return moment if moment.year >= _EARLIEST_YEAR and moment.date() <= tomorrow else None


def _from_filename(name):
    """Return (date and time, whether the name included a time)."""
    for match in _FILENAME_DATE.finditer(name):
        try:
            date = _valid(datetime.datetime(int(match[1]), int(match[3]), int(match[4]), 12))
        except ValueError:
            continue
        if date:
            time = _FILENAME_TIME.match(name, match.end())
            if time:
                return date.replace(hour=int(time[1]), minute=int(time[3]), second=int(time[4])), True
            return date, False
    return None, False


def date_from_filename(name):
    moment, _ = _from_filename(name)
    return moment.date() if moment else None


def _photo_details(path):
    try:
        with Image.open(path) as image:
            exif = image.getexif()
            camera = str(exif.get(_MODEL) or "").strip("\0 ")
            value = exif.get_ifd(_EXIF_IFD).get(_DATE_TIME_ORIGINAL)
    except Exception:  # Damaged images raise many different errors; use the other dates instead.
        return None, ""
    try:
        return _valid(datetime.datetime.strptime(str(value)[:19], "%Y:%m:%d %H:%M:%S")), camera
    except ValueError:
        return None, camera


def _video_details(path):
    try:
        with open(path, "rb") as file:
            file.seek(max(0, os.path.getsize(path) - _VIDEO_TAIL))
            tail = file.read()
    except OSError:
        return None, ""
    model, date = _VIDEO_MODEL.search(tail), _VIDEO_DATE.search(tail)
    camera = model[1].decode("utf-8", "replace") if model else ""
    try:
        return (_valid(datetime.datetime.fromisoformat(date[1].decode())) if date else None), camera
    except ValueError:
        return None, camera


def when_taken(path, name, mtime, kind):
    """Prefer the filename, then the file's own metadata, then its modified time.

    Modified time comes last because copying files between devices often resets it.
    """
    named, has_time = _from_filename(name)
    if named and _PHONE_NAME.match(name):
        return Taken(named, "")

    recorded, camera = (_photo_details if kind == "photo" else _video_details)(path)
    if named and not has_time and recorded and recorded.date() == named.date():
        named = recorded  # Same day, but with the exact time.
    moment = named or recorded
    if moment is None:
        try:
            moment = datetime.datetime.fromtimestamp(mtime).replace(microsecond=0)
        except (OSError, OverflowError, ValueError):
            moment = datetime.datetime(1970, 1, 1)
    return Taken(moment, camera)
