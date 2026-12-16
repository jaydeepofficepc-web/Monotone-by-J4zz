<p align="center"><img src="docs/logo.png" width="160" alt="Monotone logo"></p>

<h1 align="center">Monotone</h1>
<p align="center"><b>Developed by J4zz</b> · Version 1.3.0</p>

A minimal, black & white app for **macOS and Windows** for watching, saving and downloading YouTube videos, built with Python, Qt (PySide6) and **yt-dlp**.

The logo is one circle, half white and half black, with a play button that flips colour where the halves meet: *one tone, two sides*.

![Watch — dark](docs/watch-dark.png)

| Library | Full screen |
|---|---|
| ![](docs/library.png) | ![](docs/fullscreen.png) |

| Light mode | Downloads | Quality picker |
|---|---|---|
| ![](docs/watch-light.png) | ![](docs/downloads.png) | ![](docs/download-dialog.png) |

## What's new

**1.3.0:** Updates now come from this repository's releases: the app shows **Update ready** with the new version and its changelog and installs it in one click. Each version ships with tested components (no more background component updates). New Windows installer with administrator install, PATH and clean uninstall. Windows and Mac downloads are one folder each.

**1.2.0:** Monotone now runs on **Windows** too, with an installer and a portable zip. Both the Windows and Mac versions are built and tested automatically on every update.

**1.1.1:** YouTube sign-in has been removed. It needed Full Disk Access or Keychain permission and was often stopped by YouTube's captcha, and the app works better without it. Nothing else changed; your folders and offline copies stay as they are.

**1.1.0:**

- **Library with your own folders:** save any video, create, name, rename and delete folders. Everything is still there every time you open the app.
- **Offline copies:** keep saved videos on your computer and watch them without internet.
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
- **Dark / light mode** toggle (bottom of the sidebar, or ⌘⇧L / Ctrl+Shift+L) with a smooth cross-fade.
- Drag a link onto the window to open it.

## Library and saved videos

- Press **Save** under the player (or ⌘S / Ctrl+S) and tick one or more folders, or choose **New folder…** to make one and name it. Right-click any video in a list for the same menu.
- In the **Library** page, **+** creates a folder. Right-click a folder (or use **⋯**) to rename or delete it, and double-click a folder to rename it. **Saved** is the built-in default folder.
- **Play all** plays a folder in order. Filter, select several videos, then **Keep offline**, **Remove** or **Download**.
- **Keep offline copy** stores the video as a normal MP4 in `~/Movies/Monotone Library` (Windows: `Videos\Monotone Library`) (you can change the folder and quality in Settings → Library). Offline videos show an *Offline* mark and play without internet. If the file goes missing, Monotone streams the video instead.
- Where it's stored: folders and saved videos live in a small database at `~/Library/Application Support/Monotone/library.db`, with thumbnails cached next to it, so the Library loads instantly and works offline.

## Updates

Monotone gets its updates from this repository's **Releases**. When a new version is published, the app shows **Update ready** in the sidebar and a window with the new version number and its changelog:

![Update available](docs/update-available.png)

- **Download & install** fetches the new version and installs it: on Windows the installer runs and Monotone reopens; on Mac the app replaces itself and reopens. The Library, folders and settings stay.
- **Later** reminds you next time; **Skip this version** stays quiet until the version after it.
- It checks when Monotone opens and every 6 hours. Turn that off, or check by hand, in **Settings → Updates**.

Every version ships with exactly the components listed in [`requirements.txt`](requirements.txt) (yt-dlp, ffmpeg, deno, Qt…), all tested together before the release goes out. Nothing updates behind your back: if YouTube changes and a newer yt-dlp fixes it, it arrives as a new Monotone version.

> The update check reads the repository's public release information. While the repository is private, it shows "No update information is published yet" and the app works normally otherwise.

How to publish a new version: see **[RELEASING.md](RELEASING.md)**.

## Built to keep working

| Protection | What it does |
|---|---|
| **Tested releases** | Every version is built and tested on Windows and Mac before it's published. |
| **Client fallbacks** | If YouTube refuses a request, it automatically retries with other YouTube clients (tv, safari, mweb, android_vr, …). |
| **Format fallbacks** | If an exact quality disappears, it falls back to the closest lower quality instead of failing. |
| **Retries with back-off** | 15 network retries per file and fragment, and it resumes interrupted downloads. |
| **Bundled tools** | ffmpeg and deno ship inside the app. |
| **Plain-English errors** | e.g. "This video is private." instead of a stack trace. |

No tool can promise zero errors: private, members-only or removed videos can't be downloaded by anyone. Monotone retries everything that *can* be fixed by retrying.

## Get Monotone

Go to **[Releases](https://github.com/jaydeepofficepc-web/Monotone-by-J4zz/releases/latest)** and download the file for your computer. Each is **one folder with everything inside**: unzip it and double-click the installer.

| | Download | Then |
|---|---|---|
| 🪟 **Windows** 10 / 11 | `Monotone-Windows.zip` | Double-click **Install Monotone.exe** (asks for administrator permission) |
| 🍎 **Mac** (Apple chip) | `Monotone-Mac.zip` | Double-click **Install Monotone.command** |

Step-by-step guides, including how to build it yourself: [`windows/`](windows/) and [`mac/`](mac/).

The app code itself, in [`monotone/`](monotone/), is shared by both, so Windows and Mac always get the same features. Every change is built and tested automatically on real Windows and Mac machines (**Actions → Build**).

## Keyboard shortcuts

On Windows, use Ctrl wherever the Mac uses ⌘.


| Key | Action |
|---|---|
| Space / K | Play / pause |
| ← / → | Back / forward 5 s |
| J / L | Back / forward 10 s |
| F, double-click | Full screen (Esc, F or the exit button to leave) |
| ↑ / ↓ (full screen) | Volume |
| N / P (full screen) | Next / previous video |
| M | Mute |
| ⌘S / Ctrl+S | Save the current video to a folder |
| ⌘L / Ctrl+L | Focus the search bar |
| ⌘1–⌘4 / Ctrl+1–Ctrl+4 | Watch / Library / Downloads / Settings |
| ⌘⇧L / Ctrl+Shift+L | Toggle dark / light |

## Troubleshooting

- **"Confirm you're not a bot" / age-restricted:** these videos need a YouTube account, which Monotone doesn't use. Most other videos play and download normally; if a "not a bot" message keeps appearing, wait a while or switch networks.
- **Something stopped working after a YouTube change:** Settings → Updates → *Check for updates*. Fixes arrive as new versions.
- **Health check:** `/Applications/Monotone.app/Contents/MacOS/Monotone --selftest` (Mac) or `Monotone.exe --selftest --selftest-out check.txt` (Windows) prints the yt-dlp version, ffmpeg and the JavaScript runtime it found.
- Settings and the Library database live in `~/Library/Application Support/Monotone/` on Mac and `%APPDATA%\Monotone\` on Windows. Offline copies are in `Movies/Monotone Library` (Mac) or `Videos\Monotone Library` (Windows).

## Versions and updates

The version is shown at the bottom of the sidebar and in **Settings → About**, with a **What's new** list. After an update, Monotone shows what changed the first time it opens. See [Updates](#updates) above.

## Project layout

```
run.py                 entry point
monotone/
  app.py               main window: Watch, Library, Downloads, Settings pages
  library.py           saved videos, folders, offline copies (SQLite)
  library_ui.py        Library page, About / What's new
  changelog.py         release notes
  player.py            video player (dual-stream HD + A/V sync, full-screen controls)
  streamproxy.py       local proxy: chunked range requests with yt-dlp headers
  downloads.py         concurrent queue, progress, cancel, retries, cleanup
  engine.py            yt-dlp integration, format catalogue, fallbacks
  dialogs.py           quality picker (Video / Audio / Thumbnail), batch picker
  appupdate.py         update check against this repo's GitHub releases, download, install
  update_ui.py         "Update ready" window + background checks
  smoketest.py         end-to-end test the build runs on Windows and Mac
  theme.py             monochrome design system + vector icons
  widgets.py           list delegate, thumbnails, toasts, async jobs
mac/                   everything Mac-only: build_mac.sh (Monotone.app + .dmg), icon, run from source
windows/               everything Windows-only: build_windows.bat/.ps1 (Monotone.exe, zip),
                       Monotone.iss (installer), icon + file info, run from source
.github/workflows/     builds and tests both platforms on every push; publishes a release for a new version
requirements.txt       the exact component versions every release ships with
RELEASING.md           how to publish a new version
```

Please only download content you have the right to download, and respect YouTube's Terms of Service and creators' rights.
