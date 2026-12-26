"""Which files the app works with, and how each one is treated."""

import os

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HEIC_SUPPORTED = True
except ImportError:
    HEIC_SUPPORTED = False

HEIC_EXTENSIONS = frozenset({".heic", ".heif"})
PHOTO_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png"}) | HEIC_EXTENSIONS
VIDEO_EXTENSIONS = frozenset({".mp4", ".mov"})
MEDIA_EXTENSIONS = PHOTO_EXTENSIONS | VIDEO_EXTENSIONS

MAX_BATCH_SIZE = 20


def extension(name):
    return os.path.splitext(name)[1].lower()


def kind_of(name):
    """Return "photo" or "video" for a file that is already in a batch."""
    return "photo" if extension(name) in PHOTO_EXTENSIONS else "video"


def media_kind(name):
    """Return "photo", "video", or None when the file can't be used."""
    ext = extension(name)
    if ext in VIDEO_EXTENSIONS:
        return "video"
    if ext in HEIC_EXTENSIONS and not HEIC_SUPPORTED:
        return None
    return "photo" if ext in PHOTO_EXTENSIONS else None
