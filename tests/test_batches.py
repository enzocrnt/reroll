import os

import pytest
from PIL import Image

from reroll import batches as module
from reroll.batches import BatchError, BatchStore, default_caption


@pytest.fixture
def store(tmp_path):
    folder = tmp_path / "destination"
    folder.mkdir()
    return BatchStore(folder)


@pytest.fixture
def items(tmp_path, make_media):
    def make(*names):
        paths = [make_media(tmp_path / "source" / name) for name in names]
        return [{"path": str(p), "name": p.name, "size": p.stat().st_size} for p in paths]

    return make


def names(store, key):
    return [os.path.basename(path) for path in store.media_paths(key)]


def test_create_keeps_order_and_originals(store, items):
    chosen = items("b.jpg", "a.mp4", "c.png")
    batch = store.create("2024-09-01", chosen)
    assert batch["key"] == "STAGED_09-01-2024"
    assert batch["caption"] == "Sept. 1, 2024"
    assert names(store, batch["key"]) == ["00_b.jpg", "01_a.mp4", "02_c.png"]
    assert all(os.path.exists(item["path"]) for item in chosen)


def test_batch_size_limits(store, items):
    twenty_one = items(*[f"{number}.jpg" for number in range(21)])
    assert store.create("2024-01-01", twenty_one[:20])["count"] == 20
    for bad in ([], twenty_one):
        with pytest.raises(BatchError):
            store.create("2024-01-01", bad)


def test_failed_copy_leaves_nothing_behind(store, items, monkeypatch):
    chosen = items("a.jpg", "b.jpg")

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(module.shutil, "copy2", fail)
    with pytest.raises(OSError):
        store.create("2024-01-01", chosen)
    assert os.listdir(store.folder) == []


def test_missing_file_stops_the_batch(store, items):
    chosen = items("a.jpg", "b.jpg")
    os.remove(chosen[1]["path"])
    with pytest.raises(BatchError, match="Rescan"):
        store.create("2024-01-01", chosen)
    assert os.listdir(store.folder) == []


@pytest.mark.parametrize("extension", ["heic", "webp", "avif", "tif", "bmp", "jfif"])
def test_other_formats_become_jpeg(store, items, extension):
    batch = store.create("2024-01-01", items(f"photo.{extension}"))
    with Image.open(store.media_paths(batch["key"])[0]) as image:
        assert image.format == "JPEG"


def test_posting_same_day_twice_keeps_both_batches(store, items):
    first = store.create("2024-01-01", items("a.jpg"))
    store.mark_posted(first["key"])
    second = store.create("2024-01-01", items("b.jpg"))
    store.mark_posted(second["key"])
    posted = sorted(os.listdir(store.folder))
    assert len(posted) == 2 and all(name.startswith("POSTED_") for name in posted)


def test_existing_posted_folder_is_never_overwritten(store, items):
    batch = store.create("2024-01-01", items("a.jpg"))
    old = os.path.join(store.folder, "POSTED_01-01-2024")
    os.mkdir(old)
    open(os.path.join(old, "keep.jpg"), "w").close()
    store.mark_posted(batch["key"])
    assert sorted(os.listdir(store.folder)) == ["POSTED_01-01-2024", "POSTED_01-01-2024_1"]
    assert os.listdir(old) == ["keep.jpg"]


def test_posted_batch_stays_out_of_queue_when_rename_fails(store, items, monkeypatch):
    batch = store.create("2024-01-01", items("a.jpg"))

    def fail(*args):
        raise PermissionError("in use")

    with monkeypatch.context() as patch:
        patch.setattr(module.os, "rename", fail)
        store.mark_posted(batch["key"])
        assert store.list_staged() == []
    assert store.list_staged() == []
    assert os.listdir(store.folder) == ["POSTED_01-01-2024"]


def test_unconfirmed_status_is_remembered(store, items):
    batch = store.create("2024-01-01", items("a.jpg"))
    store.mark_unconfirmed(batch["key"])
    assert BatchStore(store.folder).list_staged()[0]["status"] == "unconfirmed"


def test_older_batches_without_details_still_work(store, tmp_path, make_media):
    staged = make_media(tmp_path / "destination" / "STAGED_02-03-2024_1" / "00_IMG_1.jpg")
    posted = make_media(tmp_path / "destination" / "POSTED_02-03-2024" / "00_IMG_2.jpg")
    (batch,) = store.list_staged()
    assert (batch["day"], batch["count"], batch["status"]) == ("2024-02-03", 1, "staged")
    assert store.posted_fingerprints() == {f"img_2.jpg|{posted.stat().st_size}"}
    assert store.mark_posted(batch["key"]) == [f"img_1.jpg|{staged.stat().st_size if staged.exists() else posted.stat().st_size}"]


def test_caption_round_trip(store, items):
    batch = store.create("2024-01-01", items("a.jpg"))
    text = "Día 1 🎉\n</textarea><b>hi</b>"
    store.save_caption(batch["key"], text)
    assert store.get(batch["key"])["caption"] == text


def test_remove_uses_the_recycle_bin(store, items, monkeypatch):
    batch = store.create("2024-01-01", items("a.jpg"))
    sent = []
    monkeypatch.setattr(module, "recycle", sent.append)
    store.remove(batch["key"])
    assert sent == [os.path.join(store.folder, batch["key"])]


@pytest.mark.parametrize("key", ["", "..", "../source", "STAGED_01-01-2024/..", "POSTED_01-01-2024", None])
def test_only_staged_batch_names_are_accepted(store, key):
    with pytest.raises(BatchError):
        store.path(key)


def test_default_caption():
    assert default_caption("2024-05-09") == "May 9, 2024"
