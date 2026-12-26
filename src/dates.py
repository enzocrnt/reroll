"""Work out the day a photo or video was taken."""

import datetime
import re

from PIL import Image

# IMG_20240101_120000, PXL_20240101120000, Screenshot_2024-01-01-12-00-00, IMG-20240101-WA0001
_FILENAME_DATE = re.compile(
    r"(?<!\d)((?:19|20)\d{2})([-_.]?)(0[1-9]|1[0-2])\2(0[1-9]|[12]\d|3[01])(?=\D|$|\d{6}(?!\d)|\d{9}(?!\d))"
)
_EXIF_IFD = 0x8769
_DATE_TIME_ORIGINAL = 0x9003
_EARLIEST_YEAR = 1990


def _valid_date(year, month, day):
    try:
        date = datetime.date(int(year), int(month), int(day))
    except ValueError:
        return None
    tomorrow = datetime.date.today() + datetime.timedelta(days=1)
    return date if date.year >= _EARLIEST_YEAR and date <= tomorrow else None


def date_from_filename(name):
    for match in _FILENAME_DATE.finditer(name):
        date = _valid_date(match[1], match[3], match[4])
        if date:
            return date
    return None


def date_from_exif(path):
    try:
        with Image.open(path) as image:
            value = image.getexif().get_ifd(_EXIF_IFD).get(_DATE_TIME_ORIGINAL)
        return _valid_date(*str(value)[:10].split(":")) if value else None
    except Exception:  # Damaged images raise many different errors; fall back to the file date.
        return None


def date_taken(path, name, mtime, is_photo):
    """Prefer the filename, then photo metadata, then the file's modified time.

    Modified time comes last because copying files between devices often resets it.
    """
    date = date_from_filename(name)
    if date is None and is_photo:
        date = date_from_exif(path)
    if date is None:
        try:
            date = datetime.date.fromtimestamp(mtime)
        except (OSError, OverflowError, ValueError):
            date = datetime.date(1970, 1, 1)
    return date.isoformat()
