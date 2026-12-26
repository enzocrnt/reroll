import json
import re

from tools.build_site import ROOT, build


def test_site_and_demo_are_complete(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/project")
    site = tmp_path / "site"
    build(site)
    page = (site / "index.html").read_text("utf-8")
    assert 'content="https://someone.github.io/project/img/' in page
    for path in re.findall(r'(?:src|href)="([^":#{]+)"', page):
        assert (site / path).exists(), path

    media = json.loads((site / "demo" / "data.json").read_text("utf-8"))["media"]
    assert len(media) > 50
    assert all((site / "demo" / "thumbnail" / f"{item['id']}.jpg").exists() for item in media)


def test_demo_backend_has_every_function_the_interface_calls(tmp_path):
    site = tmp_path / "site"
    build(site)
    script = "".join(path.read_text("utf-8") for path in (ROOT / "reroll" / "web").glob("*.js"))
    backend = (site / "demo" / "backend.js").read_text("utf-8")
    called = set(re.findall(r"call\('(\w+)'", script)) - {"save_folders", "choose_folder"}
    assert len(called) > 10
    assert not [name for name in called if f"async {name}(" not in backend]
