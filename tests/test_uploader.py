"""Runs the real uploader in headless Chrome against a local page, never against Instagram."""

import http.server
import json
import os
import threading
import time
from pathlib import Path

import pytest

from reroll import uploader
from reroll.uploader import FAILED, POSTED, UNCONFIRMED, upload_carousel

PAGE = (Path(__file__).parent / "fake_instagram.html").read_bytes()


class QuickTimeouts:
    login_notice = 1
    login = 5
    create = 1
    element = 3
    fallback = 1
    processing = 6
    sharing = 3


@pytest.fixture(scope="module")
def site():
    shared = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(PAGE)

        def do_POST(self):
            shared.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(204)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/", shared
    server.shutdown()


@pytest.fixture
def run(site, tmp_path):
    url, shared = site
    shared.clear()

    def start(options="", files=2, caption="Jan. 1, 2024", shape=None, timeouts=QuickTimeouts):
        paths = []
        for number in range(files):
            path = tmp_path / f"{number:02d}_photo.jpg"
            path.write_bytes(b"photo")
            paths.append(str(path))
        submitted = []
        status, message = upload_carousel(
            paths,
            caption,
            tmp_path / "profile",
            on_submit=lambda: submitted.append(True),
            shape=shape,
            url=url + options,
            headless=True,
            timeouts=timeouts,
        )
        return status, message, shared, bool(submitted)

    return start


def test_posts_twenty_files_in_order_with_emoji_caption(run):
    caption = "Día 1 🎉\nsecond line #dump"
    status, _, shared, submitted = run(files=20, caption=caption)
    assert status == POSTED and submitted
    assert shared[0]["files"] == [f"{number:02d}_photo.jpg" for number in range(20)]
    assert shared[0]["caption"].split() == caption.split()


@pytest.mark.parametrize("shape, label", [(None, None), ("square", "1:1"), ("portrait", "4:5"), ("original", "Original")])
def test_posts_in_the_chosen_shape(run, shape, label):
    status, _, shared, _ = run("?video" if shape == "portrait" else "", shape=shape)
    assert (status, shared[0]["shape"]) == (POSTED, label)


def test_never_posts_in_the_wrong_shape(run):
    status, message, shared, submitted = run("?nocrop", shape="landscape")
    assert (status, shared, submitted) == (FAILED, [], False)
    assert "photo shape" in message


def test_closed_chrome_window_is_explained(run, capsys, monkeypatch):
    def close_then_look(page, **options):
        page.driver.close()
        page.look_for("post_menu_item")

    monkeypatch.setattr(uploader._Page, "open_post_form", close_then_look)
    status, message, shared, _ = run()
    assert status == FAILED and shared == []
    assert "Chrome window closed" in message and "Stacktrace" not in capsys.readouterr().out


def test_works_when_create_opens_the_form_directly(run):
    assert run("?nomenu")[0] == POSTED


@pytest.mark.parametrize("label", ["Create new post", "New Post"])
def test_finds_create_under_another_name(run, label):
    assert run(f"?session&label={label.replace(' ', '%20')}")[0] == POSTED


@pytest.mark.parametrize("login", ["session", "logsin"])
def test_continues_when_the_user_opens_the_form(run, login, monkeypatch, capsys):
    steps = []
    find_create = uploader._Page.wait_for_create
    monkeypatch.setattr(
        uploader._Page,
        "wait_for_create",
        lambda page, progress: find_create(page, lambda text: (steps.append(text), progress(text))),
    )
    status, _, shared, _ = run(f"?{login}&label=Mystery&userclicks", files=3)
    assert status == POSTED and len(shared[0]["files"]) == 3
    assert "click Create" in steps[0] and "Icons on the page: Mystery" in capsys.readouterr().out


def test_logged_in_without_create_never_asks_for_login(run):
    status, message, shared, _ = run("?session&label=Mystery")
    assert (status, shared) == (FAILED, []) and "Create button" in message


def test_late_2026_layout_posts_without_waiting(run, capsys):
    start = time.monotonic()
    status, _, shared, _ = run("?session&late2026", shape="portrait", timeouts=uploader.Timeouts)
    assert (status, shared[0]["caption"].strip(), shared[0]["shape"]) == (POSTED, "Jan. 1, 2024", "4:5")
    assert time.monotonic() - start < 20  # Shorter than any wait for a control that can't be found.
    assert "Time taken: Opening Chrome" in capsys.readouterr().out


def test_instagram_error_is_a_failure(run):
    assert run("?error")[0] == FAILED


def test_no_confirmation_is_never_reported_as_posted(run):
    status, message, _, _ = run("?silent")
    assert status == UNCONFIRMED and "Check your profile" in message


@pytest.mark.parametrize("problem", ["?stuck", "?loggedout"])
def test_problems_before_share_fail_without_posting(run, problem):
    status, _, shared, submitted = run(problem)
    assert (status, shared, submitted) == (FAILED, [], False)


@pytest.mark.parametrize(
    "paths, caption, message",
    [
        ([], "", "1 to 20"),
        (["a.jpg"] * 21, "", "has 21"),
        (["a.mkv"], "", "file type"),
        (["a.jpg"], "x" * 2201, "too long"),
    ],
)
def test_invalid_batches_never_open_chrome(tmp_path, monkeypatch, paths, caption, message):
    monkeypatch.setattr(uploader, "_open_chrome", lambda *args: pytest.fail("Chrome was opened"))
    status, text = upload_carousel(paths, caption, tmp_path)
    assert status == FAILED and message in text


def test_selenium_statistics_are_off(tmp_path, monkeypatch):
    monkeypatch.setenv("SE_AVOID_STATS", "")
    monkeypatch.delenv("SE_AVOID_STATS")
    seen = []
    monkeypatch.setattr(uploader.webdriver, "Chrome", lambda **options: seen.append(os.environ.get("SE_AVOID_STATS")))
    uploader._open_chrome(str(tmp_path), headless=True)
    assert seen == ["true"]
