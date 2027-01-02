"""Starts Reroll: connects the web interface to the app's logic."""

import argparse
import ctypes
import functools
import os
import subprocess
import sys
import socket
import tempfile
import traceback
import urllib.request
import webbrowser
from urllib.parse import urlsplit

import bottle
import eel
import gevent
from eel import chrome

from reroll import __version__
from reroll.activity import note, recent, restore
from reroll.demo import create_demo_folders
from reroll.paths import WEB_DIR, data_dir
from reroll.shortcut import create_shortcuts
from reroll.studio import USER_ERRORS, Studio
from reroll.thumbnails import LARGE, SMALL

LOCAL_HOSTS = {"localhost", "127.0.0.1"}
SECURITY_HEADERS = {
    # Only the app's own files may run, and no website may show the app inside a frame.
    "Content-Security-Policy": "default-src 'self'; connect-src 'self' ws://localhost:* ws://127.0.0.1:*; "
    "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}

studio = None


def in_background(function, *args, **options):
    """Run slow work on another thread so the interface stays responsive."""

    def run():
        # Errors are returned, not raised: gevent prints a traceback for anything raised here.
        try:
            return function(*args, **options), None
        except Exception as error:
            return None, error

    result, error = gevent.get_hub().threadpool.apply(run)
    if error:
        raise error
    return result


def expose(function):
    """Make a function callable from JavaScript as {ok, data} or {ok, error}."""

    @functools.wraps(function)
    def call(*args):
        try:
            return {"ok": True, "data": function(*args)}
        except USER_ERRORS as error:
            return {"ok": False, "error": str(error)}
        except Exception as error:
            note(f"[{function.__name__}] {type(error).__name__}: {error}")
            return {"ok": False, "error": "Something went wrong. Details are in Settings, under Activity log."}

    eel.expose(call)
    return call


@expose
def get_state():
    return {**in_background(studio.state), "version": __version__}


@expose
def choose_folder(current):
    try:
        import tkinter
        from tkinter import filedialog

        window = tkinter.Tk()
    except Exception:  # Not every Python install includes tkinter.
        return {"path": "", "unavailable": True}
    window.withdraw()
    window.attributes("-topmost", True)
    try:
        start = current if current and os.path.isdir(current) else os.path.expanduser("~")
        chosen = filedialog.askdirectory(initialdir=start, title="Choose a folder", parent=window)
    finally:
        window.destroy()
    return {"path": os.path.normpath(chosen) if chosen else "", "unavailable": False}


@expose
def save_folders(source, destination):
    return in_background(studio.save_folders, source, destination)


@expose
def save_preferences(preferences):
    studio.save_preferences(preferences)


@expose
def get_activity():
    return recent()


@expose
def start_scan():
    studio.start_scan()


@expose
def get_scan_status():
    return studio.scan_status()


@expose
def get_calendar():
    return in_background(studio.calendar)


@expose
def get_day_covers(month):
    return in_background(studio.day_covers, month)


@expose
def get_cameras():
    return in_background(studio.cameras)


@expose
def save_clock_corrections(corrections):
    in_background(studio.save_clock_corrections, corrections)


@expose
def get_posted_days():
    return in_background(studio.posted_days)


@expose
def pick_media(days, kind, count, exclude_ids, options):
    """`options` may hold include_posted, spread, and the key of the batch being edited."""
    return in_background(studio.pick, days, kind, count, exclude_ids, **options)


@expose
def get_batches():
    return in_background(studio.batches)


@expose
def get_posted():
    return in_background(studio.posted_batches)


@expose
def create_batch(media_ids, caption, period, shape):
    return in_background(studio.create_batch, media_ids, caption, period, shape)


@expose
def get_batch_contents(key):
    return in_background(studio.batch_contents, key)


@expose
def update_batch(key, media_ids, period, shape):
    return in_background(studio.update_batch, key, media_ids, period, shape)


@expose
def save_shape(key, shape):
    studio.save_shape(key, shape)


@expose
def save_adjustment(key, name, adjust):
    studio.save_adjustment(key, name, adjust)


@expose
def get_photo_size(key, name):
    return in_background(studio.photo_size, key, name)


@expose
def save_caption(key, caption):
    studio.save_caption(key, caption)


@expose
def remove_batch(key):
    in_background(studio.remove_batch, key)


@expose
def mark_posted(key):
    in_background(studio.mark_posted, key)


@expose
def open_batch_folder(key):
    path = studio.batch_folder(key)
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


@expose
def start_upload(key):
    studio.start_upload(key)


@expose
def get_upload_status():
    return studio.upload_status()


@bottle.hook("before_request")
def allow_only_this_app():
    """Refuse other websites that try to reach the app through the user's browser."""
    host = urlsplit(f"//{bottle.request.get_header('Host', '')}")
    origin = bottle.request.get_header("Origin")
    # Browsers leave Origin out when a page only links to, frames or embeds something, but still say where from.
    from_elsewhere = bottle.request.get_header("Sec-Fetch-Site") in {"cross-site", "same-site"}
    if host.hostname not in LOCAL_HOSTS or from_elsewhere or (origin and urlsplit(origin).netloc != host.netloc):
        raise bottle.HTTPResponse("Forbidden", 403)


@bottle.hook("after_request")
def add_security_headers():
    for name, value in SECURITY_HEADERS.items():
        bottle.response.set_header(name, value)


@bottle.route("/reroll-is-running")
def say_running():
    return "yes"


def _find_file(function, *args):
    """Run slow work for a request. Other requests are answered meanwhile, and bottle would then mistake
    theirs for this one: a photo could get another photo's "not changed" answer and show no preview."""
    environ = bottle.request.environ
    try:
        return in_background(function, *args)
    finally:
        bottle.request.bind(environ)


def _send_preview(function, *args):
    """Send a photo whole. Chrome may ask for the rest of a photo it stopped loading, and bottle
    answers that with an error when nothing is left, so partial requests are ignored."""
    try:
        path = _find_file(function, *args)
    except Exception as error:  # Usually the photo is damaged or was moved after the last scan.
        note(f"[Preview] {type(error).__name__}: {error}")
        path = None
    bottle.request.environ.pop("HTTP_RANGE", None)
    response = _send(path)
    response.headers.pop("Accept-Ranges", None)
    return response


def _send(path):
    if not path:
        raise bottle.HTTPError(404)
    return bottle.static_file(os.path.basename(path), root=os.path.dirname(path))


@bottle.route("/thumbnail/<media_id:int>")
def serve_thumbnail(media_id):
    return _send_preview(studio.thumbnail, media_id)


@bottle.route("/preview/<media_id:int>")
def serve_preview(media_id):
    return _send_preview(studio.thumbnail, media_id, LARGE)


@bottle.route("/media/<media_id:int>")
def serve_media(media_id):
    found = studio.media_file(media_id)
    if not found:
        raise bottle.HTTPError(404)
    root, rel_path = found
    return bottle.static_file(rel_path, root=root)


@bottle.route("/batch/<kind:re:thumbnail|preview|media>/<key>/<name>")
def serve_batch_file(kind, key, name):
    if kind == "media":
        return _send(_find_file(studio.batch_file, key, name))
    return _send_preview(studio.batch_thumbnail, key, name, LARGE if kind == "preview" else SMALL)


def start(folder, demo=False, port=0, open_window=True):
    global studio
    address_file = os.path.join(folder, "database", "running.txt")
    if open_window and not demo and open_running_copy(address_file):
        return
    studio = Studio(folder, demo=demo)
    if demo:
        source, destination = create_demo_folders(folder)
        studio.config.update(source, destination)
    if studio.config.is_complete and os.path.isdir(studio.config.source_dir):
        studio.start_scan()
    eel.init(WEB_DIR)
    mode = ("chrome" if chrome.find_path() else "default") if open_window else None
    port = port or free_port()
    with open(address_file, "w", encoding="utf-8") as file:
        file.write(str(port))
    try:
        eel.start(
            "index.html",
            mode=mode,
            port=port,
            cmdline_args=["--start-maximized"],
            close_callback=lambda page, sockets: gevent.spawn(close_when_done),
        )
    finally:
        os.remove(address_file)


def free_port():
    with socket.socket() as found:
        found.bind(("localhost", 0))
        return found.getsockname()[1]


def open_running_copy(address_file):
    """Two copies would share one Chrome session and interrupt each other's posts."""
    try:
        with open(address_file, encoding="utf-8") as file:
            url = f"http://localhost:{int(file.read())}/"
        with urllib.request.urlopen(url + "reroll-is-running", timeout=2) as response:
            if response.read() != b"yes":
                return False
    except (OSError, ValueError):
        return False
    path = chrome.find_path()
    if path:
        subprocess.Popen([path, f"--app={url}index.html", "--start-maximized"])
    else:
        webbrowser.open(url + "index.html")
    return True


def close_when_done():
    """Close after the last window does, but let a post that is being uploaded finish first."""
    gevent.sleep(1.5)
    while studio.upload_status()["running"] and not eel._websockets:
        gevent.sleep(1)
    if not eel._websockets:
        sys.exit()


def use_log_when_hidden():
    """Started from an icon, there is no terminal, so keep messages in a file instead."""
    if sys.stdout is not None and sys.stderr is not None:
        return False
    folder = data_dir()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "reroll.log")
    lines = []
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as file:
            lines = file.read().splitlines()[-300:]
    restore(lines)
    # Start from the recent lines, so the file can't grow without limit.
    log = open(path, "w", encoding="utf-8", buffering=1)
    log.writelines(line + "\n" for line in lines)
    sys.stdout = sys.stderr = log
    return True


def main():
    hidden = use_log_when_hidden()
    try:
        run()
    except Exception as error:
        if not hidden:
            raise
        traceback.print_exc()
        if sys.platform == "win32":
            text = f"Reroll couldn't start.\n\n{error}\n\nDetails: {sys.stdout.name}"
            ctypes.windll.user32.MessageBoxW(None, text, "Reroll", 0x10)
        sys.exit(1)


def run():
    parser = argparse.ArgumentParser(prog="reroll", description="Prepare and post Instagram photo dumps.")
    parser.add_argument("command", nargs="?", choices=["shortcut"], help="shortcut: add a Reroll icon (Windows)")
    parser.add_argument("--demo", action="store_true", help="try the app with illustrated photos; uploading is off")
    parser.add_argument("--port", type=int, default=0, help="port to use (default: any free port)")
    parser.add_argument("--no-window", action="store_true", help="start without opening a window")
    options = parser.parse_args()
    if options.command == "shortcut":
        try:
            print("Reroll is ready to open from:", *create_shortcuts(), sep="\n  ")
        except OSError as error:
            sys.exit(str(error))
        return
    if options.no_window and not options.port:
        parser.error("--no-window needs --port")
    if options.demo:
        with tempfile.TemporaryDirectory(prefix="reroll-demo-", ignore_cleanup_errors=True) as folder:
            start(folder, demo=True, port=options.port, open_window=not options.no_window)
    else:
        start(data_dir(), port=options.port, open_window=not options.no_window)


if __name__ == "__main__":
    main()
