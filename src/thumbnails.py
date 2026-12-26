"""Small cached previews, so the grid never loads full-size photos."""

import os
import tempfile

from PIL import Image, ImageOps

_SIZE = (480, 480)


def thumbnail(cache_dir, source_path, media_id, mtime_ns):
    """Return the path of a cached JPEG preview, creating it when needed."""
    target = os.path.join(cache_dir, f"{media_id}_{mtime_ns}.jpg")
    if os.path.exists(target):
        return target
    os.makedirs(cache_dir, exist_ok=True)
    with Image.open(source_path) as image:
        image.draft("RGB", _SIZE)  # Lets JPEGs decode at a reduced size, which is much faster.
        preview = ImageOps.exif_transpose(image)
        preview.thumbnail(_SIZE)
        preview = preview.convert("RGB")
    handle, temporary = tempfile.mkstemp(suffix=".tmp", dir=cache_dir)
    with os.fdopen(handle, "wb") as file:
        preview.save(file, "JPEG", quality=82)
    os.replace(temporary, target)
    return target
