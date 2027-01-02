"""Batches of prepared files, stored as plain folders in the destination.

STAGED_01-31-2024 is waiting to be posted. POSTED_01-31-2024 has been posted.
"""

import datetime
import json
import os
import re
import shutil
import tempfile
import time

from PIL import Image, ImageOps

from reroll import crop
from reroll.history import fingerprint
from reroll.media_types import CONVERTED_EXTENSIONS, MAX_BATCH_SIZE, MEDIA_EXTENSIONS, extension, kind_of, to_rgb
from reroll.recycle import CannotRecycle, recycle

STAGED, UNCONFIRMED, POSTED = "staged", "unconfirmed", "posted"

_CAPTION_FILE = "caption.txt"
_DETAILS_FILE = "batch.json"
_STAGED_KEY = re.compile(r"^STAGED_(\d{2}-\d{2}-\d{4})(?:_\d+)?$")
_POSTED_KEY = re.compile(r"^POSTED_\d{2}-\d{2}-\d{4}(?:_\d+)?$")
_KEY_DATE = re.compile(r"\d{2}-\d{2}-\d{4}")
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

    def create(self, day, items, caption=None, period=None, shape=None):
        """Copy `items` ({"path", "name", "size", "source"}) into a new staged batch, in order."""
        building = self._build(items, default_caption(day) if caption is None else caption, period, shape)
        try:
            key = self._free_key(datetime.date.fromisoformat(day).strftime("%m-%d-%Y"))
            os.rename(building, os.path.join(self.folder, key))
        except BaseException:
            shutil.rmtree(building, ignore_errors=True)
            raise
        return self.get(key)

    def update(self, key, items, period=None, shape=None):
        """Replace a batch's files. It stays exactly as it was unless every copy succeeds."""
        path = self.path(key)
        building = self._build(items, self.get(key)["caption"], period, shape)
        replaced = building + "-replaced"
        try:
            _rename(path, replaced)
            try:
                _rename(building, path)
            except OSError:
                _rename(replaced, path)
                raise
        except OSError as error:
            shutil.rmtree(building, ignore_errors=True)
            raise BatchError("The batch is open in another program. Close it and try again.") from error
        for name in os.listdir(replaced):  # Keep anything else the user put in the folder.
            if not _is_media(name) and name not in (_CAPTION_FILE, _DETAILS_FILE):
                shutil.move(os.path.join(replaced, name), os.path.join(path, name))
        shutil.rmtree(replaced, ignore_errors=True)
        return self.get(key)

    def _build(self, items, caption, period, shape):
        """Copy files into a temporary folder, so a failed copy never looks like a finished batch."""
        if not 1 <= len(items) <= MAX_BATCH_SIZE:
            raise BatchError(f"A batch needs 1 to {MAX_BATCH_SIZE} files.")
        missing = [item["name"] for item in items if not os.path.isfile(item["path"])]
        if missing:
            raise BatchError(f"{len(missing)} selected file(s) no longer exist. Rescan and try again.")

        building = tempfile.mkdtemp(prefix=".building-", dir=self.folder)
        try:
            for position, item in enumerate(items):
                _copy_for_upload(item, building, position)
            _write_text(os.path.join(building, _CAPTION_FILE), caption)
            _write_details(
                building,
                {
                    "status": STAGED,
                    "files": [item.get("fingerprint") or fingerprint(item["name"], item["size"]) for item in items],
                    "sources": [item.get("source", "") for item in items],
                    "adjust": [item.get("adjust") for item in items],
                    "period": period,
                    "shape": shape,
                },
            )
        except BaseException:
            shutil.rmtree(building, ignore_errors=True)
            raise
        return building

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

    def list_posted(self):
        """Posted batches, newest first."""
        names = [name for name in os.listdir(self.folder) if _POSTED_KEY.match(name)]
        batches = [self.get(name) for name in names if os.path.isdir(os.path.join(self.folder, name))]
        return sorted(batches, key=lambda batch: (batch["postedAt"] or batch["day"], batch["key"]), reverse=True)

    def get(self, key):
        path = self.path(key, posted=True)
        date = datetime.datetime.strptime(_KEY_DATE.search(key)[0], "%m-%d-%Y").date()
        details = _read_details(path)
        media = [os.path.basename(file) for file in self.media_paths(key)]
        adjust = _adjustments(details, media)
        try:
            with open(os.path.join(path, _CAPTION_FILE), encoding="utf-8") as file:
                caption = file.read()
        except OSError:
            caption = default_caption(date.isoformat())
        return {
            "key": key,
            "day": date.isoformat(),
            "count": len(media),
            "media": [{"name": name, "kind": kind_of(name), "adjust": adjust[name]} for name in media],
            "period": details.get("period"),
            "shape": details.get("shape"),
            "postedAt": details.get("posted_at", ""),
            "caption": caption,
            "status": details.get("status", STAGED),
        }

    def path(self, key, posted=False):
        """Return a batch's folder. Only real batch names are accepted, never other paths."""
        if not isinstance(key, str) or not (_STAGED_KEY.match(key) or posted and _POSTED_KEY.match(key)):
            raise BatchError("That batch name isn't valid.")
        path = os.path.join(self.folder, key)
        if not os.path.isdir(path):
            raise BatchError("That batch no longer exists.")
        return path

    def media_paths(self, key):
        path = self.path(key, posted=True)
        return [os.path.join(path, name) for name in sorted(os.listdir(path)) if _is_media(name)]

    def media_file(self, key, name):
        """Return one file of a batch, or None if the batch has no such file."""
        return next((path for path in self.media_paths(key) if os.path.basename(path) == name), None)

    def contents(self, key):
        """Each file with where it came from, so the batch can be edited."""
        details = _read_details(self.path(key))
        prints, sources = details.get("files") or [], details.get("sources") or []
        paths = self.media_paths(key)
        adjust = _adjustments(details, [os.path.basename(path) for path in paths])
        found = []
        for path in paths:
            stored = os.path.basename(path)
            name = _ORDER_PREFIX.sub("", stored)
            number = int(stored[:2]) if name != stored else len(prints)
            found.append(
                {
                    "path": path,
                    "stored": stored,
                    "name": name,
                    "size": os.path.getsize(path),
                    "fingerprint": prints[number] if number < len(prints) else fingerprint(name, os.path.getsize(path)),
                    "source": sources[number] if number < len(sources) else "",
                    "adjust": adjust[stored],
                }
            )
        return found

    def save_caption(self, key, caption):
        _write_text(os.path.join(self.path(key), _CAPTION_FILE), caption)

    def save_shape(self, key, shape):
        path = self.path(key)
        details = _read_details(path)
        details.setdefault("files", _fingerprints(path))
        details["shape"] = shape
        _write_details(path, details)

    def save_adjustment(self, key, name, adjust):
        """Remember how one photo is framed. The photo itself is only changed for the post."""
        path = self.path(key)
        media = [os.path.basename(file) for file in self.media_paths(key)]
        if name not in media or kind_of(name) != "photo":
            raise BatchError("That photo is no longer in this batch.")
        details = _read_details(path)
        details.setdefault("files", _fingerprints(path))
        saved = {**_adjustments(details, media), name: adjust}
        numbers = {_number(stored, position): stored for position, stored in enumerate(media)}
        details["adjust"] = [saved.get(numbers.get(number)) for number in range(max(numbers) + 1)]
        _write_details(path, details)

    def files_to_post(self, key, folder):
        """The batch's files in order. Adjusted photos are made in `folder`; the rest are used as they are."""
        batch, paths = self.get(key), self.media_paths(key)
        adjust = [item["adjust"] for item in batch["media"]]
        if not any(adjust):
            return paths
        first = (paths[0], adjust[0]) if batch["media"][0]["kind"] == "photo" else None
        ratio = crop.shape_ratio(batch["shape"], first)
        ready = []
        for path, change in zip(paths, adjust):
            if change:
                target = os.path.join(folder, os.path.splitext(os.path.basename(path))[0] + ".jpg")
                crop.render(path, target, change, ratio or change["ratio"])
                path = target
            ready.append(path)
        return ready

    def remove(self, key):
        """Send a batch to the Recycle Bin / Trash."""
        try:
            recycle(self.path(key))
        except CannotRecycle as error:
            raise BatchError(
                f"This batch can't go to the Recycle Bin because {error}, so nothing was removed. "
                "To delete it for good, choose Open folder and delete it there."
            ) from error

    def mark_unconfirmed(self, key):
        self._set_status(key, UNCONFIRMED)

    def mark_staged(self, key):
        self._set_status(key, STAGED)

    def mark_posted(self, key):
        """Record a batch as posted and return the fingerprints of its original files."""
        path = self.path(key)
        files = _read_details(path).get("files") or _fingerprints(path)
        # Save the status first: if the rename fails, the batch still can't be posted twice.
        self._set_status(key, POSTED, posted_at=datetime.datetime.now().isoformat(timespec="seconds"))
        self._rename_to_posted(key)
        return files

    def posted_fingerprints(self):
        """Fingerprints from every posted batch, including ones made by older versions."""
        return self._all_fingerprints(_POSTED_KEY)

    def staged_fingerprints(self, except_key=None):
        """Fingerprints of files that are already waiting in the queue."""
        return self._all_fingerprints(_STAGED_KEY, except_key)

    def _all_fingerprints(self, pattern, except_key=None):
        found = set()
        for name in os.listdir(self.folder):
            path = os.path.join(self.folder, name)
            if name != except_key and pattern.match(name) and os.path.isdir(path):
                found.update(_read_details(path).get("files") or _fingerprints(path))
        return found

    def _set_status(self, key, status, **changes):
        path = self.path(key)
        details = _read_details(path)
        details.setdefault("files", _fingerprints(path))
        details.update(changes, status=status)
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
    if ext.lower() not in CONVERTED_EXTENSIONS:
        shutil.copy2(item["path"], os.path.join(folder, f"{position:02d}_{item['name']}"))
        return
    with Image.open(item["path"]) as image:
        icc_profile = image.info.get("icc_profile")
        photo = to_rgb(ImageOps.exif_transpose(image))
    photo.save(
        os.path.join(folder, f"{position:02d}_{stem}.jpg"), "JPEG", quality=95, icc_profile=icc_profile
    )


def _number(stored, position):
    """A file's place in the batch's details. Its name starts with it, except in folders changed by hand."""
    return int(stored[:2]) if _ORDER_PREFIX.match(stored) else position


def _adjustments(details, media):
    saved = details.get("adjust") or []
    found = {}
    for position, name in enumerate(media):
        number = _number(name, position)
        try:
            found[name] = crop.clean(saved[number]) if number < len(saved) else None
        except ValueError:
            found[name] = None
    return found


def _is_media(name):
    return extension(name) in MEDIA_EXTENSIONS | {".avi", ".mkv", ".webm"}


def _rename(old, new):
    """Windows refuses while a preview is still being read, so try for a moment."""
    for attempt in range(10):
        try:
            return os.rename(old, new)
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.1)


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
