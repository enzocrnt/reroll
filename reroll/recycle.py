"""Moves folders to the Recycle Bin or Trash, and refuses when that would delete them for good.

Windows deletes some folders permanently, without an error, instead of recycling them.
"""

import os
import sys

from send2trash import send2trash

_LONGEST_PATH = 259  # Windows can't recycle anything longer.
_FIXED_DRIVE = 3


class CannotRecycle(Exception):
    """The reason, written to fit after "because"."""


def recycle(folder):
    if sys.platform == "win32":
        _check_windows(os.path.abspath(folder))
    send2trash(folder)


def _check_windows(folder):
    files = [os.path.join(root, name) for root, folders, names in os.walk(folder) for name in folders + names]
    if max(map(len, [folder, *files])) > _LONGEST_PATH:
        raise CannotRecycle("a file's path is too long")
    drive = os.path.splitdrive(folder)[0]
    limit, turned_off = _bin_settings(drive + "\\")
    if turned_off:
        raise CannotRecycle(f"the Recycle Bin is turned off for {drive}")
    if limit is not None and sum(map(os.path.getsize, files)) > limit:
        raise CannotRecycle(f"it's larger than the Recycle Bin on {drive}")


def _bin_settings(drive):
    """Return (size limit in bytes or None, whether deleting skips the bin) for a drive."""
    import ctypes
    import winreg

    kernel = ctypes.windll.kernel32
    if kernel.GetDriveTypeW(drive) != _FIXED_DRIVE:
        return None, True  # USB sticks and network folders have no Recycle Bin.
    volume = ctypes.create_unicode_buffer(60)
    kernel.GetVolumeNameForVolumeMountPointW(drive, volume, 60)
    name = volume.value.removeprefix("\\\\?\\Volume").rstrip("\\")
    path = rf"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket\Volume\{name}"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            return winreg.QueryValueEx(key, "MaxCapacity")[0] * 1024 * 1024, bool(winreg.QueryValueEx(key, "NukeOnDelete")[0])
    except OSError:
        return None, False  # Windows writes these settings the first time the drive's bin is used.
