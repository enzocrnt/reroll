import os
import time
from pathlib import Path

import pytest

from reroll.demo import create_demo_folders
from reroll.studio import Studio, StudioError


def wait_until(check, timeout=5):
    deadline = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.01)


@pytest.fixture
def studio(tmp_path, make_media):
    for number in range(5):
        make_media(tmp_path / "source" / f"IMG_20240101_{number}.jpg")

    def make(upload=None):
        studio = Studio(tmp_path / "data", upload=upload)
        studio.save_folders(str(tmp_path / "source"), str(tmp_path / "destination"))
        wait_until(lambda: not studio.scan_status()["running"])
        return studio

    return make


def upload_batch(studio):
    key = studio.create_batch([i["id"] for i in studio.pick("2024-01-01", count=2)])["key"]
    studio.start_upload(key)
    wait_until(lambda: not studio.upload_status()["running"])
    return key


def fake_upload(result, submit=True):
    def upload(paths, caption, profile_dir, on_progress, on_submit, shape):
        on_progress("Sharing")
        if submit:
            on_submit()
        return result, "message"

    return upload


def test_new_user_has_to_choose_folders(tmp_path):
    studio = Studio(tmp_path / "data")
    state = studio.state()
    assert not state["configured"] and state["source"] == state["destination"] == ""
    assert studio.calendar() == {}
    for action in (studio.start_scan, studio.batches, lambda: studio.pick("2024-01-01")):
        with pytest.raises(StudioError, match="Choose your"):
            action()


def test_disconnected_folders_are_reported_not_fatal(studio, tmp_path):
    studio().config
    os.rename(tmp_path / "source", tmp_path / "gone")
    reopened = Studio(tmp_path / "data")
    assert reopened.state()["configured"] and not reopened.state()["sourceConnected"]
    with pytest.raises(StudioError, match="Reconnect"):
        reopened.pick("2024-01-01")


def test_posted_files_are_left_out_until_included(studio):
    app = studio(fake_upload("posted"))
    upload_batch(app)
    assert app.batches() == []
    assert len(app.pick("2024-01-01")) == 3
    assert len(app.pick("2024-01-01", include_posted=True)) == 5


def test_batches_posted_by_older_versions_are_recognised(studio, tmp_path):
    app = studio()
    original = tmp_path / "source" / "IMG_20240101_0.jpg"
    old = tmp_path / "destination" / "POSTED_01-01-2024"
    old.mkdir()
    (old / "00_IMG_20240101_0.jpg").write_bytes(original.read_bytes())
    app.start_scan()
    wait_until(lambda: not app.scan_status()["running"])
    assert len(app.pick("2024-01-01")) == 4


@pytest.mark.parametrize(
    "result, submit, status",
    [("failed", False, "staged"), ("failed", True, "staged"), ("unconfirmed", True, "unconfirmed")],
)
def test_batches_that_were_not_posted_stay_queued(studio, result, submit, status):
    app = studio(fake_upload(result, submit))
    key = upload_batch(app)
    assert [(b["key"], b["status"]) for b in app.batches()] == [(key, status)]
    assert len(app.pick("2024-01-01")) == 3  # Queued files aren't suggested again.
    app.remove_batch(key)
    assert len(app.pick("2024-01-01")) == 5


def test_crash_after_share_leaves_the_batch_unconfirmed(studio):
    def upload(paths, caption, profile_dir, on_progress, on_submit, shape):
        on_submit()
        raise RuntimeError("crash")

    app = studio(upload)
    upload_batch(app)
    assert app.batches()[0]["status"] == "unconfirmed"
    app.mark_posted(app.batches()[0]["key"])
    assert app.batches() == [] and len(app.pick("2024-01-01")) == 3


def test_only_one_upload_runs_and_its_batch_is_protected(studio):
    release = []

    def upload(paths, caption, profile_dir, on_progress, on_submit, shape):
        wait_until(lambda: release)
        return "posted", ""

    app = studio(upload)
    ids = [item["id"] for item in app.pick("2024-01-01", count=1)]
    key = app.create_batch(ids)["key"]
    app.start_upload(key)
    try:
        for action in (app.start_upload, app.remove_batch, app.mark_posted):
            with pytest.raises(StudioError):
                action(key)
    finally:
        release.append(True)
    wait_until(lambda: not app.upload_status()["running"])


def test_demo_mode_never_uploads(tmp_path):
    with pytest.raises(StudioError, match="demo"):
        Studio(tmp_path, demo=True).start_upload("STAGED_01-01-2024")


def test_clock_correction_survives_rescans(tmp_path, make_media):
    make_media(tmp_path / "source" / "DSC1.jpg", exif_day="2024-05-07", time="22:00:00", camera="ZV-E10")
    app = Studio(tmp_path / "data")
    app.save_folders(str(tmp_path / "source"), str(tmp_path / "destination"))
    wait_until(lambda: not app.scan_status()["running"])
    app.save_clock_corrections({"ZV-E10": 7})
    assert app.calendar() == {"2024-05-08": 1}
    make_media(tmp_path / "source" / "DSC2.jpg", exif_day="2024-05-07", time="23:00:00", camera="ZV-E10")
    app.start_scan()
    wait_until(lambda: not app.scan_status()["running"])
    assert app.calendar() == {"2024-05-08": 2}
    assert app.cameras()[0]["hours"] == 7


def test_adjusted_photos_are_what_gets_uploaded(studio):
    sent = []

    def upload(paths, caption, profile_dir, on_progress, on_submit, shape):
        sent.extend((os.path.dirname(path), os.path.isfile(path)) for path in paths)
        return "failed", ""

    app = studio(upload)
    batch = app.create_batch([item["id"] for item in app.pick("2024-01-01", count=2)], shape="square")
    key, name = batch["key"], batch["media"][0]["name"]
    adjust = {"turn": 0, "angle": 12, "zoom": 1, "x": 0.5, "y": 0.5, "ratio": 1}
    with pytest.raises(StudioError):
        app.save_adjustment(key, name, {**adjust, "angle": 90})
    app.save_adjustment(key, name, adjust)
    assert app.batch_contents(key)[0]["adjust"] == adjust
    app.update_batch(key, [item["id"] for item in app.batch_contents(key)], shape="square")
    assert app.batches()[0]["media"][0]["adjust"] == adjust
    app.start_upload(key)
    wait_until(lambda: not app.upload_status()["running"])
    folder = app.batch_folder(key)
    assert [exists for _, exists in sent] == [True, True]
    assert sent[0][0] != folder and sent[1][0] == folder and not os.path.exists(sent[0][0])


def test_a_photo_that_cannot_be_cropped_stops_the_post(studio, monkeypatch):
    called = []
    app = studio(lambda *args, **kwargs: called.append(1))
    batch = app.create_batch([item["id"] for item in app.pick("2024-01-01", count=1)])
    app.save_adjustment(batch["key"], batch["media"][0]["name"], {"turn": 90, "angle": 0, "zoom": 1, "x": 0.5, "y": 0.5, "ratio": 1})
    monkeypatch.setattr("reroll.crop.render", lambda *args: 1 / 0)
    app.start_upload(batch["key"])
    wait_until(lambda: not app.upload_status()["running"])
    assert not called and app.upload_status()["result"] == "failed" and app.batches()[0]["status"] == "staged"


def test_sample_photos_do_not_repeat_a_picture_on_the_same_day(tmp_path):
    source, _ = create_demo_folders(tmp_path)
    days = {}
    for path in Path(source).glob("IMG_*.jpg"):
        days.setdefault(path.name[4:12], []).append(path.read_bytes())
    assert sum(map(len, days.values())) == 120
    assert all(len(set(pictures)) == len(pictures) for pictures in days.values())


def test_moved_photos_are_found_again_without_a_rescan_by_hand(studio, tmp_path):
    app = studio()
    shown = app.pick("2024-01-01")
    (tmp_path / "source" / "album").mkdir()
    for photo in (tmp_path / "source").glob("*.jpg"):
        photo.rename(photo.parent / "album" / photo.name)
    assert app.pick("2024-01-01") == []  # Nothing that can't be shown.
    wait_until(lambda: not app.scan_status()["running"])
    assert all(os.path.isfile(app.thumbnail(item["id"])) for item in shown)
    assert len(app.pick("2024-01-01")) == 5


def test_deleted_photo_is_replaced_and_scans_only_once(studio, tmp_path):
    app = studio()
    (tmp_path / "source" / "IMG_20240101_0.jpg").unlink()
    assert len(app.pick("2024-01-01")) == 4
    wait_until(lambda: not app.scan_status()["running"])
    scans = app.scan_status()["completed"]
    assert len(app.pick("2024-01-01")) == 4
    assert app.scan_status()["completed"] == scans
