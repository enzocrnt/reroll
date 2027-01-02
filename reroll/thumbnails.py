"""Small cached previews, so the grid never loads full-size photos."""

import os
import tempfile
import threading

from PIL import Image, ImageOps

from reroll.media_types import to_rgb

SMALL, LARGE = (480, 480), (1440, 1440)
_ORIENTATION = 0x0112
_MP_ENTRIES = 0xB002

# Two requests for one photo must not write the same file at once: Windows refuses that.
_locks = [threading.Lock() for _ in range(64)]


def thumbnail(cache_dir, source_path, name, size=SMALL):
    """Return the path of a cached JPEG preview, creating it when needed."""
    target = os.path.join(cache_dir, f"{name}.jpg" if size == SMALL else f"{name}_large.jpg")
    with _locks[hash(target) % len(_locks)]:
        if not os.path.exists(target):
            _create(source_path, target, size)
    return target


def _create(source_path, target, size):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with Image.open(source_path) as image:
        orientation = image.getexif().get(_ORIENTATION)
        _use_embedded_preview(image, size)
        image.draft("RGB", size)  # Lets JPEGs decode at a reduced size, which is much faster.
        preview = to_rgb(image)
    preview.thumbnail(size)
    if orientation:
        # The embedded preview may not carry the rotation, so apply the main photo's.
        preview.getexif()[_ORIENTATION] = orientation
        preview = ImageOps.exif_transpose(preview)
    handle, temporary = tempfile.mkstemp(suffix=".tmp", dir=os.path.dirname(target))
    try:
        with os.fdopen(handle, "wb") as file:
            preview.save(file, "JPEG", quality=82)
        os.replace(temporary, target)
    except BaseException:
        os.unlink(temporary)
        raise


def _use_embedded_preview(image, size):
    """Many cameras store a smaller copy after the photo. Using it avoids reading the whole file."""
    if image.format != "MPO":
        return
    try:
        for frame, entry in enumerate(image.mpinfo[_MP_ENTRIES]):
            if entry["Attribute"]["MPType"].startswith("Large Thumbnail"):
                image.seek(frame)
                if max(image.size) >= max(size):
                    return
    except Exception:
        pass
    image.seek(0)
