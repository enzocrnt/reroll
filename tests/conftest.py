import datetime
import os
import shutil
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def keep_recycle_bin_clean(monkeypatch):
    """Tests delete their own batches directly instead of filling the real Recycle Bin."""
    monkeypatch.setattr("reroll.batches.recycle", shutil.rmtree)


@pytest.fixture
def make_media():
    """Create a small file with a known modified date. Photos are real images."""

    def make(path, day="2024-01-01", exif_day=None, color="navy", camera=None, time="12:00:00"):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".heic", ".webp", ".avif", ".tif", ".bmp", ".jfif"}:
            exif = Image.Exif()
            if exif_day:
                exif.get_ifd(0x8769)[0x9003] = exif_day.replace("-", ":") + " " + time
            if camera:
                exif[0x0110] = camera
            Image.new("RGB", (64, 48), color).save(path, exif=exif)
        else:
            path.write_bytes(b"not a real video " + path.name.encode())
        stamp = datetime.datetime.fromisoformat(day + "T12:00:00").timestamp()
        os.utime(path, (stamp, stamp))
        return path

    return make


def pytest_terminal_summary(terminalreporter):
    """On GitHub, show why a test failed on the run's page, not only in its log."""
    if os.environ.get("GITHUB_ACTIONS"):
        for report in terminalreporter.stats.get("failed", []) + terminalreporter.stats.get("error", []):
            # Keep the failing lines and errors, without Chrome's long list of addresses.
            lines = [line for line in report.longreprtext.splitlines() if line[:1] in ">E" or ".py:" in line]
            reason = "\n".join(line for line in lines if " 0x" not in line)[-1500:].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
            terminalreporter.write_line(f"::error title={report.nodeid.split('::')[-1]}::{reason}")
