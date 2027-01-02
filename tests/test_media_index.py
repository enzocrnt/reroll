import datetime
import os
import shutil
from concurrent.futures import ThreadPoolExecutor

import pytest
from PIL import Image

from reroll import media_index as module
from reroll.dates import date_from_filename
from reroll.media_index import MediaIndex, ScanCancelled, SourceUnavailable
from reroll.thumbnails import thumbnail


@pytest.fixture
def source(tmp_path):
    folder = tmp_path / "source"
    folder.mkdir()
    return folder


@pytest.fixture
def index(tmp_path):
    return MediaIndex(tmp_path / "data" / "index.db")


@pytest.mark.parametrize(
    "name, expected",
    [
        ("IMG_20240229_120000.jpg", "2024-02-29"),
        ("PXL_20240101120000123.jpg", "2024-01-01"),
        ("20240101120000.jpg", "2024-01-01"),
        ("IMG-20231231-WA0001.jpg", "2023-12-31"),
        ("Screenshot_2024-05-06-07-08-09.png", "2024-05-06"),
        ("IMG_20230229_120000.jpg", None),
        ("IMG_1704067200000.jpg", None),
        ("IMG_0042.JPG", None),
        ("DSC_20991231.jpg", None),
    ],
)
def test_date_from_filename(name, expected):
    date = date_from_filename(name)
    assert (date.isoformat() if date else None) == expected


def test_date_priority_is_filename_then_exif_then_modified(source, index, make_media):
    make_media(source / "IMG_20240101_1.jpg", day="2025-01-01", exif_day="2023-01-01")
    make_media(source / "holiday.jpg", day="2025-01-01", exif_day="2023-01-01")
    make_media(source / "plain.jpg", day="2025-01-01")
    index.scan(source)
    assert index.calendar(source) == {"2024-01-01": 1, "2023-01-01": 1, "2025-01-01": 1}


@pytest.mark.parametrize("layout", ["", "phone/camera/misc", "2024/01-January/Pics"])
def test_any_folder_layout_works(source, index, make_media, layout):
    make_media(source / layout / "IMG_20240101_1.jpg")
    make_media(source / layout / "VID_20240101_1.mp4")
    index.scan(source)
    assert len(index.pick(source, "2024-01-01")) == 2


def test_filter_is_applied_before_picking(source, index, make_media):
    for number in range(25):
        make_media(source / f"IMG_20240101_{number}.jpg")
        make_media(source / f"VID_20240101_{number}.mp4")
    index.scan(source)
    picked = index.pick(source, "2024-01-01", kind="photo", count=20)
    assert len(picked) == 20
    assert {item["kind"] for item in picked} == {"photo"}


def test_pick_leaves_out_excluded_and_skipped(source, index, make_media):
    for number in range(4):
        make_media(source / f"IMG_20240101_{number}.jpg")
    index.scan(source)
    first, second, *rest = index.pick(source, "2024-01-01")
    picked = index.pick(
        source, "2024-01-01", exclude_ids=[first["id"]], skip=lambda item: item["id"] == second["id"]
    )
    assert {item["id"] for item in picked} == {item["id"] for item in rest}


def test_pick_never_reads_the_source_folder(source, index, make_media, monkeypatch):
    make_media(source / "IMG_20240101_1.jpg")
    index.scan(source)

    def fail(*args, **kwargs):
        raise AssertionError("the source folder was read")

    monkeypatch.setattr(module.os, "scandir", fail)
    monkeypatch.setattr(module.os, "walk", fail)
    assert len(index.pick(source, "2024-01-01")) == 1


def test_rescan_only_processes_changes_and_keeps_ids(source, index, make_media):
    kept = make_media(source / "IMG_20240101_1.jpg")
    removed = make_media(source / "IMG_20240101_2.jpg")
    index.scan(source)
    before = {item["name"]: item["id"] for item in index.pick(source, "2024-01-01")}
    removed.unlink()
    make_media(source / "IMG_20240101_3.jpg")
    result = index.scan(source)
    after = {item["name"]: item["id"] for item in index.pick(source, "2024-01-01")}
    assert (result["changed"], result["removed"]) == (1, 1)
    assert after[kept.name] == before[kept.name]
    assert set(after) == {kept.name, "IMG_20240101_3.jpg"}


def test_moved_files_keep_their_ids(source, index, make_media):
    make_media(source / "old" / "IMG_20240101_1.jpg")
    index.scan(source)
    [before] = index.pick(source, "2024-01-01")
    shutil.move(source / "old", source / "new")
    result = index.scan(source)
    [after] = index.pick(source, "2024-01-01")
    assert result["removed"] == 0
    assert after == {**before, "rel_path": os.path.join("new", "IMG_20240101_1.jpg")}


def test_a_copy_is_not_mistaken_for_a_move(source, index, make_media):
    photo = make_media(source / "old" / "IMG_20240101_1.jpg")
    index.scan(source)
    (source / "new").mkdir()
    shutil.copy2(photo, source / "new")
    index.scan(source)
    assert len(index.pick(source, "2024-01-01")) == 2


def test_disconnected_drive_does_not_erase_the_index(source, index, make_media):
    make_media(source / "IMG_20240101_1.jpg")
    index.scan(source)
    shutil.move(source, source.with_name("unplugged"))
    with pytest.raises(SourceUnavailable):
        index.scan(source)
    assert index.calendar(source) == {"2024-01-01": 1}


def test_unreadable_folder_keeps_its_entries(source, index, make_media, monkeypatch):
    make_media(source / "locked" / "IMG_20240101_1.jpg")
    make_media(source / "open" / "IMG_20240101_2.jpg")
    index.scan(source)
    real = os.scandir

    def scandir(path):
        if str(path).endswith("locked"):
            raise PermissionError(path)
        return real(path)

    monkeypatch.setattr(module.os, "scandir", scandir)
    index.scan(source)
    assert index.calendar(source) == {"2024-01-01": 2}


def test_sources_are_kept_apart_and_batches_ignored(tmp_path, index, make_media):
    make_media(tmp_path / "a" / "IMG_20240101_1.jpg")
    make_media(tmp_path / "b" / "IMG_20240202_1.jpg")
    make_media(tmp_path / "b" / "STAGED_01-01-2024" / "00_IMG_20240101_1.jpg")
    index.scan(tmp_path / "a")
    index.scan(tmp_path / "b")
    assert index.calendar(tmp_path / "a") == {"2024-01-01": 1}
    assert index.calendar(tmp_path / "b") == {"2024-02-02": 1}


def test_scan_can_be_cancelled(source, index, make_media):
    make_media(source / "IMG_20240101_1.jpg")
    with pytest.raises(ScanCancelled):
        index.scan(source, cancelled=lambda: True)


def test_damaged_photo_falls_back_to_modified_date(source, index, make_media):
    photo = make_media(source / "broken.jpg")
    photo.write_bytes(b"broken")
    index.scan(source)
    today = datetime.date.today().isoformat()
    assert index.calendar(source) == {today: 1}


@pytest.mark.parametrize("extension", ["jpg", "png", "heic", "webp", "avif", "tif", "bmp", "jfif"])
def test_thumbnails_are_small_cached_jpegs(tmp_path, extension):
    photo = tmp_path / f"large.{extension}"
    Image.new("RGB", (1600, 1200), "teal").save(photo)
    path = thumbnail(str(tmp_path / "cache"), str(photo), "1_2")
    with Image.open(path) as image:
        assert image.format == "JPEG"
        assert max(image.size) == 480
    photo.unlink()
    assert thumbnail(str(tmp_path / "cache"), str(photo), "1_2") == path


def test_photo_that_was_cut_off_still_has_a_preview(tmp_path):
    photo = tmp_path / "cut.jpg"
    Image.effect_noise((1600, 1200), 60).save(photo)
    photo.write_bytes(photo.read_bytes()[: photo.stat().st_size // 2])
    with Image.open(thumbnail(str(tmp_path / "cache"), str(photo), "1_1")) as image:
        assert image.size == (480, 360)


def test_16_bit_photo_keeps_its_brightness(tmp_path):
    photo = tmp_path / "deep.png"
    Image.new("I;16", (600, 600), 128 * 256).save(photo)
    with Image.open(thumbnail(str(tmp_path / "cache"), str(photo), "1_1")) as image:
        assert abs(image.getpixel((9, 9))[0] - 128) < 3


def test_simultaneous_requests_for_one_thumbnail_all_succeed(tmp_path):
    photo = tmp_path / "photo.jpg"
    Image.new("RGB", (3000, 2000), "teal").save(photo)
    with ThreadPoolExecutor(8) as pool:
        for media_id in range(5):
            jobs = [
                pool.submit(thumbnail, str(tmp_path / "cache"), str(photo), str(media_id)) for _ in range(8)
            ]
            for job in jobs:
                with open(job.result(), "rb") as file:
                    assert file.read(2) == b"\xff\xd8"


def test_thumbnail_follows_the_photo_rotation(tmp_path):
    photo = tmp_path / "rotated.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6
    Image.new("RGB", (1200, 600), "teal").save(photo, exif=exif)
    with Image.open(thumbnail(str(tmp_path / "cache"), str(photo), "1_1")) as image:
        assert image.size == (240, 480)


def test_covers_give_each_day_one_file_and_prefer_photos(source, index, make_media):
    make_media(source / "clip.mp4", day="2024-01-05")
    make_media(source / "photo.jpg", day="2024-01-05")
    make_media(source / "only.mp4", day="2024-01-31")
    make_media(source / "later.jpg", day="2024-02-01")
    index.scan(source)
    covers = index.covers(source, "2024-01")
    assert {day: item["name"] for day, item in covers.items()} == {"2024-01-05": "photo.jpg", "2024-01-31": "only.mp4"}
    assert covers["2024-01-05"]["kind"] == "photo"
