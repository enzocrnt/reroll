"""Runs the real app in demo mode, to check who can reach it and that its own page still works."""

import json
import socket
import subprocess
import sys
import time
import urllib.request

import pytest
import websocket
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from reroll.app import free_port
from tools.build_site import ROOT


@pytest.fixture
def port():
    """A new copy for each test, because the app closes when its last page does."""
    port = free_port()
    command = [sys.executable, "-m", "reroll", "--demo", "--no-window", "--port", str(port)]
    app = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(150):
            try:
                urllib.request.urlopen(f"http://localhost:{port}/reroll-is-running", timeout=2).close()
                break
            except OSError:
                assert app.poll() is None, "The app stopped while starting."
                time.sleep(0.2)
        yield port
    finally:
        app.terminate()
        app.wait(10)


def test_other_devices_cannot_connect(port):
    addresses = {info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    for address in addresses - {"127.0.0.1", "127.0.1.1"}:
        with pytest.raises(OSError):
            socket.create_connection((address, port), timeout=2).close()


def ask_for_state(port, **options):
    """Connect as a page would, and return the app's answer, or "" when it hangs up instead."""
    try:
        page = websocket.create_connection(f"ws://localhost:{port}/eel?page=index.html", timeout=5, **options)
        page.send(json.dumps({"call": 1, "name": "get_state", "args": []}))
        return page.recv()
    except (ConnectionError, websocket.WebSocketConnectionClosedException, websocket.WebSocketBadStatusException):
        return ""


def test_only_its_own_page_can_call_the_app(port):
    assert ask_for_state(port, origin="https://evil.example") == ""
    assert ask_for_state(port, origin="http://localhost:1") == ""
    assert ask_for_state(port, origin="http://evil.example", host="evil.example") == ""  # A changed DNS record.
    # Last, so it also proves the app was still running for the others.
    assert json.loads(ask_for_state(port, origin=f"http://localhost:{port}"))["value"]["ok"]


def test_the_app_works_with_its_security_policy(port):
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    driver = webdriver.Chrome(options=options)
    try:
        driver.get(f"http://localhost:{port}/index.html")
        WebDriverWait(driver, 20).until(lambda _: driver.find_elements(By.CSS_SELECTOR, ".grid .tile img"))
        WebDriverWait(driver, 20).until(lambda _: driver.execute_script(
            "return [...document.querySelectorAll('.grid .tile img')].every(image => image.naturalWidth)"))
        assert [entry for entry in driver.get_log("browser") if entry["level"] == "SEVERE"] == []
    finally:
        driver.quit()
