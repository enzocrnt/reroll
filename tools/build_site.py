"""Build the website and online demo into _site.

The demo is the app's real interface with illustrated photos and a small stand-in for Python.
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from reroll import __version__  # noqa: E402
from reroll.demo import create_demo_folders  # noqa: E402
from reroll.media_index import MediaIndex  # noqa: E402
from reroll.thumbnails import thumbnail  # noqa: E402

OWNER = "enzocrnt"  # The name shown on the privacy and terms pages.

# GitHub Pages can't send security headers, so each page carries its own policy.
POLICY = """<meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'">"""
BADGE = """
        <p class="online-demo"><b>Online demo</b> Sample photos, and nothing is really posted. What you type stays in this tab.
            Not affiliated with Instagram or Meta. <a href="../#install">Get Reroll</a> · <a href="../privacy.html">Privacy</a> · <a href="../terms.html">Terms</a></p>"""


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"Expected exactly one: {old}")
    return text.replace(old, new)


def build(output):
    shutil.rmtree(output, ignore_errors=True)
    shutil.copytree(ROOT / "site", output)
    shutil.copy(ROOT / "reroll" / "web" / "icon.svg", output / "icon.svg")
    shutil.copytree(ROOT / "docs", output / "img")

    (output / "photos").mkdir()
    for path in (ROOT / "reroll" / "samples").glob("*.jpg"):
        with Image.open(path) as image:
            image.thumbnail((600, 600))
            image.save(output / "photos" / path.name, quality=78, optimize=True, progressive=True)

    owner, _, repo = os.environ.get("GITHUB_REPOSITORY", "").partition("/")
    address = f"https://{owner}.github.io/{repo}/" if repo else ""
    for page in output.glob("*.html"):
        html = replace_once(page.read_text("utf-8"), '<meta charset="utf-8">', POLICY)
        page.write_text(html.replace("{{SITE}}", address).replace("{{OWNER}}", OWNER), "utf-8", newline="\n")
    build_demo(output / "demo")


def build_demo(demo):
    web = ROOT / "reroll" / "web"
    for path in web.iterdir():
        if path.name != "index.html":
            shutil.copy(path, demo / path.name)
    html = replace_once((web / "index.html").read_text("utf-8"), 'src="eel.js"', 'src="backend.js"')
    html = replace_once(html, "<title>Reroll</title>", "<title>Reroll · online demo</title>")
    html = replace_once(html, "    <main>", "    <main>" + BADGE)
    html = replace_once(html, '<meta charset="UTF-8">', POLICY)
    html = replace_once(html, "</head>", '    <link rel="stylesheet" href="demo.css">\n</head>')
    (demo / "index.html").write_text(html, "utf-8", newline="\n")

    (demo / "thumbnail").mkdir()
    with tempfile.TemporaryDirectory() as folder:
        source, _ = create_demo_folders(folder)
        index = MediaIndex(Path(folder) / "index.db")
        index.scan(source)
        media = []
        for day in index.calendar(source):
            for item in sorted(index.pick(source, day, count=1000), key=lambda row: row["name"]):
                preview = thumbnail(folder + "/previews", os.path.join(source, item["rel_path"]), str(item["id"]))
                shutil.copy(preview, demo / "thumbnail" / f"{item['id']}.jpg")
                media.append({key: item[key] for key in ("id", "name", "kind", "camera", "recorded_at")})
    (demo / "data.json").write_text(json.dumps({"version": __version__, "media": media}), "utf-8")


if __name__ == "__main__":
    build(ROOT / "_site")
    print("Built _site")
