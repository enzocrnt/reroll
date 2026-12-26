"""Remembers which files were posted, so rerolls can leave them out."""

import os
import sqlite3
from contextlib import closing


def fingerprint(name, size):
    """Name and size still match after a file is moved or the drive letter changes."""
    return f"{name.lower()}|{size}"


class PostHistory:
    def __init__(self, db_path):
        self.db_path = str(db_path)
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with closing(sqlite3.connect(self.db_path)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS posted_media ("
                "fingerprint TEXT PRIMARY KEY, posted_at TEXT DEFAULT CURRENT_TIMESTAMP)"
            )

    def add(self, fingerprints):
        with closing(sqlite3.connect(self.db_path, timeout=30)) as db, db:
            db.executemany(
                "INSERT OR IGNORE INTO posted_media (fingerprint) VALUES (?)",
                [(value,) for value in fingerprints],
            )

    def all(self):
        with closing(sqlite3.connect(self.db_path, timeout=30)) as db:
            return {row[0] for row in db.execute("SELECT fingerprint FROM posted_media")}
