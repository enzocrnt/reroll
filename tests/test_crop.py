import math
import os

import pytest
from PIL import Image

from reroll import crop
from reroll.batches import BatchStore

PLAIN = {"turn": 0, "angle": 0, "zoom": 1, "x": 0.5, "y": 0.5, "ratio": 1}


@pytest.fixture
def photo(tmp_path):
    """Red, green, blue and yellow corners, 800 by 600."""
    image = Image.new("RGB", (800, 600))
    for box, color in (((0, 0), "red"), ((400, 0), "lime"), ((0, 300), "blue"), ((400, 300), "yellow")):
        image.paste(color, (*box, box[0] + 400, box[1] + 300))
    path = tmp_path / "photo.png"
    image.save(path)
    return path


def corners(path, inset=0.1):
    with Image.open(path) as image:
        width, height = image.size
        places = [(x, y) for y in (inset, 1 - inset) for x in (inset, 1 - inset)]
        found = []
        for x, y in places:
            r, g, b = (value > 128 for value in image.convert("RGB").getpixel((int(x * width), int(y * height))))
            found.append({(1, 0, 0): "R", (0, 1, 0): "G", (0, 0, 1): "B", (1, 1, 0): "Y"}.get((r, g, b), "?"))
        return "".join(found)


@pytest.mark.parametrize("turn, expected", [(0, "RGBY"), (90, "BRYG"), (180, "YBGR"), (270, "GYRB")])
def test_quarter_turns_are_clockwise(photo, tmp_path, turn, expected):
    crop.render(photo, tmp_path / "out.jpg", {**PLAIN, "turn": turn}, 0.8)
    assert corners(tmp_path / "out.jpg") == expected
    with Image.open(tmp_path / "out.jpg") as image:
        assert image.width / image.height == pytest.approx(0.8, abs=0.01)


def test_moving_and_zooming(photo, tmp_path):
    crop.render(photo, tmp_path / "out.jpg", {**PLAIN, "zoom": 2, "x": 1, "y": 0}, 1)
    assert corners(tmp_path / "out.jpg") == "GGGG"
    with Image.open(tmp_path / "out.jpg") as image:
        assert image.size == (300, 300)


@pytest.mark.parametrize("angle", [-45, -12, 0.1, 12, 45])
@pytest.mark.parametrize("ratio", [0.8, 1, 16 / 9])
def test_rotating_never_shows_empty_corners(tmp_path, angle, ratio):
    Image.new("RGB", (900, 600), "white").save(tmp_path / "white.png")
    for x, y in ((0, 0), (0.5, 0.5), (1, 1)):
        crop.render(tmp_path / "white.png", tmp_path / "out.jpg", {**PLAIN, "angle": angle, "x": x, "y": y}, ratio)
        with Image.open(tmp_path / "out.jpg") as image:
            assert min(low for low, _ in image.getextrema()) > 200


def test_a_positive_angle_turns_the_photo_clockwise(tmp_path):
    image = Image.new("RGB", (1000, 1000), "black")
    image.paste("white", (0, 495, 1000, 505))  # A level horizon.
    image.save(tmp_path / "line.png")
    crop.render(tmp_path / "line.png", tmp_path / "out.jpg", {**PLAIN, "angle": 12}, 1)
    with Image.open(tmp_path / "out.jpg") as out:
        gray, size = out.convert("L"), out.width
        left, right = (max(range(size), key=lambda y: gray.getpixel((x, y))) for x in (20, size - 20))
    assert math.degrees(math.atan2(right - left, size - 40)) == pytest.approx(12, abs=0.7)


@pytest.mark.parametrize(
    "bad", [{}, "x", {**PLAIN, "turn": 45}, {**PLAIN, "angle": 46}, {**PLAIN, "zoom": 0}, {**PLAIN, "x": float("nan")}])
def test_bad_adjustments_are_refused(bad):
    with pytest.raises(ValueError):
        crop.clean(bad)


def test_only_adjusted_photos_change_for_the_post(photo, tmp_path):
    destination, ready = tmp_path / "destination", tmp_path / "ready"
    destination.mkdir(), ready.mkdir()
    other = tmp_path / "other.png"
    other.write_bytes(photo.read_bytes())
    store = BatchStore(destination)
    items = [{"path": str(path), "name": path.name, "size": path.stat().st_size} for path in (photo, other)]
    key = store.create("2024-01-01", items, shape="original")["key"]
    assert store.files_to_post(key, ready) == store.media_paths(key)

    before = photo.read_bytes()
    store.save_adjustment(key, "00_photo.png", {**PLAIN, "turn": 90})
    assert [bool(item["adjust"]) for item in store.get(key)["media"]] == [True, False]
    made, untouched = store.files_to_post(key, ready)
    assert os.path.dirname(made) == str(ready) and untouched == store.media_paths(key)[1]
    with Image.open(made) as image:
        assert image.width / image.height == pytest.approx(0.8, abs=0.01)  # As tall as Instagram allows.
    assert photo.read_bytes() == before and os.path.getsize(store.media_paths(key)[0]) == len(before)

    # Reordering keeps it with its photo, and Reset removes it.
    store.update(key, list(reversed(store.contents(key))), shape="original")
    assert [bool(item["adjust"]) for item in store.get(key)["media"]] == [False, True]
    store.save_adjustment(key, "01_photo.png", None)
    assert store.files_to_post(key, ready) == store.media_paths(key)
