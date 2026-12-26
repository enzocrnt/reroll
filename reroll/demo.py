"""Generated sample photos, so the app can be tried without personal files."""

import datetime
import os
import random

from PIL import Image, ImageDraw, ImageFilter

_PALETTES = [
    ("#0f2027", "#f2994a", "#203a43"),
    ("#2b5876", "#f8cdda", "#4e4376"),
    ("#355c7d", "#f67280", "#2a3d53"),
    ("#134e5e", "#c9e4a7", "#1d5c4d"),
    ("#1e3c72", "#a1c4fd", "#16294f"),
    ("#42275a", "#ffb88c", "#2c1a3d"),
]
_PHOTOS_PER_DAY = {0: 28, 1: 9, 4: 14, 5: 3, 31: 22}
_CAMERA = "Sample Camera"  # Its clock runs 12 hours behind, to show how to correct one.


def create_demo_folders(root):
    """Create a source with sample photos and an empty destination. Returns both paths."""
    source, destination = os.path.join(root, "Sample photos"), os.path.join(root, "Prepared batches")
    os.makedirs(source)
    os.makedirs(destination)
    generator = random.Random(7)
    for offset, total in _PHOTOS_PER_DAY.items():
        day = datetime.date(2024, 6, 1) + datetime.timedelta(days=offset)
        for number in range(total):
            _landscape(generator).save(
                os.path.join(source, f"IMG_{day:%Y%m%d}_{number:04d}.jpg"), quality=88
            )
    for number in range(12):
        exif = Image.Exif()
        exif[0x0110] = _CAMERA
        exif.get_ifd(0x8769)[0x9003] = f"2024:06:14 22:{number * 4:02d}:00"
        _landscape(generator).save(os.path.join(source, f"DSC{number + 1:05d}.jpg"), quality=88, exif=exif)
    return source, destination


def _landscape(generator, size=360):
    top, bottom, land = generator.choice(_PALETTES)
    sky = Image.linear_gradient("L").resize((size, size))
    image = Image.composite(Image.new("RGB", (size, size), bottom), Image.new("RGB", (size, size), top), sky)
    draw = ImageDraw.Draw(image)
    x, y, radius = generator.randint(60, 300), generator.randint(70, 190), generator.randint(18, 46)
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill="#fff3d6")
    image = image.filter(ImageFilter.GaussianBlur(2))
    draw = ImageDraw.Draw(image)
    red, green, blue = Image.new("RGB", (1, 1), land).getpixel((0, 0))
    for layer in range(3):
        base = 210 + layer * 45
        points = [(0, size)]
        points += [(step, base + generator.randint(-32, 32)) for step in range(0, size + 60, 60)]
        points.append((size, size))
        shade = 1.5 - layer * 0.4
        draw.polygon(points, fill=tuple(min(255, int(c * shade)) for c in (red, green, blue)))
    return image
