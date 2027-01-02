import io
from types import SimpleNamespace

import bottle
import pytest

from reroll import app
from reroll.studio import Studio, StudioError


def test_known_errors_reach_the_interface_quietly(tmp_path, monkeypatch, capfd):
    monkeypatch.setattr(app, "studio", Studio(tmp_path))
    assert app.save_folders("", "") == {
        "ok": False,
        "error": "Choose both a source and a destination folder.",
    }
    assert capfd.readouterr().err == ""


def test_unexpected_errors_are_not_exposed(tmp_path, monkeypatch):
    studio = Studio(tmp_path)
    monkeypatch.setattr(app, "studio", studio)
    monkeypatch.setattr(studio, "state", lambda: 1 / 0)
    result = app.get_state()
    assert not result["ok"] and "division" not in result["error"]


def test_background_work_returns_and_raises():
    assert app.in_background(max, 1, 2) == 2

    def fail():
        raise StudioError("no")

    with pytest.raises(StudioError):
        app.in_background(fail)


def request(path, **headers):
    environ = {"PATH_INFO": path, "REQUEST_METHOD": "GET", "HTTP_HOST": "localhost:1234", "wsgi.input": io.BytesIO(), **headers}
    result = {}

    def start_response(status, headers, error=None):
        result.update(status=int(status[:3]), headers=dict(headers))

    body = b"".join(bottle.default_app()(environ, start_response))
    return result["status"], result["headers"], body


@pytest.fixture
def batch(tmp_path, monkeypatch, make_media):
    """A batch with one photo and one video, in a running app."""
    studio = Studio(tmp_path / "data")
    make_media(tmp_path / "source" / "IMG_20240101_1.jpg")
    make_media(tmp_path / "source" / "VID_20240101_1.mp4")
    studio.config.update(str(tmp_path / "source"), str(tmp_path / "destination"))
    studio.index.scan(str(tmp_path / "source"))
    monkeypatch.setattr(app, "studio", studio)
    return studio.create_batch([item["id"] for item in sorted(studio.pick(None), key=lambda item: item["name"])])


def test_photos_are_sent_whole_and_videos_can_be_skipped_through(batch):
    photo, video = (media["name"] for media in batch["media"])
    number = next(item["id"] for item in app.studio.pick(None, include_queued=True) if item["kind"] == "photo")
    past_the_end = {"HTTP_RANGE": "bytes=99999999-"}
    in_batch = [f"/batch/{size}/{batch['key']}/{photo}" for size in ("thumbnail", "preview")]
    for path in (f"/thumbnail/{number}", f"/preview/{number}", *in_batch):
        status, headers, body = request(path, **past_the_end)
        assert status == 200 and body[:2] == b"\xff\xd8" and "Accept-Ranges" not in headers
    status, _, body = request(f"/batch/media/{batch['key']}/{video}", HTTP_RANGE="bytes=0-3")
    assert (status, body) == (206, b"not ")


def test_only_batch_media_is_served(batch, tmp_path):
    (tmp_path / "destination" / "secret.jpg").write_bytes(b"secret")
    for path in ("caption.txt", "batch.json", "..%2Fsecret.jpg", "../secret.jpg", "missing.jpg"):
        for size in ("media", "preview"):
            status, _, body = request(f"/batch/{size}/{batch['key']}/{path}")
            assert status == 404 and body != b"secret"
    assert request("/thumbnail/1", HTTP_HOST="evil.example")[0] == 403


def test_a_running_copy_is_recognised(tmp_path, monkeypatch):
    address = tmp_path / "running.txt"
    assert not app.open_running_copy(address)
    address.write_text("1")
    assert not app.open_running_copy(address)


def test_other_websites_cannot_embed_or_load_the_app(batch):
    for origin in ("cross-site", "same-site"):  # Another port on this computer counts as the same site.
        assert request("/index.html", HTTP_SEC_FETCH_SITE=origin)[0] == 403
        assert request("/media/1", HTTP_SEC_FETCH_SITE=origin)[0] == 403
    assert request("/media/1", HTTP_ORIGIN="http://localhost:9999")[0] == 403
    assert request("/reroll-is-running", HTTP_SEC_FETCH_SITE="none")[0] == 200


def test_every_response_has_security_headers(batch):
    number = next(item["id"] for item in app.studio.pick(None, include_queued=True) if item["kind"] == "photo")
    pages = [request("/media/1"), request(f"/thumbnail/{number}"), request("/reroll-is-running"), request("/missing/page"),
             request("/media/1", HTTP_HOST="evil.example")]
    assert [status for status, _, _ in pages] == [200, 200, 200, 404, 403]
    for _, headers, _ in pages:
        headers = {name.lower(): value for name, value in headers.items()}
        assert headers["x-frame-options"] == "DENY" and headers["x-content-type-options"] == "nosniff"
        assert "frame-ancestors 'none'" in headers["content-security-policy"]


@pytest.mark.parametrize("send", ["preview", "media"])
def test_a_photo_never_gets_the_answer_to_another_request(tmp_path, monkeypatch, send):
    photo = tmp_path / "photo.jpg"
    photo.write_bytes(b"photo")
    later = "Fri, 01 Jan 2100 00:00:00 GMT"

    def answer_another_request_meanwhile(function, *args):
        bottle.request.bind({"REQUEST_METHOD": "GET", "HTTP_IF_MODIFIED_SINCE": later, "HTTP_RANGE": "bytes=1-2"})
        return str(photo)

    monkeypatch.setattr(app, "in_background", answer_another_request_meanwhile)
    monkeypatch.setattr(app, "studio", SimpleNamespace(batch_file=None, batch_thumbnail=None))
    bottle.request.bind({"REQUEST_METHOD": "GET"})
    response = app.serve_batch_file(send, "key", "photo.jpg")
    response.body.close()
    assert response.status_code == 200
