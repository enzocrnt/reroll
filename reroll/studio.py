"""The app's logic, independent of how it is displayed."""

import datetime
import os
import threading

from reroll import uploader
from reroll.batches import STAGED, UNCONFIRMED, BatchError, BatchStore
from reroll.config import Config, ConfigError
from reroll.history import PostHistory, fingerprint
from reroll.media_index import MediaIndex, ScanCancelled, SourceUnavailable
from reroll.media_types import HEIC_SUPPORTED, MAX_BATCH_SIZE
from reroll.thumbnails import thumbnail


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
        self._scan = {"running": False, "checked": 0, "error": "", "completed": 0}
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

    # Media index

    def start_scan(self):
        """Update the index in the background. A newer scan replaces an older one."""
        self._require_folders(destination=False)
        with self._lock:
            self._scan_number += 1
            number = self._scan_number
            self._scan.update(running=True, checked=0, error="")
        threading.Thread(target=self._run_scan, args=(number, self.config.source_dir), daemon=True).start()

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
            print(f"[Scan] {type(problem).__name__}: {problem}")
            error = "The scan stopped unexpectedly. Try Rescan."
        with self._lock:
            if is_current():
                self._scan.update(running=False, error=error, completed=self._scan["completed"] + 1)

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

    def pick(self, day, kind="all", count=MAX_BATCH_SIZE, exclude_ids=(), include_posted=False):
        """Pick random media for a day. This only reads the index, never the source folder."""
        self._require_folders(destination=False)
        _check_day(day)
        if kind not in ("all", "photo", "video"):
            raise StudioError("Choose all media, photos, or videos.")
        posted = set() if include_posted else self.history.all()
        items = self.index.pick(
            self.config.source_dir,
            day,
            kind,
            min(int(count), MAX_BATCH_SIZE),
            exclude_ids,
            skip=lambda item: fingerprint(item["name"], item["size"]) in posted,
        )
        return [{key: item[key] for key in ("id", "name", "kind")} for item in items]

    def media_file(self, media_id):
        """Return (source folder, relative path) for serving an original file."""
        item = self.index.get(self.config.source_dir, media_id)
        return (self.config.source_dir, item["rel_path"]) if item else None

    def thumbnail(self, media_id):
        item = self.index.get(self.config.source_dir, media_id)
        if not item or item["kind"] != "photo":
            return None
        source = os.path.join(self.config.source_dir, item["rel_path"])
        return thumbnail(self.thumbnail_dir, source, item["id"], item["mtime_ns"])

    # Batches

    def _batches(self):
        self._require_folders(source=False)
        return BatchStore(self.config.destination_dir)

    def batches(self):
        return self._batches().list_staged()

    def create_batch(self, day, media_ids):
        self._require_folders()
        _check_day(day)
        items = [self.index.get(self.config.source_dir, media_id) for media_id in media_ids]
        if None in items or len(set(media_ids)) != len(media_ids):
            raise StudioError("The selection is out of date. Reroll and try again.")
        return self._batches().create(
            day,
            [
                {
                    "path": os.path.join(self.config.source_dir, item["rel_path"]),
                    "name": item["name"],
                    "size": item["size"],
                }
                for item in items
            ],
        )

    def save_caption(self, key, caption):
        self._batches().save_caption(key, str(caption))

    def remove_batch(self, key):
        self._require_idle(key)
        self._batches().remove(key)

    def mark_posted(self, key):
        self._require_idle(key)
        self._finish_posted(self._batches(), key)

    def batch_folder(self, key):
        return self._batches().path(key)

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
        try:
            result, message = self._upload(
                paths,
                batch["caption"],
                self.profile_dir,
                on_progress=lambda text: self._upload_status.update(message=text),
                # Saved before Share is clicked, so a crash can't make a sent post look unsent.
                on_submit=lambda: store.mark_unconfirmed(key),
            )
            if result == uploader.POSTED:
                self._finish_posted(store, key)
            elif result == uploader.FAILED and batch["status"] == STAGED:
                store.mark_staged(key)
        except Exception as error:
            print(f"[Upload] {type(error).__name__}: {error}")
            result, message = UNCONFIRMED, "The upload stopped unexpectedly. Check your profile before trying again."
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

    def _require_idle(self, key):
        if self._upload_status["running"] and self._upload_status["key"] == key:
            raise StudioError("This batch is uploading.")


def _check_day(day):
    try:
        datetime.date.fromisoformat(day)
    except (TypeError, ValueError):
        raise StudioError("Choose a valid date.") from None
