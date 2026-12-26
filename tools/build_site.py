"""Build the website and online demo into _site.

The demo is the app's real interface with generated photos and a small stand-in for Python.
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from reroll import __version__  # noqa: E402
from reroll.demo import create_demo_folders  # noqa: E402
from reroll.media_index import MediaIndex  # noqa: E402
from reroll.thumbnails import thumbnail  # noqa: E402

BADGE = """
    <a class="online-demo" href="../#install"><b>Online demo</b> Sample photos, and nothing is really posted. <u>Get Reroll</u></a>
    <style>
        .online-demo { position: fixed; bottom: 16px; left: 50%; z-index: 4; width: max-content; max-width: calc(100vw - 24px);
            padding: 9px 16px; border: 1px solid #3d5a78; border-radius: 99px; background: #0d1a27; color: #e6f3ff;
            font-size: 13px; text-align: center; text-decoration: none; transform: translateX(-50%); }
        .online-demo b { margin-right: 6px; color: #6cc1ff; }
        body { padding-bottom: 64px; }
        .toast { bottom: 72px; }
    </style>
</body>"""


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"Expected exactly one: {old}")
    return text.replace(old, new)


def build(output):
    shutil.rmtree(output, ignore_errors=True)
    shutil.copytree(ROOT / "site", output)
    shutil.copy(ROOT / "reroll" / "web" / "icon.svg", output / "icon.svg")
    shutil.copytree(ROOT / "docs", output / "img")

    owner, _, repo = os.environ.get("GITHUB_REPOSITORY", "").partition("/")
    address = f"https://{owner}.github.io/{repo}/" if repo else ""
    page = output / "index.html"
    page.write_text(page.read_text("utf-8").replace("{{SITE}}", address), "utf-8", newline="\n")
    build_demo(output / "demo")


def build_demo(demo):
    web = ROOT / "reroll" / "web"
    for name in ("icon.svg", "style.css"):
        shutil.copy(web / name, demo / name)
    html = replace_once((web / "index.html").read_text("utf-8"), 'src="eel.js"', 'src="backend.js"')
    html = replace_once(html, "<title>Reroll</title>", "<title>Reroll · online demo</title>")
    html = replace_once(html, "\n</body>", BADGE)
    (demo / "index.html").write_text(html, "utf-8", newline="\n")
    script = (web / "script.js").read_text("utf-8")
    script = replace_once(script, "`thumbnail/${id}`", "`thumbnail/${id}.jpg`")
    (demo / "script.js").write_text(script, "utf-8", newline="\n")

    (demo / "thumbnail").mkdir()
    with tempfile.TemporaryDirectory() as folder:
        source, _ = create_demo_folders(folder)
        index = MediaIndex(Path(folder) / "index.db")
        index.scan(source)
        media = []
        for day in index.calendar(source):
            for item in sorted(index.pick(source, day, count=1000), key=lambda row: row["name"]):
                preview = thumbnail(folder + "/previews", os.path.join(source, item["rel_path"]), item["id"], 0)
                shutil.copy(preview, demo / "thumbnail" / f"{item['id']}.jpg")
                media.append({key: item[key] for key in ("id", "name", "kind", "camera", "recorded_at")})
    (demo / "data.json").write_text(json.dumps({"version": __version__, "media": media}), "utf-8")


if __name__ == "__main__":
    build(ROOT / "_site")
    print("Built _site")
