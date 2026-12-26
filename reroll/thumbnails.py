"""Small cached previews, so the grid never loads full-size photos."""

import os
import tempfile
import threading

from PIL import Image, ImageOps

_SIZE = (480, 480)
_ORIENTATION = 0x0112
_MP_ENTRIES = 0xB002

# Two requests for one photo must not write the same file at once: Windows refuses that.
_locks = [threading.Lock() for _ in range(64)]


def thumbnail(cache_dir, source_path, media_id, mtime_ns):
    """Return the path of a cached JPEG preview, creating it when needed."""
    target = os.path.join(cache_dir, f"{media_id}_{mtime_ns}.jpg")
    with _locks[media_id % len(_locks)]:
        if not os.path.exists(target):
            _create(source_path, target)
    return target


def _create(source_path, target):
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with Image.open(source_path) as image:
        orientation = image.getexif().get(_ORIENTATION)
        _use_embedded_preview(image)
        image.draft("RGB", _SIZE)  # Lets JPEGs decode at a reduced size, which is much faster.
        preview = image.convert("RGB")
    preview.thumbnail(_SIZE)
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


def _use_embedded_preview(image):
    """Many cameras store a smaller copy after the photo. Using it avoids reading the whole file."""
    if image.format != "MPO":
        return
    try:
        for frame, entry in enumerate(image.mpinfo[_MP_ENTRIES]):
            if entry["Attribute"]["MPType"].startswith("Large Thumbnail"):
                image.seek(frame)
                if max(image.size) >= max(_SIZE):
                    return
    except Exception:
        pass
    image.seek(0)
