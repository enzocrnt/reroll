"""Starts Reroll: connects the web interface to the app's logic."""

import argparse
import ctypes
import functools
import os
import subprocess
import sys
import tempfile
import traceback
from urllib.parse import urlsplit

import bottle
import eel
import gevent
from eel import chrome

from reroll import __version__
from reroll.demo import create_demo_folders
from reroll.paths import WEB_DIR, data_dir
from reroll.shortcut import create_shortcuts
from reroll.studio import USER_ERRORS, Studio

LOCAL_HOSTS = {"localhost", "127.0.0.1"}

studio = None


def in_background(function, *args):
    """Run slow work on another thread so the interface stays responsive."""


    def run():
        # Errors are returned, not raised: gevent prints a traceback for anything raised here.
        try:
            return function(*args), None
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
            print(f"[{function.__name__}] {type(error).__name__}: {error}")
            return {"ok": False, "error": "Something went wrong. Details are in the terminal, or in reroll.log."}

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
def start_scan():
    studio.start_scan()


@expose
def get_scan_status():
    return studio.scan_status()


@expose
def get_calendar():
    return in_background(studio.calendar)


@expose
def get_cameras():
    return in_background(studio.cameras)


@expose
def save_clock_corrections(corrections):
    in_background(studio.save_clock_corrections, corrections)


@expose
def pick_media(day, kind, count, exclude_ids, include_posted):
    return in_background(studio.pick, day, kind, count, exclude_ids, include_posted)


@expose
def get_batches():
    return in_background(studio.batches)


@expose
def create_batch(day, media_ids):
    return in_background(studio.create_batch, day, media_ids)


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
    if host.hostname not in LOCAL_HOSTS or (origin and urlsplit(origin).netloc != host.netloc):
        raise bottle.HTTPResponse("Forbidden", 403)


@bottle.route("/thumbnail/<media_id:int>")
def serve_thumbnail(media_id):
    try:
        path = in_background(studio.thumbnail, media_id)
    except Exception as error:  # Usually the photo is damaged or was moved after the last scan.
        print(f"[Preview] {type(error).__name__}: {error}")
        path = None
    if not path:
        raise bottle.HTTPError(404)
    return bottle.static_file(os.path.basename(path), root=os.path.dirname(path))


@bottle.route("/media/<media_id:int>")
def serve_media(media_id):
    found = studio.media_file(media_id)
    if not found:
        raise bottle.HTTPError(404)
    root, rel_path = found
    return bottle.static_file(rel_path, root=root)


def start(folder, demo=False, port=0, open_window=True):
    global studio
    studio = Studio(folder, demo=demo)
    if demo:
        source, destination = create_demo_folders(folder)
        studio.config.update(source, destination)
    if studio.config.is_complete and os.path.isdir(studio.config.source_dir):
        studio.start_scan()
    eel.init(WEB_DIR)
    mode = ("chrome" if chrome.find_path() else "default") if open_window else None
    eel.start("index.html", mode=mode, port=port, cmdline_args=["--start-maximized"])


def use_log_when_hidden():
    """Started from an icon, there is no terminal, so keep messages in a file instead."""
    if sys.stdout is not None and sys.stderr is not None:
        return False
    folder = data_dir()
    os.makedirs(folder, exist_ok=True)
    log = open(os.path.join(folder, "reroll.log"), "w", encoding="utf-8", buffering=1)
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
    parser.add_argument("--demo", action="store_true", help="try the app with generated photos; uploading is off")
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
