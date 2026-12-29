"""Illustrated sample photos, so the app can be tried without personal files."""

import datetime
import os
import random
from collections import Counter
from pathlib import Path

from PIL import Image, ImageOps

_SAMPLES = Path(__file__).with_name("samples")
_PHOTOS_PER_DAY = {
    "2023-06-14": 6, "2023-12-24": 11, "2023-12-31": 8, "2024-04-20": 12, "2024-05-11": 7,
    "2024-06-01": 28, "2024-06-02": 9, "2024-06-05": 14, "2024-06-06": 3, "2024-07-02": 22,
}
_CAMERA = "Sample Camera"  # Its clock runs 12 hours behind, to show how to correct one.


def create_demo_folders(root):
    """Create a source with sample photos and an empty destination. Returns both paths."""
    source, destination = os.path.join(root, "Sample photos"), os.path.join(root, "Prepared batches")
    os.makedirs(source)
    os.makedirs(destination)
    pictures = _Pictures()
    for date, total in _PHOTOS_PER_DAY.items():
        day = datetime.date.fromisoformat(date)
        for number, picture in enumerate(pictures.take(total)):
            picture.save(os.path.join(source, f"IMG_{day:%Y%m%d}_{number:04d}.jpg"), quality=86)
    for number, picture in enumerate(pictures.take(12)):
        exif = Image.Exif()
        exif[0x0110] = _CAMERA
        exif.get_ifd(0x8769)[0x9003] = f"2024:06:14 22:{number * 4:02d}:00"
        picture.save(os.path.join(source, f"DSC{number + 1:05d}.jpg"), quality=86, exif=exif)
    return source, destination


class _Pictures:
    """Deals the drawings so one day repeats as few scenes as possible. A drawing used again is mirrored or cropped."""

    def __init__(self):
        self.random = random.Random(7)
        self.used = Counter()
        self.drawings = sorted(_SAMPLES.glob("*.jpg"))

    def take(self, total):
        scenes = Counter()
        for _ in range(total):
            path = min(self.drawings, key=lambda item: (scenes[_scene(item)], self.used[item], self.random.random()))
            yield _variation(path, self.used[path])
            scenes[_scene(path)] += 1
            self.used[path] += 1


def _scene(path):
    return path.stem.removesuffix("-2")


def _variation(path, times_used):
    with Image.open(path) as image:
        image = image.convert("RGB")
    if times_used % 2:
        image = ImageOps.mirror(image)
    if times_used > 1:
        width, height = image.size
        image = ImageOps.fit(image, (int(width * 0.85), int(height * 0.85)), centering=(0.5, 0.6), bleed=0.07)
    return image
