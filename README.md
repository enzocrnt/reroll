<p align="center"><img src="reroll/web/icon.svg" alt="" width="84"></p>
<h1 align="center">Reroll</h1>
<p align="center"><b>Still picking photos? Just reroll.</b><br>
You took hundreds of photos, and now you can't decide which ones to post. Reroll is a free app that picks for you. Choose a day, a trip or a whole year, and it pulls up to 20 at random from your own folders. Keep the ones you like, reroll the rest, and post them to Instagram as a carousel.</p>
<p align="center"><a href="https://enzocrnt.github.io/reroll/demo/"><b>Try the online demo</b></a> · <a href="https://enzocrnt.github.io/reroll/">Website</a> · <a href="#install">Install</a></p>

![Reroll showing 20 sample photos from June 2024 beside a preview of the Instagram post](docs/choose.jpg)

*Screenshot made with the built-in sample photos.*

## Why I built it

I had years of phone photos on an external drive and wanted to post them one day at a time. Finding each day's photos, choosing a set and uploading it took far longer than it should. This app does the searching, copying and uploading, and leaves the choosing to me.

## Features

- **Works with any folder layout.** It finds dates from filenames, photo metadata, or the file's modified time.
- **Instant rerolls.** Lock the photos you like and reroll the rest.
- **See the post first.** An Instagram-style preview follows your order, caption and photo shape.
- **Crop and rotate.** Move, zoom or turn each photo to any angle in the queue. Only the copy that gets posted is cropped.
- **A day, a trip or a year.** Pick a day, range, month, year or everything. Longer periods are spread evenly, so one busy day doesn't take over.
- **Change your mind.** Undo a reroll, or edit a batch that's already in the queue.
- **Your order.** Drag photos, or move them with Alt + arrow keys.
- **Skips what you've posted** or queued, and jumps over days with no photos. The calendar marks days you've posted from.
- **Safe with your files.** Originals are only read and copied. Removed batches go to the Recycle Bin or Trash. If Windows can't recycle one, Reroll keeps it and tells you why.
- **Honest upload results.** If Instagram doesn't confirm a post, the app says so instead of assuming it worked.
- **Fixes wrong camera clocks.** Add or subtract time for one camera, and its files move to the right day. The files themselves aren't changed.
- **iPhone photos.** HEIC files are converted to JPEG for posting.

## Install

You need [Python 3.11 or newer](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads). On Windows, tick *Add python.exe to PATH* in the Python installer.

```
python -m pip install "reroll @ git+https://github.com/enzocrnt/reroll"
python -m reroll shortcut
```

The second command puts a Reroll icon on your Windows desktop and in the Start menu, so you can open it without a terminal.

To try it with sample photos first, run `python -m reroll --demo`. Demo mode uses illustrated photos and can't post anything. On macOS and Linux, see the [install steps on the website](https://enzocrnt.github.io/reroll/#install).

To work on the code instead:

```
git clone https://github.com/enzocrnt/reroll.git
cd reroll
python -m venv .venv
```

Activate the environment with `.venv\Scripts\activate` on Windows, or `source .venv/bin/activate` on macOS and Linux. Then run `pip install -r requirements-dev.txt` and `python app.py --demo`.

## Use it with your photos

Posting also needs Google Chrome.

1. Double-click the Reroll icon, or run `python -m reroll`.
2. Choose your **source folder** (your photos) and **destination folder** (where copies for posting go).
3. Pick a day or a longer period, reroll, and save the batch to the queue.
4. In **Queue**, write the caption and select **Post to Instagram**. Keep the Chrome window open until it finishes. The first time, log in to Instagram in the Chrome window that opens. The app never sees your password.

Your settings, photo index and Chrome session stay on your computer. The `database` folder contains your Instagram session, so don't share it.

## How it works

| Part | Job |
| --- | --- |
| `reroll/app.py` | Connects the web interface to Python, using Eel |
| `reroll/studio.py` | App logic, separate from the interface |
| `reroll/media_index.py` | SQLite index of the source folder |
| `reroll/batches.py` | Staged and posted batches, stored as normal folders |
| `reroll/crop.py` | Crops and rotates photos for posting, using Pillow |
| `reroll/uploader.py` | Posts through instagram.com, using Selenium |
| `reroll/web/` | Interface in plain HTML, CSS and JavaScript |
| `site/` | Website and online demo, built by `tools/build_site.py` |

### Making rerolls fast

The first version searched the whole photo folder on every reroll. Now a background scan builds an index, later scans only read new or changed files, and a reroll only queries the index and checks that the chosen files are still there.

| 20,000 generated files, internal drive | Time |
| --- | ---: |
| Original search, on every reroll | 597 ms |
| Indexed reroll | 1.2 ms |
| First scan | 736 ms |
| Later scan | 99 ms |

Results vary by computer and drive. Measure yours with `python scripts/benchmark.py`.

### Never posting twice by accident

Before clicking Share, the app saves the batch as *unconfirmed*. If Chrome crashes or Instagram never answers, the batch stays in the queue with a warning to check your profile first.

## Tests

```
pip install -r requirements-dev.txt
python -m pytest -n 4
```

The uploader tests run real Chrome against a local stand-in page. They never contact Instagram.

## Limits

- Posting depends on Instagram's website in English. If Instagram changes its page, the selectors in `reroll/uploader.py` may need an update.
- Instagram may restrict accounts that use automation. Use it at your own risk.
- Choosing a photo shape depends on Instagram's crop control. If Reroll can't find it, it stops before sharing.
- Supported files: JPEG, PNG, HEIC, WebP, AVIF, TIFF, BMP, MP4 and MOV. Camera RAW files (ARW, NEF, CR2) are skipped.
- Video dates come from the filename, Sony camera metadata, or the modified time. Metadata from other cameras isn't read yet.
- A clock correction applies to all files from that camera, not to a range of dates.

This project isn't affiliated with Instagram or Meta.

## Releases

See the [changelog](CHANGELOG.md). To publish a version, update `reroll/__init__.py` and `CHANGELOG.md`, then push a matching tag such as `v3.0.0`.

## License

[MIT](LICENSE). Icons and other work by others are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
