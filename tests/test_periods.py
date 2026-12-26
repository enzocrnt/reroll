"""Sets made from more than one day: spreading, editing, and remembering the period."""

import os
import shutil
from collections import Counter

import pytest

from reroll import batches as batches_module
from reroll.media_index import MediaIndex
from reroll.studio import Studio, StudioError
from tests.test_studio import wait_until


@pytest.fixture
def app(tmp_path, make_media):
    for number in range(30):  # One busy day, then nine quiet ones.
        make_media(tmp_path / "source" / f"IMG_20240101_{number:04d}.jpg")
    for day in range(2, 11):
        make_media(tmp_path / "source" / "trip" / f"IMG_202401{day:02d}_0001.jpg", color=(day, 9, 9))
    studio = Studio(tmp_path / "data")
    studio.save_folders(str(tmp_path / "source"), str(tmp_path / "destination"))
    wait_until(lambda: not studio.scan_status()["running"])
    return studio


DAYS = [f"2024-01-{day:02d}" for day in range(1, 11)]



def ids(items):
    return [item["id"] for item in items]


def pick_days(app, items):
    return Counter(app.index.get(app.config.source_dir, item["id"])["taken_on"] for item in items)


def test_spread_takes_one_from_each_day_before_repeating(app):
    assert set(pick_days(app, app.pick(DAYS, count=10, spread=True)).values()) == {1}
    full = pick_days(app, app.pick(DAYS, count=20, spread=True))
    assert sum(full.values()) == 20 and full["2024-01-01"] == 11


def test_spread_covers_the_whole_period_when_there_are_more_days_than_slots(app):
    for _ in range(20):
        found = pick_days(app, app.pick(DAYS, count=5, spread=True))
        assert [sum(found[day] for day in DAYS[n : n + 2]) for n in range(0, 10, 2)] == [1] * 5


def test_spread_counts_locked_files(app):
    locked = ids(app.pick("2024-01-01", count=1))
    for _ in range(10):
        assert "2024-01-01" not in pick_days(app, app.pick(DAYS, count=9, exclude_ids=locked, spread=True))


def test_every_day_and_unknown_days(app):
    assert len(app.pick(None, count=20)) == 20
    assert app.pick([], count=20) == [] == app.pick(["2020-01-01"], count=20)
    with pytest.raises(StudioError, match="valid date"):
        app.pick(["2024-01-01", "nope"])


def test_batch_remembers_period_caption_and_shape(app):
    period = {"kind": "range", "days": ["2024-01-02", "2024-01-04"]}
    batch = app.create_batch(ids(app.pick(DAYS[1:4])), "Jan. 2–4, 2024", period, "square")
    assert batch["key"] == "STAGED_01-02-2024"
    assert (batch["caption"], batch["period"], batch["shape"]) == ("Jan. 2–4, 2024", period, "square")
    app.save_shape(batch["key"], "original")
    assert app.batches()[0]["shape"] == "original"
    for bad in ({"period": {"kind": "week"}}, {"shape": "circle"}, {"period": {"kind": "day", "days": ["x"]}}):
        with pytest.raises(StudioError):
            app.create_batch(ids(app.pick("2024-01-09")), **bad)


def test_edit_reorders_replaces_and_keeps_the_caption(app):
    batch = app.create_batch(ids(app.pick(DAYS[1:5])), "old")
    key = batch["key"]
    app.save_caption(key, "my words")
    note = os.path.join(app.batch_folder(key), "notes.txt")
    open(note, "w").close()
    contents = app.batch_contents(key)
    assert [item["name"] for item in contents] == [media["name"][3:] for media in batch["media"]]
    new = app.pick("2024-01-09", editing=key)
    edited = app.update_batch(key, ids(contents[:0:-1] + new), shape="portrait")
    assert [media["name"][3:] for media in edited["media"]] == [i["name"] for i in contents[:0:-1] + new]
    assert edited["caption"] == "my words" and os.path.exists(note)
    assert len(os.listdir(app.config.destination_dir)) == 1
    # The file that was taken out can be suggested again.
    assert contents[0]["name"] in {item["name"] for item in app.pick(DAYS[1:5])}


def test_edit_keeps_copies_whose_original_is_gone(app, tmp_path):
    key = app.create_batch(ids(app.pick(DAYS[1:3])))["key"]
    names = [item["name"] for item in app.batch_contents(key)]
    prints = app._batches().staged_fingerprints()
    os.remove(tmp_path / "source" / "trip" / names[0])
    contents = app.batch_contents(key)
    assert contents[0]["id"] == "copy:00_" + names[0]
    edited = app.update_batch(key, ids(contents[::-1]))
    assert [media["name"] for media in edited["media"]] == ["00_" + names[1], "01_" + names[0]]
    assert app._batches().staged_fingerprints() == prints


def test_batches_from_version_3_0_can_be_edited(app):
    key = app.create_batch(ids(app.pick(DAYS[1:3])))["key"]
    details = os.path.join(app.batch_folder(key), "batch.json")
    files = batches_module._read_details(app.batch_folder(key))["files"]
    batches_module._write_text(details, batches_module.json.dumps({"status": "staged", "files": files}))
    assert app.batches()[0]["shape"] is None
    assert all(isinstance(item["id"], int) for item in app.batch_contents(key))


def test_failed_edit_leaves_the_batch_as_it_was(app, monkeypatch):
    batch = app.create_batch(ids(app.pick(DAYS[1:4])))
    contents = ids(app.batch_contents(batch["key"]))
    real, calls = shutil.copy2, []

    def fail_second(*args):
        calls.append(1)
        if len(calls) == 2:
            raise OSError("disk full")
        return real(*args)

    monkeypatch.setattr(batches_module.shutil, "copy2", fail_second)
    with pytest.raises(OSError):
        app.update_batch(batch["key"], contents[::-1])
    assert app.batches() == [batch] and len(os.listdir(app.config.destination_dir)) == 1


def test_batch_open_elsewhere_is_restored(app, monkeypatch):
    batch = app.create_batch(ids(app.pick(DAYS[1:4])))
    contents = ids(app.batch_contents(batch["key"]))
    real = os.rename

    def refuse_new(old, new):
        if old.endswith(tuple("abcdefghijklmnopqrstuvwxyz0123456789_")) and ".building-" in old and "replaced" not in old:
            raise PermissionError("in use")
        return real(old, new)

    monkeypatch.setattr(batches_module.os, "rename", refuse_new)
    monkeypatch.setattr(batches_module.time, "sleep", lambda seconds: None)
    with pytest.raises(batches_module.BatchError, match="another program"):
        app.update_batch(batch["key"], contents)
    assert app.batches() == [batch] and len(os.listdir(app.config.destination_dir)) == 1


def test_unconfirmed_batches_cannot_be_edited(app):
    key = app.create_batch(ids(app.pick("2024-01-03")))["key"]
    app._batches().mark_unconfirmed(key)
    for action in (lambda: app.batch_contents(key), lambda: app.update_batch(key, [1])):
        with pytest.raises(StudioError, match="can't be edited"):
            action()


def test_posted_batches_and_days(app):
    key = app.create_batch(ids(app.pick(DAYS[1:3])), "caption")["key"]
    app.mark_posted(key)
    (posted,) = app.posted_batches()
    assert posted["key"] == "POSTED_01-02-2024" and posted["caption"] == "caption" and posted["postedAt"]
    assert app.posted_days() == ["2024-01-02", "2024-01-03"]
    assert os.path.isdir(app.batch_folder(posted["key"]))
    name = posted["media"][0]["name"]
    assert app.batch_file(posted["key"], name).endswith(name)
    assert os.path.isfile(app.batch_thumbnail(posted["key"], name))
    for bad in ("batch.json", "../secret.txt", "..\\secret.txt", ""):
        assert app.batch_file(posted["key"], bad) is None
    with pytest.raises(batches_module.BatchError):
        app.remove_batch(posted["key"])


def test_corrected_clock_changes_taken_time(tmp_path, make_media):
    make_media(tmp_path / "s" / "DSC1.jpg", exif_day="2024-05-07", time="22:00:00", camera="Cam")
    app = Studio(tmp_path / "data")
    app.save_folders(str(tmp_path / "s"), str(tmp_path / "d"))
    wait_until(lambda: not app.scan_status()["running"])
    app.save_clock_corrections({"Cam": 7})
    assert app.pick(None)[0]["takenAt"] == "2024-05-08T05:00:00"


def test_index_is_reused_between_versions(tmp_path):
    assert MediaIndex(tmp_path / "i.db").calendar(str(tmp_path)) == {}


def test_reroll_prefers_files_that_are_not_shown_now(app):
    shown = ids(app.pick("2024-01-01", count=20))
    again = ids(app.pick("2024-01-01", count=20, avoid_ids=shown))
    assert len(set(again) - set(shown)) == 10 and len(set(again)) == 20
