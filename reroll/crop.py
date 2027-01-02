"""Applies the framing chosen in the queue: move, zoom and rotate. web/crop.js does the same math for previews.

An adjustment is {"turn", "angle", "zoom", "x", "y", "ratio"}: quarter turns in degrees, then a finer angle, both
clockwise; the zoom, where 1 is the largest frame without empty corners; and the frame's center as a fraction of the
upright photo. "ratio" is the post's shape when it was saved, for shapes that can't be read from a video.
"""

import math

from PIL import Image, ImageOps

from reroll.media_types import to_rgb

RATIOS = {"square": 1, "portrait": 0.8, "landscape": 16 / 9}
TALLEST, WIDEST = 0.8, 1.91  # The limits of Instagram's own shapes.
MAX_ANGLE, MAX_ZOOM = 45, 4
_LARGEST = 1440  # Instagram shows nothing wider.
_TURNS = {90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}


def clean(adjust):
    """Return a valid adjustment, None when there is none, or raise ValueError."""
    if adjust is None:
        return None
    try:
        values = {name: float(adjust[name]) for name in ("turn", "angle", "zoom", "x", "y", "ratio")}
    except (KeyError, TypeError, ValueError, OverflowError):
        raise ValueError("That adjustment isn't valid.") from None
    limits = {
        "turn": (0, 270), "angle": (-MAX_ANGLE, MAX_ANGLE), "zoom": (1, MAX_ZOOM), "x": (0, 1), "y": (0, 1),
        "ratio": (0.5, 2),
    }
    if values["turn"] % 90 or not all(low <= values[name] <= high for name, (low, high) in limits.items()):
        raise ValueError("That adjustment isn't valid.")
    return {**values, "turn": int(values["turn"])}


def upright_size(path):
    """The photo's width and height the way it is viewed."""
    with Image.open(path) as image:
        width, height = image.size
        return (height, width) if image.getexif().get(0x0112, 1) >= 5 else (width, height)


def shape_ratio(shape, first=None):
    """The width divided by the height of a post. `first` is its first photo as (path, adjustment)."""
    if shape != "original":
        return RATIOS.get(shape, 1)
    if first is None:
        return None
    width, height = upright_size(first[0])
    if first[1] and first[1]["turn"] % 180:
        width, height = height, width
    return min(WIDEST, max(TALLEST, width / height))


def frame(width, height, ratio, angle, zoom, x, y):
    """The frame inside a photo, as (width, height, center x, center y) in pixels. It never leaves the photo."""
    cos, sin = abs(math.cos(math.radians(angle))), abs(math.sin(math.radians(angle)))
    across = min(width / (cos + sin / ratio), height / (sin + cos / ratio)) / zoom
    down = across / ratio
    half_x, half_y = (across * cos + down * sin) / 2, (across * sin + down * cos) / 2
    return across, down, max(half_x, min(x * width, width - half_x)), max(half_y, min(y * height, height - half_y))


def render(path, target, adjust, ratio):
    """Save the adjusted photo as a JPEG."""
    with Image.open(path) as image:
        profile = image.info.get("icc_profile")
        photo = to_rgb(ImageOps.exif_transpose(image))
    turn, x, y = adjust["turn"], adjust["x"], adjust["y"]
    if turn:
        photo = photo.transpose(_TURNS[turn])
        x, y = {90: (1 - y, x), 180: (1 - x, 1 - y), 270: (y, 1 - x)}[turn]
    across, down, x, y = frame(*photo.size, ratio, adjust["angle"], adjust["zoom"], x, y)
    size = (max(1, round(across)), max(1, round(down)))
    if adjust["angle"]:
        cos, sin = math.cos(math.radians(adjust["angle"])), math.sin(math.radians(adjust["angle"]))
        left, top = size[0] / 2, size[1] / 2
        photo = photo.transform(
            size, Image.Transform.AFFINE,
            (cos, sin, x - cos * left - sin * top, -sin, cos, y + sin * left - cos * top),
            Image.Resampling.BICUBIC,
        )
    else:
        left = min(max(0, round(x - across / 2)), photo.width - size[0])
        top = min(max(0, round(y - down / 2)), photo.height - size[1])
        photo = photo.crop((left, top, left + size[0], top + size[1]))
    if photo.width > _LARGEST:
        photo = photo.resize((_LARGEST, round(_LARGEST / ratio)), Image.Resampling.LANCZOS)
    photo.save(target, "JPEG", quality=95, icc_profile=profile)
