"""The app's logic, independent of how it is displayed."""

import datetime
import hashlib
import os
import tempfile
import threading

from reroll import crop, uploader
from reroll.activity import note
from reroll.batches import STAGED, UNCONFIRMED, BatchError, BatchStore
from reroll.config import Config, ConfigError
from reroll.history import PostHistory, fingerprint
from reroll.media_index import MediaIndex, ScanCancelled, SourceUnavailable
from reroll.media_types import HEIC_SUPPORTED, MAX_BATCH_SIZE, kind_of
from reroll.thumbnails import SMALL, thumbnail

PERIODS = {"day", "range", "days", "month", "year", "all", "anniversary"}
_COPY = "copy:"


class StudioError(Exception):
    """A problem the user can act on. The message is shown in the app."""


USER_ERRORS = (StudioError, BatchError, ConfigError)


class Studio:
    def __init__(self, data_dir, demo=False, upload=uploader.upload_carousel):
        self.demo = demo
        self.data_dir = str(data_dir)
        database = os.path.join(self.data_dir, "database")
        self.config = Config(os.path.join(self.data_dir, "config.json"))
        self.index = MediaIndex(os.path.join(database, "index.db"))
        self.history = PostHistory(os.path.join(database, "history.db"))
        self.thumbnail_dir = os.path.join(database, "thumbnails")
        self.profile_dir = os.path.join(database, "selenium_chrome_profile")
        self._upload = upload
        self._lock = threading.Lock()
        self._scan_number = 0
        self._missing = set()  # Files that already caused a scan, so one that stays missing can't repeat it.
        self._scan = {"running": False, "checked": 0, "error": "", "completed": 0, "finishedAt": ""}
        self._upload_status = {"running": False, "key": "", "message": "", "result": ""}

    # Folders

    def state(self):
        return {
            "demo": self.demo,
            "canPost": not self.demo,
            "configured": self.config.is_complete,
            "source": self.config.source_dir,
            "destination": self.config.destination_dir,
            "sourceConnected": os.path.isdir(self.config.source_dir),
            "destinationConnected": os.path.isdir(self.config.destination_dir),
            "heicSupported": HEIC_SUPPORTED,
            "maxBatchSize": MAX_BATCH_SIZE,
            "preferences": self.config.preferences,
            "scan": self.scan_status(),
        }

    def save_folders(self, source, destination):
        if self.demo:
            raise StudioError("Folders can't be changed in demo mode.")
        if self._upload_status["running"]:
            raise StudioError("Wait for the current upload to finish first.")
        self.config.update(source, destination)
        self.start_scan()
        return self.state()

    def save_preferences(self, preferences):
        self.config.update_preferences(preferences)

    # Media index

    def start_scan(self):
        """Update the index in the background. A newer scan replaces an older one."""
        self._require_folders(destination=False)
        with self._lock:
            self._scan_number += 1
            number = self._scan_number
            self._scan.update(running=True, checked=0, error="")
        threading.Thread(target=self._run_scan, args=(number, self.config.source_dir), daemon=True).start()

    def _scan_for(self, missing):
        """Look for files that were moved or deleted since the last scan."""
        with self._lock:
            new = set(missing) - self._missing
            if not new or self._scan["running"] or not os.path.isdir(self.config.source_dir):
                return
            self._missing |= new
        self.start_scan()

    def _run_scan(self, number, source):
        def is_current():
            return number == self._scan_number

        def progress(checked):
            if is_current():
                self._scan["checked"] = checked

        error = ""
        try:
            self._import_posted_batches()
            self.index.scan(source, progress, cancelled=lambda: not is_current())
            self.index.correct_clocks(source, self.config.clock_corrections)
        except ScanCancelled:
            return
        except SourceUnavailable:
            error = "The source folder was disconnected during the scan."
        except Exception as problem:
            note(f"[Scan] {type(problem).__name__}: {problem}")
            error = "The scan stopped unexpectedly. Try Rescan."
        with self._lock:
            if is_current():
                self._scan.update(
                    running=False,
                    error=error,
                    completed=self._scan["completed"] + 1,
                    finishedAt=datetime.datetime.now().isoformat(timespec="seconds"),
                )
                note(error or f"Checked the source folder: {self._scan['checked']:,} files.")

    def _import_posted_batches(self):
        try:
            self.history.add(self._batches().posted_fingerprints())
        except (OSError, StudioError):
            pass  # The destination is disconnected; history already saved still applies.

    def scan_status(self):
        return dict(self._scan)

    def cameras(self):
        """Cameras found in the source, each with its clock correction in hours."""
        if not self.config.is_complete:
            return []
        corrections = self.config.clock_corrections
        return [
            {**camera, "hours": corrections.get(camera["camera"], 0)}
            for camera in self.index.cameras(self.config.source_dir)
        ]

    def save_clock_corrections(self, corrections):
        """Re-sort files by corrected time. Only the index changes, never the files."""
        self._require_folders(source=False, destination=False)
        # Keep corrections for cameras that aren't in this source folder.
        self.config.update_clock_corrections({**self.config.clock_corrections, **corrections})
        self.index.correct_clocks(self.config.source_dir, self.config.clock_corrections)

    def calendar(self):
        return self.index.calendar(self.config.source_dir) if self.config.is_complete else {}

    def day_covers(self, month):
        return self.index.covers(self.config.source_dir, month) if self.config.is_complete else {}

    def pick(self, days, kind="all", count=MAX_BATCH_SIZE, exclude_ids=(), include_posted=False, include_queued=False, spread=False, editing=None, avoid_ids=()):
        """Pick random media from one day, several days, or every day (None).

        This reads the index, and only looks in the source folder to leave out files that are no
        longer there. Files waiting in the queue are left out, except those of the batch being
        edited, unless `include_queued` is set.
        """
        self._require_folders(destination=False)
        for day in [days] if isinstance(days, str) else days or ():
            _check_day(day)
        if kind not in ("all", "photo", "video"):
            raise StudioError("Choose all media, photos, or videos.")
        used = set() if include_posted else self.history.all()
        if not include_queued and os.path.isdir(self.config.destination_dir):
            used |= self._batches().staged_fingerprints(except_key=editing)

        def choose(is_gone=lambda item: False):
            return self.index.pick(
                self.config.source_dir,
                days,
                kind,
                min(int(count), MAX_BATCH_SIZE),
                exclude_ids,
                skip=lambda item: fingerprint(item["name"], item["size"]) in used or is_gone(item),
                spread=spread,
                avoid_ids=avoid_ids,
            )

        items = choose()
        missing = [item["rel_path"] for item in items if not os.path.isfile(self._source_path(item))]
        if missing:
            self._scan_for(missing)
            items = choose(self._gone_from_source())
        return [self._describe(item) for item in items]

    def _source_path(self, item):
        return os.path.join(self.config.source_dir, item["rel_path"])

    def _gone_from_source(self):
        """Return a check for missing files that lists each folder once, instead of looking up every file."""
        names = {}

        def is_gone(item):
            folder = os.path.dirname(self._source_path(item))
            if folder not in names:
                try:
                    names[folder] = set(os.listdir(folder))
                except OSError:
                    names[folder] = set()
            return item["name"] not in names[folder]

        return is_gone

    def _describe(self, item):
        hours = self.config.clock_corrections.get(item["camera"], 0)
        taken = datetime.datetime.fromisoformat(item["recorded_at"]) + datetime.timedelta(hours=hours)
        return {"id": item["id"], "name": item["name"], "kind": item["kind"], "takenAt": taken.isoformat()}

    def posted_days(self):
        """Days with at least one photo that has been posted."""
        if not self.config.is_complete:
            return []
        posted = self.history.all()
        rows = self.index.fingerprint_rows(self.config.source_dir) if posted else []
        return sorted({row["taken_on"] for row in rows if fingerprint(row["name"], row["size"]) in posted})

    def media_file(self, media_id):
        """Return (source folder, relative path) for serving an original file."""
        item = self.index.get(self.config.source_dir, media_id)
        if item and not os.path.isfile(self._source_path(item)):
            self._scan_for([item["rel_path"]])
        return (self.config.source_dir, item["rel_path"]) if item else None

    def thumbnail(self, media_id, size=SMALL):
        item = self.index.get(self.config.source_dir, media_id)
        if not item or item["kind"] != "photo":
            return None
        try:
            return thumbnail(self.thumbnail_dir, self._source_path(item), f"{item['id']}_{item['mtime_ns']}", size)
        except FileNotFoundError:
            self._scan_for([item["rel_path"]])
            raise

    def batch_file(self, key, name):
        return self._batches().media_file(key, name)

    def batch_thumbnail(self, key, name, size=SMALL):
        path = self.batch_file(key, name)
        if not path or kind_of(name) != "photo":
            return None
        details = os.stat(path)
        identity = f"{path}|{details.st_size}|{details.st_mtime_ns}"
        return thumbnail(self.thumbnail_dir, path, "batch_" + hashlib.sha1(identity.encode()).hexdigest(), size)

    # Batches

    def _batches(self):
        self._require_folders(source=False)
        return BatchStore(self.config.destination_dir)

    def batches(self):
        return self._batches().list_staged()

    def posted_batches(self):
        return self._batches().list_posted()

    def create_batch(self, media_ids, caption=None, period=None, shape=None):
        self._require_folders()
        items = [self._indexed(media_id) for media_id in _check_unique(media_ids)]
        first_day = min((item["taken_on"] for item in items), default=datetime.date.today().isoformat())
        return self._batches().create(
            first_day,
            [self._to_copy(item) for item in items],
            None if caption is None else str(caption),
            _check_period(period),
            _check_shape(shape),
        )

    def batch_contents(self, key):
        """List a queued batch's files for editing, matched to the originals where possible.

        A file whose original can't be found is listed by its copy, as "copy:<file name>".
        """
        self._require_editable(key)
        by_path, by_print = {}, {}
        for row in self.index.fingerprint_rows(self.config.source_dir):
            by_path[row["rel_path"]] = row
            by_print.setdefault(fingerprint(row["name"], row["size"]), row)
        items, seen = [], set()
        for file in self._batches().contents(key):
            row = by_path.get(file["source"])
            if not row or fingerprint(row["name"], row["size"]) != file["fingerprint"]:
                row = by_print.get(file["fingerprint"])
            if row and row["id"] not in seen and os.path.isfile(os.path.join(self.config.source_dir, row["rel_path"])):
                seen.add(row["id"])
                item = self._describe(self.index.get(self.config.source_dir, row["id"]))
            else:
                item = {"id": _COPY + file["stored"], "name": file["name"], "kind": kind_of(file["name"]), "takenAt": ""}
            items.append({**item, "adjust": file["adjust"]})
        return items

    def update_batch(self, key, media_ids, period=None, shape=None):
        self._require_editable(key)
        store = self._batches()
        contents = store.contents(key)
        copies = {_COPY + file["stored"]: file for file in contents}
        adjust = {file["fingerprint"]: file["adjust"] for file in contents}
        items = [
            copies[media_id] if media_id in copies else self._to_copy(self._indexed(media_id))
            for media_id in _check_unique(media_ids)
        ]
        for item in items:  # A photo that stays keeps its framing.
            item.setdefault("adjust", adjust.get(fingerprint(item["name"], item["size"])))
        return store.update(key, items, _check_period(period), _check_shape(shape))

    def save_shape(self, key, shape):
        self._require_idle(key)
        self._batches().save_shape(key, _check_shape(shape))

    def save_adjustment(self, key, name, adjust):
        self._require_idle(key)
        store = self._batches()
        if store.get(key)["status"] != STAGED:
            raise StudioError("This batch may already be on Instagram, so it can't be edited.")
        try:
            store.save_adjustment(key, name, crop.clean(adjust))
        except ValueError as error:
            raise StudioError(str(error)) from error

    def photo_size(self, key, name):
        """The width of the full photo, which decides how far it can be zoomed."""
        path = self.batch_file(key, name)
        return list(crop.upright_size(path)) if path and kind_of(name) == "photo" else None

    def _indexed(self, media_id):
        item = self.index.get(self.config.source_dir, media_id)
        if not item:
            raise StudioError("The selection is out of date. Reroll and try again.")
        return item

    def _to_copy(self, item):
        return {
            "path": os.path.join(self.config.source_dir, item["rel_path"]),
            "name": item["name"],
            "size": item["size"],
            "source": item["rel_path"],
        }

    def save_caption(self, key, caption):
        self._batches().save_caption(key, str(caption))

    def remove_batch(self, key):
        self._require_idle(key)
        self._batches().remove(key)

    def mark_posted(self, key):
        self._require_idle(key)
        self._finish_posted(self._batches(), key)

    def batch_folder(self, key):
        return self._batches().path(key, posted=True)

    def _finish_posted(self, store, key):
        self.history.add(store.mark_posted(key))

    # Uploading

    def start_upload(self, key):
        if self.demo:
            raise StudioError("Uploading is turned off in demo mode.")
        store = self._batches()
        batch = store.get(key)
        paths = store.media_paths(key)
        try:
            uploader.check_upload(paths, batch["caption"])
        except uploader.UploadError as error:
            raise StudioError(str(error)) from error
        with self._lock:
            if self._upload_status["running"]:
                raise StudioError("Another batch is uploading. Wait for it to finish.")
            self._upload_status.update(running=True, key=key, message="Starting", result="")
        # Not a daemon thread: closing the app shouldn't cut off a post halfway.
        threading.Thread(target=self._run_upload, args=(store, batch, paths)).start()

    def _run_upload(self, store, batch, paths):
        key = batch["key"]
        folder = tempfile.TemporaryDirectory(prefix="reroll-post-", ignore_cleanup_errors=True)
        try:
            try:
                paths = store.files_to_post(key, folder.name)
            except Exception as error:
                note(f"[Upload] {type(error).__name__}: {error}")
                message = "A photo couldn't be cropped, so nothing was posted. Reset its adjustment and try again."
                self._upload_status.update(running=False, message=message, result=uploader.FAILED)
                return
            result, message = self._upload(
                paths,
                batch["caption"],
                self.profile_dir,
                shape=batch["shape"],
                on_progress=lambda text: self._upload_status.update(message=text),
                # Saved before Share is clicked, so a crash can't make a sent post look unsent.
                on_submit=lambda: store.mark_unconfirmed(key),
            )
            if result == uploader.POSTED:
                self._finish_posted(store, key)
            elif result == uploader.FAILED and batch["status"] == STAGED:
                store.mark_staged(key)
        except Exception as error:
            note(f"[Upload] {type(error).__name__}: {error}")
            result, message = UNCONFIRMED, "The upload stopped unexpectedly. Check your profile before trying again."
        finally:
            folder.cleanup()
        note(f"[Upload] {key}: {result}. {message}")
        self._upload_status.update(running=False, message=message, result=result)

    def upload_status(self):
        return dict(self._upload_status)

    # Checks

    def _require_folders(self, source=True, destination=True):
        if not self.config.is_complete:
            raise StudioError("Choose your source and destination folders first.")
        if source and not os.path.isdir(self.config.source_dir):
            raise StudioError("The source folder isn't available. Reconnect its drive or choose another folder.")
        if destination and not os.path.isdir(self.config.destination_dir):
            raise StudioError("The destination folder isn't available. Reconnect its drive or choose another folder.")

    def _require_editable(self, key):
        self._require_folders()
        self._require_idle(key)
        if self._batches().get(key)["status"] != STAGED:
            raise StudioError("This batch may already be on Instagram, so it can't be edited.")

    def _require_idle(self, key):
        if self._upload_status["running"] and self._upload_status["key"] == key:
            raise StudioError("This batch is uploading.")


def _check_unique(media_ids):
    if len(set(media_ids)) != len(media_ids):
        raise StudioError("The selection is out of date. Reroll and try again.")
    return media_ids


def _check_shape(shape):
    if shape is not None and shape not in uploader.SHAPES:
        raise StudioError("Choose one of the listed photo shapes.")
    return shape


def _check_period(period):
    """Periods are chosen and named by the interface. Only their format is checked here."""
    if period is None:
        return None
    if not isinstance(period, dict) or period.get("kind") not in PERIODS:
        raise StudioError("Choose a valid time period.")
    days = [str(day) for day in period.get("days") or ()]
    for day in days:
        _check_day(day)
    return {"kind": period["kind"], "days": days}


def _check_day(day):
    try:
        datetime.date.fromisoformat(day)
    except (TypeError, ValueError):
        raise StudioError("Choose a valid date.") from None
