import json
import re

from tools.build_site import OWNER, ROOT, build


def test_site_and_demo_are_complete(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "someone/project")
    site = tmp_path / "site"
    build(site)
    page = (site / "index.html").read_text("utf-8")
    assert 'content="https://someone.github.io/project/img/' in page
    for path in re.findall(r'(?:src|href)="([^":#{]+)"', page):
        assert (site / path).exists(), path

    script = (site / "site.js").read_text("utf-8").split("const PHOTOS = [")[1].split("\n];")[0]
    photos = re.findall(r'\["([\w-]+)", "', script)
    assert len(photos) == 36 and all((site / "photos" / f"{name}.jpg").exists() for name in photos)
    for path in re.findall(r"url\(([^)]+)\)", (site / "site.css").read_text("utf-8")):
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


def test_policy_pages_are_complete_and_linked(tmp_path):
    site = tmp_path / "site"
    build(site)
    pages = {name: (site / name).read_text("utf-8") for name in ("index.html", "privacy.html", "terms.html", "demo/index.html")}
    for name, page in pages.items():
        assert "{{" not in page, name
        assert "Content-Security-Policy" in page, name
        assert name == "privacy.html" or "ot affiliated with" in page, name
        for target in re.findall(r'(?:src|href)="([^":{]+)"', page):
            path, _, section = target.partition("#")
            file = (site / name).parent / path if path else site / name
            file = file / "index.html" if file.is_dir() else file
            assert file.exists(), (name, target)
            assert not section or section.startswith("i-") or f'id="{section}"' in file.read_text("utf-8"), (name, target)
    for name in ("privacy.html", "terms.html"):
        assert OWNER in pages[name] and name in pages["index.html"] and f"../{name}" in pages["demo/index.html"]


def test_privacy_page_matches_what_the_site_stores_and_loads(tmp_path):
    site = tmp_path / "site"
    build(site)
    code = {path: path.read_text("utf-8") for path in site.rglob("*") if path.suffix in {".html", ".js", ".css"}}
    everything = "\n".join(code.values())
    assert set(re.findall(r"(?:local|session)Storage\.\w+\('?([\w-]+)", everything)) == {"reroll-demo"}
    assert "localStorage.setItem" not in everything
    for word in ("document.cookie", "indexedDB", "sendBeacon", "XMLHttpRequest", "@import", "<iframe", "<style"):
        assert word not in everything, word
    # Nothing is loaded from another website. Links that people choose to follow are fine.
    for path, text in code.items():
        assert not re.search(r'<(?:script|img|link|video)[^>]+(?:src|href)="(?:https?:)?//', text), path
        assert not re.search(r"(?:url\(|fetch\(|import\()\s*['\"]?(?:https?:)?//", text), path


def test_every_image_has_a_text_alternative():
    for path in [*(ROOT / "site").rglob("*.html"), ROOT / "reroll" / "web" / "index.html"]:
        for tag in re.findall(r"<img[^>]*>", path.read_text("utf-8")):
            assert "alt=" in tag, (path.name, tag)
