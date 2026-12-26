import datetime

import pytest

from reroll.config import Config, ConfigError
from reroll.dates import when_taken
from reroll.media_index import MediaIndex

SONY_XML = (
    b'<CreationDate value="2024-05-07T21:41:58+09:00"/>'
    b'<Device manufacturer="Sony" modelName="ZV-E10" serialNo="1"/>'
)


@pytest.fixture
def source(tmp_path, make_media):
    folder = tmp_path / "source"
    make_media(folder / "DSC1.jpg", exif_day="2024-05-07", time="21:41:58", camera="ZV-E10")
    make_media(folder / "DSC2.jpg", exif_day="2024-05-07", time="21:41:58", camera="Other")
    make_media(folder / "C0001.MP4").write_bytes(b"\0" * 20_000 + SONY_XML + b"\0" * 900)
    make_media(folder / "IMG_20240507_230000.jpg", camera="Phone")
    return folder


@pytest.fixture
def index(tmp_path, source):
    index = MediaIndex(tmp_path / "data" / "index.db")
    index.scan(source)
    return index


def test_sony_video_uses_its_own_camera_and_date(source):
    path = source / "C0001.MP4"
    taken = when_taken(str(path), path.name, path.stat().st_mtime, "video")
    assert taken == (datetime.datetime(2024, 5, 7, 21, 41, 58), "ZV-E10")


@pytest.mark.parametrize(
    "name, expected",
    [
        ("20240507-045903_D5200_DSC_0254.jpg", "2024-05-07T04:59:03"),
        ("Screenshot_2024-05-07-07-08-09.png", "2024-05-07T07:08:09"),
        ("IMG-20240507-WA0001.jpg", "2024-05-07T12:00:00"),
    ],
)
def test_time_from_filename(tmp_path, make_media, name, expected):
    path = make_media(tmp_path / name)
    assert when_taken(str(path), name, 0, "photo").at.isoformat() == expected


def test_correction_moves_only_that_camera_and_can_be_undone(source, index):
    assert index.calendar(source) == {"2024-05-07": 4}
    index.correct_clocks(source, {"ZV-E10": 7})
    assert index.calendar(source) == {"2024-05-07": 2, "2024-05-08": 2}
    index.correct_clocks(source, {"ZV-E10": -24})
    assert index.calendar(source) == {"2024-05-06": 2, "2024-05-07": 2}
    index.correct_clocks(source, {})
    assert index.calendar(source) == {"2024-05-07": 4}


def test_cameras_are_listed_with_a_photo_example(source, index):
    cameras = index.cameras(source)
    assert [(c["camera"], c["total"], c["name"]) for c in cameras] == [
        ("ZV-E10", 2, "DSC1.jpg"),
        ("Other", 1, "DSC2.jpg"),
    ]


def test_index_from_an_older_version_is_rebuilt(tmp_path, source, index):
    with index._connect() as db:
        db.execute("DROP TABLE media")
        db.execute("CREATE TABLE media (id INTEGER)")
        db.execute("PRAGMA user_version = 0")
    rebuilt = MediaIndex(index.db_path)
    rebuilt.scan(source)
    assert rebuilt.calendar(source) == {"2024-05-07": 4}


def test_corrections_are_saved_with_the_folders(tmp_path):
    source, destination = tmp_path / "a", tmp_path / "b"
    source.mkdir()
    config = Config(tmp_path / "config.json")
    config.update(str(source), str(destination))
    config.update_clock_corrections({"ZV-E10": 7, "Other": 0})
    config.update(str(source), str(destination))
    assert Config(tmp_path / "config.json").clock_corrections == {"ZV-E10": 7}
    for bad in (1.5, "7", True, None, 10**9):
        with pytest.raises(ConfigError):
            config.update_clock_corrections({"ZV-E10": bad})
