# Changelog

Reroll uses [semantic versioning](https://semver.org). Versions before 3.0.0 are described on the [Releases page](https://github.com/enzocrnt/reroll/releases).

## v3.0.0 - Reroll: Instant Rerolls, Any Folder & One-Click Launch

*Released 2026-12-26*

Instagram Dump Automation is now **Reroll**. This version is a rebuild that anyone can install and use with their own folders, not only the computer it was made on.

**[Try the online demo](https://enzocrnt.github.io/reroll/demo/)** · **[Website](https://enzocrnt.github.io/reroll/)**

### Highlights

- **Instant rerolls:** Reroll scans your folder once and remembers it, instead of searching the whole drive every time. In a real folder of 10,763 files, a reroll went from as much as 3.3 seconds to about 0.05.
- **Any folder layout:** You choose where your photos are and where copies go. Dates come from filenames, photo details or the file's modified time, so nothing needs sorting first.
- **Opens from an icon:** One command adds Reroll to the Windows desktop and Start menu. After that, no terminal is needed.

### Added

- First-run setup for choosing your source and destination folders
- Demo mode with sample photos, in the app and online
- Posted photos stay out of new rolls, with a switch to include them again
- Day arrows that jump straight to the next day with photos
- Upload progress in the app
- Camera clock correction, for cameras set to the wrong time
- HEIC (iPhone) photos, converted to JPEG for posting
- Batches of any size from 1 to 20 files
- macOS and Linux support
- MIT license

### Changed

- Photos are previewed from small thumbnails and copied only when you save a batch
- The photo/video filter applies before picking, so every slot gets filled
- Settings, the photo index and the Instagram session are kept in your user app folder when Reroll is installed

### Fixed

- A failed or timed-out upload is no longer marked as posted. Reroll asks you to check your profile first
- Posted batches are never overwritten by a new batch from the same day
- A disconnected drive shows a clear message instead of stopping the app

### Removed

- Built-in default folder paths
- Unused dashboard, picker and AI caption code

### Install

You need [Python 3.11 or newer](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads). Posting also needs Google Chrome. In PowerShell:

```powershell
python -m pip install "reroll @ git+https://github.com/enzocrnt/reroll@v3.0.0"
python -m reroll shortcut
```

For macOS and Linux, see the [install steps on the website](https://enzocrnt.github.io/reroll/#install).

### Upgrading from v2.4.0

Install v3.0.0 as above, then choose your folders and log in to Instagram again. Your old settings aren't imported. If you choose the same destination folder, your existing `STAGED_` and `POSTED_` batches are recognized.

### Known limits

- Posting was tested against a local stand-in for Instagram, not yet with a real post. Check your profile after your first one.
- Posting needs Instagram in English, and may need an update when Instagram changes its website. Instagram may restrict accounts that use automation.
- Windows may permanently delete a removed batch if the Recycle Bin can't hold it, for example because of very long folder paths. Your original photos aren't affected.
