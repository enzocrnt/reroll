# Changelog

Reroll uses [semantic versioning](https://semver.org). Versions before 3.0.0 are described on the [Releases page](https://github.com/enzocrnt/reroll/releases).

## v3.2.1 - Previews That Always Show

*Released 2027-01-03*

**[Try the online demo](https://enzocrnt.github.io/reroll/demo/)** · **[Website](https://enzocrnt.github.io/reroll/)**

### Highlights

- **No more random "No preview":** Photos no longer go missing when you reroll quickly
- **Move your folders freely:** Reroll finds moved photos by itself, even while it's open
- **More kinds of photos:** WebP, AVIF, TIFF, BMP and JFIF now work too

### Added

- WebP, AVIF, TIFF, BMP and JFIF photos, saved to the queue as JPEGs

### Fixed

- "No preview" on random photos when rerolling quickly. Requests for several photos at once could get mixed up
- "No preview" on photos that were moved to another folder. Reroll now follows moved files, leaves out ones that are gone, and rescans by itself
- "No preview" on photos cut off while copying, and on very large panoramas. A cut-off photo shows the part that's there
- 16-bit grayscale photos no longer look white

### Install or update

You need [Python 3.11 or newer](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads). Posting also needs Google Chrome. Close Reroll first if it's open, then in PowerShell:

```powershell
python -m pip install --upgrade "reroll @ git+https://github.com/enzocrnt/reroll@v3.2.1"
python -m reroll shortcut
```

For macOS and Linux, see the [install steps on the website](https://enzocrnt.github.io/reroll/#install).

### Known limits

- Camera RAW files (such as ARW, NEF and CR2) and GIFs are skipped
- The new photo types were tested with sample files, and have not been used in a real post yet
- Videos can't be cropped or rotated
- Posting works with Instagram in English, and Instagram may restrict accounts that use automation

## v3.2.0 - Crop, Rotate & a Calmer Look

*Released 2026-12-30*

**[Try the online demo](https://enzocrnt.github.io/reroll/demo/)** · **[Website](https://enzocrnt.github.io/reroll/)**

### Highlights

- **Crop and rotate:** In Queue, move, zoom or turn each photo to any angle, and see exactly what will be posted
- **A calmer look:** Neutral colors, with Queue, Posted and Calendar laid out around your photos
- **A calendar you can recognize:** Each day shows one of its photos, and days you've posted from are marked "Posted"

### Added

- Crop and rotate for photos in the queue: drag to move, drag outside the frame to rotate, scroll to zoom, or type an exact angle. Your originals never change, and Reset undoes it
- Your Instagram username in the post previews, set in Settings
- A cover photo for each day in the calendar

### Changed

- Each batch in the queue has its own card
- The post preview stays centered beside your photos on every page
- Reroll is now the last button on Create, after Undo and Save to queue

### Install or update

You need [Python 3.11 or newer](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads). Posting also needs Google Chrome. Close Reroll first if it's open, then in PowerShell:

```powershell
python -m pip install --upgrade "reroll @ git+https://github.com/enzocrnt/reroll@v3.2.0"
python -m reroll shortcut
```

For macOS and Linux, see the [install steps on the website](https://enzocrnt.github.io/reroll/#install).

### Known limits

- Cropped photos matched the preview in tests, but have not been used in a real post yet
- Videos can't be cropped or rotated
- Posting works with Instagram in English, and Instagram may restrict accounts that use automation

## v3.1.0 - A New Look, a Post Preview & Longer Dumps

*Released 2026-12-27*

**[Try the online demo](https://enzocrnt.github.io/reroll/demo/)** · **[Website](https://enzocrnt.github.io/reroll/)**

### Highlights

- **New purple interface:** Separate pages for Create, Queue, Posted, Calendar and Settings, with dark and light themes
- **See the post before you post it:** An Instagram-style preview follows your photos, order, caption and shape
- **More than one day:** Make a set from a range, several days, a month, a year, all time, or this date in past years

### Added

- Photo shape for each post: square, 4:5, wide or original
- Editing for batches in the queue: rearrange, replace or change the number of photos, and keep the caption
- Undo for rerolls
- Large view of any photo or video
- Options for which time periods and details appear on the Create page, plus "Oldest first"
- Posted page with everything you've posted, and a calendar that marks days you've already posted from
- Activity log in Settings

### Changed

- Sets from longer periods are spread evenly, so one busy day doesn't take over
- Rerolls prefer photos you haven't just seen, and skip photos already in the queue
- Large screens are filled evenly, with bigger photos, preview and text
- Your choices are remembered the next time you open Reroll

### Fixed

- Opening Reroll twice no longer starts a second copy, which could interrupt a post
- Closing Reroll during a post now lets the post finish first
- If Chrome's window closes during a post, Reroll says at which step
- Logging in to Instagram can continue in a new tab
- Reroll no longer waits for a login when you're already logged in. If it can't find Instagram's Create button, it asks you to click it, then does the rest
- Posting works with Instagram's late 2026 layout, without a wait of over two minutes before the caption
- Removing a batch no longer risks deleting it permanently. Windows does that without asking when a path is too long or the Recycle Bin can't hold it, so Reroll now stops and explains
- Photos no longer fail to load when the page changes while they're loading

### Install or update

You need [Python 3.11 or newer](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads). Posting also needs Google Chrome. Close Reroll first if it's open, then in PowerShell:

```powershell
python -m pip install --upgrade "reroll @ git+https://github.com/enzocrnt/reroll@v3.1.0"
python -m reroll shortcut
```

For macOS and Linux, see the [install steps on the website](https://enzocrnt.github.io/reroll/#install).

### Known limits

- Real posts of 10 and 20 files worked, but only with the shape Instagram suggests. Choosing a photo shape was tested against a local stand-in, not yet with a real post. If Reroll can't find Instagram's crop control, it stops before anything is shared
- Batches made with v3.0.0 keep the shape Instagram suggests until you choose one
- Posting works with Instagram in English, and Instagram may restrict accounts that use automation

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
