"""Compare the original full-folder reroll with the indexed one on generated files.

Usage: python scripts/benchmark.py [number of files]
"""

import datetime
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reroll.media_index import MediaIndex  # noqa: E402

DAYS = 365
TARGET = "2024-01-01"


def create_files(root, total):
    start = datetime.date(2024, 1, 1)
    for number in range(total):
        day = start + datetime.timedelta(days=number % DAYS)
        folder = root / f"{day:%Y}" / f"{day:%m}"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"IMG_{day:%Y%m%d}_{number:06d}.jpg"
        path.touch()
        stamp = datetime.datetime.combine(day, datetime.time(12)).timestamp()
        os.utime(path, (stamp, stamp))


def original_search(root):
    """The search the first version ran on every reroll."""
    found = []
    for folder, _, files in os.walk(root):
        for file in files:
            path = os.path.join(folder, file)
            modified = datetime.datetime.fromtimestamp(os.path.getmtime(path))
            if modified.date().isoformat() == TARGET:
                found.append(path)
    return found


def median_time(action, repeats):
    times = []
    for _ in range(repeats):
        started = time.perf_counter()
        action()
        times.append(time.perf_counter() - started)
    return statistics.median(times)


def main():
    total = int(sys.argv[1]) if len(sys.argv) > 1 else 20_000
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "source"
        create_files(source, total)
        index = MediaIndex(Path(folder) / "data" / "index.db")
        print(f"{total:,} files")
        print(f"Original reroll search: {median_time(lambda: original_search(source), 3) * 1000:9.1f} ms")
        print(f"First scan:             {median_time(lambda: index.scan(source), 1) * 1000:9.1f} ms")
        print(f"Later scan:             {median_time(lambda: index.scan(source), 3) * 1000:9.1f} ms")
        print(f"Reroll, all time:       {median_time(lambda: index.pick(source, None, spread=True), 10) * 1000:9.1f} ms")
        print(f"Indexed reroll:         {median_time(lambda: index.pick(source, TARGET), 50) * 1000:9.1f} ms")


if __name__ == "__main__":
    main()
