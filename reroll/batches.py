"""Batches of prepared files, stored as plain folders in the destination.

STAGED_01-31-2024 is waiting to be posted. POSTED_01-31-2024 has been posted.
"""

import datetime
import json
import os
import re
import shutil
import tempfile

from PIL import Image, ImageOps
from send2trash import send2trash

from reroll.history import fingerprint
from reroll.media_types import HEIC_EXTENSIONS, MAX_BATCH_SIZE, MEDIA_EXTENSIONS, extension

STAGED, UNCONFIRMED, POSTED = "staged", "unconfirmed", "posted"

_CAPTION_FILE = "caption.txt"
_DETAILS_FILE = "batch.json"
_STAGED_KEY = re.compile(r"^STAGED_(\d{2}-\d{2}-\d{4})(?:_\d+)?$")
_POSTED_KEY = re.compile(r"^POSTED_\d{2}-\d{2}-\d{4}(?:_\d+)?$")
_ORDER_PREFIX = re.compile(r"^\d{2}_")
_MONTHS = "Jan. Feb. Mar. Apr. May Jun. Jul. Aug. Sept. Oct. Nov. Dec.".split()


class BatchError(Exception):
    """A problem the user can act on. The message is shown in the app."""


def default_caption(day):
    date = datetime.date.fromisoformat(day)
    return f"{_MONTHS[date.month - 1]} {date.day}, {date.year}"


class BatchStore:
    def __init__(self, folder):
        self.folder = str(folder)

    def create(self, day, items):
        """Copy `items` ({"path", "name", "size"}) into a new staged batch, in order."""
        if not 1 <= len(items) <= MAX_BATCH_SIZE:
            raise BatchError(f"A batch needs 1 to {MAX_BATCH_SIZE} files.")
        missing = [item["name"] for item in items if not os.path.isfile(item["path"])]
        if missing:
            raise BatchError(f"{len(missing)} selected file(s) no longer exist. Rescan and try again.")

        # Build in a temporary folder so a failed copy never looks like a finished batch.
        building = tempfile.mkdtemp(prefix=".building-", dir=self.folder)
        try:
            for position, item in enumerate(items):
                _copy_for_upload(item, building, position)
            _write_text(os.path.join(building, _CAPTION_FILE), default_caption(day))
            _write_details(
                building,
                {
                    "status": STAGED,
                    "files": [fingerprint(item["name"], item["size"]) for item in items],
                },
            )
            date = datetime.date.fromisoformat(day).strftime("%m-%d-%Y")
            key = self._free_key(date)
            os.rename(building, os.path.join(self.folder, key))
        except BaseException:
            shutil.rmtree(building, ignore_errors=True)
            raise
        return self.get(key)

    def list_staged(self):
        batches = []
        for name in sorted(os.listdir(self.folder)):
            if not _STAGED_KEY.match(name) or not os.path.isdir(os.path.join(self.folder, name)):
                continue
            batch = self.get(name)
            if batch["status"] == POSTED:  # Posted earlier, but the folder was in use then.
                self._rename_to_posted(name)
            else:
                batches.append(batch)
        return batches

    def get(self, key):
        path = self.path(key)
        date = datetime.datetime.strptime(_STAGED_KEY.match(key)[1], "%m-%d-%Y").date()
        try:
            with open(os.path.join(path, _CAPTION_FILE), encoding="utf-8") as file:
                caption = file.read()
        except OSError:
            caption = default_caption(date.isoformat())
        return {
            "key": key,
            "day": date.isoformat(),
            "count": len(self.media_paths(key)),
            "caption": caption,
            "status": _read_details(path).get("status", STAGED),
        }

    def path(self, key):
        """Return a batch's folder. Only real batch names are accepted, never other paths."""
        if not isinstance(key, str) or not _STAGED_KEY.match(key):
            raise BatchError("That batch name isn't valid.")
        path = os.path.join(self.folder, key)
        if not os.path.isdir(path):
            raise BatchError("That batch no longer exists.")
        return path

    def media_paths(self, key):
        path = self.path(key)
        return [
            os.path.join(path, name)
            for name in sorted(os.listdir(path))
            if extension(name) in MEDIA_EXTENSIONS | {".avi", ".mkv", ".webm"}
        ]

    def save_caption(self, key, caption):
        _write_text(os.path.join(self.path(key), _CAPTION_FILE), caption)

    def remove(self, key):
        """Send a batch to the Recycle Bin / Trash."""
        send2trash(self.path(key))

    def mark_unconfirmed(self, key):
        self._set_status(key, UNCONFIRMED)

    def mark_staged(self, key):
        self._set_status(key, STAGED)

    def mark_posted(self, key):
        """Record a batch as posted and return the fingerprints of its original files."""
        path = self.path(key)
        files = _read_details(path).get("files") or _fingerprints(path)
        # Save the status first: if the rename fails, the batch still can't be posted twice.
        self._set_status(key, POSTED)
        self._rename_to_posted(key)
        return files

    def posted_fingerprints(self):
        """Fingerprints from every posted batch, including ones made by older versions."""
        found = set()
        for name in os.listdir(self.folder):
            path = os.path.join(self.folder, name)
            if _POSTED_KEY.match(name) and os.path.isdir(path):
                found.update(_read_details(path).get("files") or _fingerprints(path))
        return found

    def _set_status(self, key, status):
        path = self.path(key)
        details = _read_details(path)
        details.setdefault("files", _fingerprints(path))
        details["status"] = status
        _write_details(path, details)

    def _rename_to_posted(self, key):
        date = _STAGED_KEY.match(key)[1]
        try:
            number = 0
            while True:
                target = os.path.join(self.folder, f"POSTED_{date}" + (f"_{number}" if number else ""))
                if not os.path.exists(target):
                    os.rename(os.path.join(self.folder, key), target)
                    return
                number += 1
        except OSError:
            pass  # The folder is open somewhere. list_staged() tries again later.

    def _free_key(self, date):
        number = 0
        while True:
            suffix = f"{date}_{number}" if number else date
            if not any(
                os.path.exists(os.path.join(self.folder, prefix + suffix))
                for prefix in ("STAGED_", "POSTED_")
            ):
                return f"STAGED_{suffix}"
            number += 1


def _copy_for_upload(item, folder, position):
    stem, ext = os.path.splitext(item["name"])
    if ext.lower() not in HEIC_EXTENSIONS:
        shutil.copy2(item["path"], os.path.join(folder, f"{position:02d}_{item['name']}"))
        return
    with Image.open(item["path"]) as image:
        icc_profile = image.info.get("icc_profile")
        photo = ImageOps.exif_transpose(image).convert("RGB")
    photo.save(
        os.path.join(folder, f"{position:02d}_{stem}.jpg"), "JPEG", quality=95, icc_profile=icc_profile
    )


def _fingerprints(path):
    return [
        fingerprint(_ORDER_PREFIX.sub("", name), os.path.getsize(os.path.join(path, name)))
        for name in sorted(os.listdir(path))
        if name not in (_CAPTION_FILE, _DETAILS_FILE)
    ]


def _read_details(path):
    try:
        with open(os.path.join(path, _DETAILS_FILE), encoding="utf-8") as file:
            details = json.load(file)
        return details if isinstance(details, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_details(path, details):
    _write_text(os.path.join(path, _DETAILS_FILE), json.dumps(details, indent=2))


def _write_text(path, text):
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8", newline="\n") as file:
        file.write(text)
    os.replace(temporary, path)
