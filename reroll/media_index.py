"""A SQLite index of the source folder, so picking photos never has to walk the disk."""

import os
import random
import sqlite3
from contextlib import contextmanager

from reroll.dates import when_taken
from reroll.media_types import media_kind

# Raise this when the table changes. The index is rebuilt from the source folder.
_VERSION = 2
_SCHEMA = """
CREATE TABLE IF NOT EXISTS media (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    root TEXT NOT NULL,
    rel_path TEXT NOT NULL,
    name TEXT NOT NULL,
    size INTEGER NOT NULL,
    mtime_ns INTEGER NOT NULL,
    camera TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    taken_on TEXT NOT NULL,
    kind TEXT NOT NULL,
    UNIQUE (root, rel_path)
);
CREATE INDEX IF NOT EXISTS media_by_day ON media (root, taken_on, kind);
"""
_UPSERT = """
INSERT INTO media (root, rel_path, name, size, mtime_ns, camera, recorded_at, taken_on, kind)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (root, rel_path) DO UPDATE SET
    size = excluded.size, mtime_ns = excluded.mtime_ns,
    camera = excluded.camera, recorded_at = excluded.recorded_at,
    taken_on = excluded.taken_on, kind = excluded.kind
"""
_SKIPPED_FOLDERS = {"$recycle.bin", "system volume information"}
_BATCH_PREFIXES = ("STAGED_", "POSTED_")
_WRITE_EVERY = 500


class SourceUnavailable(Exception):
    """The source folder is missing, usually because its drive is disconnected."""


class ScanCancelled(Exception):
    pass


class MediaIndex:
    def __init__(self, db_path):
        self.db_path = str(db_path)
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            if db.execute("PRAGMA user_version").fetchone()[0] != _VERSION:
                db.execute("DROP TABLE IF EXISTS media")
                db.execute(f"PRAGMA user_version = {_VERSION}")
            db.executescript(_SCHEMA)

    @contextmanager
    def _connect(self):
        # One connection per operation keeps this safe to use from several threads.
        db = sqlite3.connect(self.db_path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def scan(self, source_dir, on_progress=None, cancelled=None):
        """Bring the index up to date. Only new or changed files are read."""
        root = root_key(source_dir)
        if not os.path.isdir(source_dir):
            raise SourceUnavailable(source_dir)

        with self._connect() as db:
            known = {
                row["rel_path"]: (row["size"], row["mtime_ns"])
                for row in db.execute(
                    "SELECT rel_path, size, mtime_ns FROM media WHERE root = ?", (root,)
                )
            }

        seen, unreadable, pending = set(), [], []
        checked = changed = 0
        for entry, rel_path in _walk(source_dir, unreadable):
            if cancelled and cancelled():
                raise ScanCancelled()
            checked += 1
            if on_progress and checked % 100 == 0:
                on_progress(checked)
            kind = media_kind(entry.name)
            if kind is None:
                continue
            seen.add(rel_path)
            try:
                stat = entry.stat()
            except OSError:
                continue
            if known.get(rel_path) == (stat.st_size, stat.st_mtime_ns):
                continue
            taken = when_taken(entry.path, entry.name, stat.st_mtime, kind)
            recorded_at = taken.at.isoformat()
            pending.append(
                (root, rel_path, entry.name, stat.st_size, stat.st_mtime_ns,
                 taken.camera, recorded_at, recorded_at[:10], kind)
            )  # fmt: skip
            changed += 1
            if len(pending) >= _WRITE_EVERY:
                self._write(pending)
                pending = []
        self._write(pending)

        # A drive unplugged mid-scan looks like an empty folder. Don't forget its files.
        if not os.path.isdir(source_dir) or "" in unreadable:
            raise SourceUnavailable(source_dir)
        missing = [
            (root, path)
            for path in known.keys() - seen
            if not any(path.startswith(folder + os.sep) for folder in unreadable)
        ]
        with self._connect() as db:
            db.executemany("DELETE FROM media WHERE root = ? AND rel_path = ?", missing)
        if on_progress:
            on_progress(checked)
        return {"checked": checked, "media": len(seen), "changed": changed, "removed": len(missing)}

    def _write(self, rows):
        if rows:
            with self._connect() as db:
                db.executemany(_UPSERT, rows)

    def correct_clocks(self, source_dir, corrections):
        """Sort each camera's files by recorded time plus its correction in hours."""
        root = root_key(source_dir)
        with self._connect() as db:
            db.execute("UPDATE media SET taken_on = date(recorded_at) WHERE root = ?", (root,))
            db.executemany(
                "UPDATE media SET taken_on = date(recorded_at, ?) WHERE root = ? AND camera = ?",
                [(f"{hours:+} hours", root, camera) for camera, hours in corrections.items()],
            )

    def cameras(self, source_dir):
        """List each camera with its number of files and its newest photo (or video)."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, name, kind, camera, recorded_at, total FROM ("
                " SELECT *, COUNT(*) OVER (PARTITION BY camera) AS total, ROW_NUMBER() OVER"
                " (PARTITION BY camera ORDER BY kind, recorded_at DESC, id) AS position"
                " FROM media WHERE root = ? AND camera != '') WHERE position = 1"
                " ORDER BY total DESC, camera",
                (root_key(source_dir),),
            )
            return [dict(row) for row in rows]

    def calendar(self, source_dir):
        """Return {"2024-01-31": number of files} for every day that has media."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT taken_on, COUNT(*) AS total FROM media WHERE root = ?"
                " GROUP BY taken_on ORDER BY taken_on",
                (root_key(source_dir),),
            )
            return {row["taken_on"]: row["total"] for row in rows}

    def pick(self, source_dir, day, kind="all", count=20, exclude_ids=(), skip=None):
        """Choose random media from one day. `skip(item)` can reject items, such as posted ones."""
        query = "SELECT * FROM media WHERE root = ? AND taken_on = ?"
        args = [root_key(source_dir), day]
        if kind != "all":
            query += " AND kind = ?"
            args.append(kind)
        with self._connect() as db:
            rows = [dict(row) for row in db.execute(query, args)]
        excluded = set(exclude_ids)
        pool = [
            row for row in rows if row["id"] not in excluded and not (skip and skip(row))
        ]
        return random.sample(pool, min(max(count, 0), len(pool)))

    def get(self, source_dir, media_id):
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM media WHERE root = ? AND id = ?", (root_key(source_dir), media_id)
            ).fetchone()
        return dict(row) if row else None


def root_key(source_dir):
    return os.path.normcase(os.path.abspath(source_dir))


def _walk(source_dir, unreadable):
    """Yield (entry, relative path) for every file. Folders that can't be read are recorded."""
    folders = [""]
    while folders:
        folder = folders.pop()
        try:
            with os.scandir(os.path.join(source_dir, folder)) as entries:
                for entry in entries:
                    rel_path = os.path.join(folder, entry.name)
                    if entry.is_dir(follow_symlinks=False):
                        if not _is_skipped(entry.name):
                            folders.append(rel_path)
                    elif not entry.name.startswith("."):
                        yield entry, rel_path
        except OSError:
            unreadable.append(folder)


def _is_skipped(name):
    return (
        name.startswith(".")
        or name.lower() in _SKIPPED_FOLDERS
        or name.startswith(_BATCH_PREFIXES)
    )
