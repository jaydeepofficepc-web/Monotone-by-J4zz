<p align="center"><img src="docs/logo.png" width="160" alt="Monotone logo"></p>

<h1 align="center">Monotone</h1>
<p align="center"><b>Developed by J4zz</b> · Version 1.1.0</p>

A minimal, black & white macOS app for watching, saving and downloading YouTube videos, built with Python, Qt (PySide6) and **yt-dlp**.

The logo is one circle, half white and half black, with a play button that flips colour where the halves meet: *one tone, two sides*.

![Watch — dark](docs/watch-dark.png)

| Library | Your YouTube | Full screen |
|---|---|---|
| ![](docs/library.png) | ![](docs/library-youtube.png) | ![](docs/fullscreen.png) |

| Light mode | Downloads | Quality picker |
|---|---|---|
| ![](docs/watch-light.png) | ![](docs/downloads.png) | ![](docs/download-dialog.png) |

## What's new in 1.1.0

- **Sign in with YouTube** through your browser. Your liked videos, Watch later, history, subscriptions and playlists appear in the Library.
- **Library with your own folders:** save any video, create, name, rename and delete folders. Everything is still there every time you open the app.
- **Offline copies:** keep saved videos on your Mac and watch them without internet.
- **Resume:** saved videos continue where you stopped.
- **Full-screen controls:** seek bar, time and duration, play / pause, previous / next, ±10 s, volume and an exit button. They fade away while you watch.
- **New logo**, plus a version number and a *What's new* note after every update (Settings → About).

## Features

- **Play YouTube videos** in-app, up to 4K (Quality menu under the player). HD streams are played as separate video + audio streams, kept in sync.
- **Playlists, channels & search:** paste a playlist or channel link, or just type a search. Click any video to play it. Videos autoplay one after another.
- **Download in any quality:** every resolution, frame rate and codec the video has (4K/1440p/1080p60/… · H.264/VP9/AV1), with the file size shown.
- **Audio only:** MP3 (320/256/192/128), M4A, FLAC, WAV, Opus, or the original audio streams untouched. Title, artist and cover art are embedded.
- **Thumbnails:** every available resolution, saved as JPG.
- **Download a whole playlist:** tick videos (or *Select all*), then *Download selected* and pick a quality.
- **Simultaneous downloads:** 1–10 at once (default 3), extras wait in a queue.
- **Live percentage** for each download, plus size, speed and time left.
- **Cancel** any download mid-way. Partial files are cleaned up.
- **Download location:** the **"Ask for every download"** tick box sits above the default folder (Downloads page and Settings).
  - Ticked: a folder picker opens for every download.
  - Unticked: everything goes to the default folder you set.
- **Dark / light mode** toggle (bottom of the sidebar, or ⌘⇧L) with a smooth cross-fade.
- Drag a link onto the window to open it.

## Library and saved videos

- Press **Save** under the player (or ⌘S) and tick one or more folders, or choose **New folder…** to make one and name it. Right-click any video in a list for the same menu.
- In the **Library** page, **+** creates a folder. Right-click a folder (or use **⋯**) to rename or delete it, and double-click a folder to rename it. **Saved** is the built-in default folder.
- **Play all** plays a folder in order. Filter, select several videos, then **Keep offline**, **Remove** or **Download**.
- **Keep offline copy** stores the video as a normal MP4 in `~/Movies/Monotone Library` (you can change the folder and quality in Settings → Library). Offline videos show an *Offline* mark and play without internet. If the file goes missing, Monotone streams the video instead.
- Where it's stored: folders and saved videos live in a small database at `~/Library/Application Support/Monotone/library.db`, with thumbnails cached next to it, so the Library loads instantly and works offline.

## YouTube sign-in

![Sign in](docs/sign-in.png)

Monotone never asks for your password. It uses the YouTube sign-in that's already in your browser:

1. Click **Sign in** at the bottom of the sidebar.
2. Pick your browser (Chrome, Safari, Firefox, Brave, Edge, Arc/Chromium, Opera, Vivaldi). **Open YouTube sign-in in this browser** opens it if you aren't signed in yet.
3. Click **Connect**.

Monotone copies **only YouTube/Google cookies** into a private file (readable only by you) and re-reads them every 30 minutes and at every launch. You stay signed in as long as your browser is, and signing out in the browser signs you out here too. It never changes anything in your browser. **Sign out** deletes the private copy.

- **Chrome, Brave, Edge, Opera, Vivaldi:** macOS asks once whether Monotone may use the browser's "Safe Storage" key. Choose **Always Allow**.
- **Safari:** turn on Monotone in System Settings → Privacy & Security → **Full Disk Access**.

Signed in, the Library shows **Liked videos, Watch later, History, Subscriptions** and **Your playlists**. Age-restricted videos play, and "confirm you're not a bot" checks are much rarer.

## Automatic updates for every component

Settings → **Components** lists everything Monotone needs, with installed version, latest version and status:

![Components](docs/components.png)

| Component | What it's for | How it updates |
|---|---|---|
| yt-dlp, yt-dlp-ejs | Download engine + YouTube challenge solver | automatic |
| requests, urllib3, certifi, charset-normalizer, idna, websockets, mutagen, brotli, pycryptodomex, packaging | Everything yt-dlp and the updater depend on | automatic |
| Deno | JavaScript runtime YouTube requires | automatic |
| ffmpeg | Merging video + audio, audio conversion | automatic (Homebrew's copy is preferred if you have one) |
| Qt (PySide6) | The interface itself | automatic when run from source; in the built app it comes with the app, so re-run `./build_mac.sh` to update it |

**Automatic:** it checks at launch and then every 6 hours (you can change this to every hour, every day, or launch only). New versions install in the background, and a **"Apply updates"** button appears in the sidebar. Click it to restart into the new versions. If you untick *Install updates automatically*, you'll just be told when updates are available.

**Manual:** **Check for updates** shows what's new without installing, **Update all** installs it, **Restart to apply** switches over. From Terminal: `Monotone --check-updates` (add `--dry-run` to only look).

**Safety:**
1. Updates come from PyPI and must match its SHA-256 checksum.
2. It picks the newest version that has a build for *your* Mac and Python.
3. Versions are resolved against each package's own requirements. For example, yt-dlp pins yt-dlp-ejs, so they're never mismatched.
4. New packages are test-started in a separate process before they're accepted. New tools must run successfully first.
5. **Boot guard:** if a launch with new components fails to start, the next launch automatically goes back to the last working set. It also skips that version and takes the next-newest one instead.
6. **Use bundled versions** puts everything back to what shipped with the app.

## Built to keep working

| Protection | What it does |
|---|---|
| **Self-updating components** | See above |
| **Client fallbacks** | If YouTube refuses a request, it automatically retries with other YouTube clients (tv, safari, mweb, android_vr, …). |
| **Format fallbacks** | If an exact quality disappears, it falls back to the closest lower quality instead of failing. |
| **Retries with back-off** | 15 network retries per file and fragment, and it resumes interrupted downloads. |
| **Bundled tools** | ffmpeg and deno ship inside the app. |
| **Browser sign-in** | Signed in, "confirm you're not a bot" and age-restricted videos just work. |
| **Plain-English errors** | e.g. "This video is private." instead of a stack trace. |

No tool can promise zero errors: private, members-only or removed videos can't be downloaded by anyone. Monotone retries everything that *can* be fixed by retrying.

## Install on your Mac

You need **Python 3.10+** (`brew install python` if you don't have it).

### Option A: build the standalone app (recommended)

```bash
cd Monotone
./build_mac.sh
```

This creates `dist/Monotone.app` and `dist/Monotone.dmg`. Drag **Monotone.app** into **Applications**. The app is fully self-contained, so Python isn't needed to run it afterwards. The first build takes a few minutes.

> If macOS says the app "can't be opened", right-click it → **Open** → **Open** (only needed once, because the app is self-signed).

### Option B: run from source

Double-click `run_from_source.command`, or:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

## Keyboard shortcuts

| Key | Action |
|---|---|
| Space / K | Play / pause |
| ← / → | Back / forward 5 s |
| J / L | Back / forward 10 s |
| F, double-click | Full screen (Esc, F or the exit button to leave) |
| ↑ / ↓ (full screen) | Volume |
| N / P (full screen) | Next / previous video |
| M | Mute |
| ⌘S | Save the current video to a folder |
| ⌘L | Focus the search bar |
| ⌘1 / ⌘2 / ⌘3 / ⌘4 | Watch / Library / Downloads / Settings |
| ⌘⇧L | Toggle dark / light |

## Troubleshooting

- **"Confirm you're not a bot" / age-restricted:** sign in (sidebar → **Sign in**).
- **Sidebar says "Not signed in · Fix":** the browser's sign-in couldn't be read. Make sure you're still signed in to YouTube in that browser, then click it and **Connect** again. For Safari, check Full Disk Access.
- **Something stopped working after a YouTube change:** Settings → Components → *Check for updates* → *Update all* → *Restart to apply*.
- **Health check:** `dist/Monotone.app/Contents/MacOS/Monotone --selftest` prints the yt-dlp version, ffmpeg and the JavaScript runtime it found.
- Settings, the Library database and downloaded component updates live in `~/Library/Application Support/Monotone/`.

## Versions and updates

The version is shown at the bottom of the sidebar and in **Settings → About**, with a **What's new** list. After an update, Monotone shows what changed the first time it opens. Its download engine and components update themselves automatically (see above). A new version of the app itself, like 1.1.0, is installed by re-running `./build_mac.sh` with the new files.

## Project layout

```
run.py                 entry point
monotone/
  app.py               main window: Watch, Library, Downloads, Settings pages
  library.py           saved videos, folders, offline copies (SQLite)
  library_ui.py        Library page, sign-in, About / What's new
  account.py           YouTube sign-in through the browser
  changelog.py         release notes
  player.py            video player (dual-stream HD + A/V sync, full-screen controls)
  streamproxy.py       local proxy: chunked range requests with yt-dlp headers
  downloads.py         concurrent queue, progress, cancel, retries, cleanup
  engine.py            yt-dlp integration, format catalogue, fallbacks
  dialogs.py           quality picker (Video / Audio / Thumbnail), batch picker
  updater.py           component updates: resolve, verify, stage, boot guard
  update_service.py    update scheduling + Settings → Components panel
  theme.py             monochrome design system + vector icons
  widgets.py           list delegate, thumbnails, toasts, async jobs
build_mac.sh           builds Monotone.app + .dmg with PyInstaller
```

Please only download content you have the right to download, and respect YouTube's Terms of Service and creators' rights.
