"""Which files the app works with, and how each one is treated."""

import os

from PIL import Image, ImageFile, features

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HEIC_SUPPORTED = True
except ImportError:
    HEIC_SUPPORTED = False

# A photo that was cut off while copying still shows the part that's there, and large panoramas open.
ImageFile.LOAD_TRUNCATED_IMAGES = True
Image.MAX_IMAGE_PIXELS = 500_000_000

HEIC_EXTENSIONS = frozenset({".heic", ".heif"})
# Instagram doesn't take these, so they're saved to the queue as JPEGs.
CONVERTED_EXTENSIONS = HEIC_EXTENSIONS | {".webp", ".tif", ".tiff", ".bmp", ".jfif"}
if features.check("avif"):
    CONVERTED_EXTENSIONS |= {".avif"}
PHOTO_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png"}) | CONVERTED_EXTENSIONS
VIDEO_EXTENSIONS = frozenset({".mp4", ".mov"})
MEDIA_EXTENSIONS = PHOTO_EXTENSIONS | VIDEO_EXTENSIONS
UPLOAD_EXTENSIONS = MEDIA_EXTENSIONS - (CONVERTED_EXTENSIONS - HEIC_EXTENSIONS)

MAX_BATCH_SIZE = 20


def extension(name):
    return os.path.splitext(name)[1].lower()


def to_rgb(image):
    """Convert a photo to RGB. Pillow would turn 16-bit grayscale photos white."""
    if image.mode.startswith("I"):
        image = image.point(lambda value: value / 256).convert("L")
    return image.convert("RGB")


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
