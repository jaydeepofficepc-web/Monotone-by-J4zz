# Monotone for Windows

<b>Developed by J4zz</b>

For Windows 10 and 11 (64-bit).

## Install (about 2 minutes)

1. Open **[Releases](https://github.com/jaydeepofficepc-web/Monotone-by-J4zz/releases/latest)** and download **`Monotone-Windows.zip`**.
2. In your Downloads folder, right-click it → **Extract All… → Extract**. You get one folder, **Monotone for Windows**, with everything inside:

   | Inside the folder | What it is |
   |---|---|
   | **Install Monotone.exe** | The installer. Double-click this. |
   | Monotone (portable) | The app without installing: open the folder and double-click `Monotone.exe` |
   | READ ME.txt | These steps |

3. Double-click **Install Monotone.exe**.
   - **"Windows protected your PC"?** Click **More info → Run anyway**. Monotone isn't signed with a paid certificate, so Windows asks the first time.
   - Click **Yes** when Windows asks for administrator permission.
4. Click through the installer, then open Monotone from the **Start menu**.

What the installer sets up:
- installs into **Program Files** for everyone on the computer
- **Start menu** shortcut (and a desktop shortcut if you tick it)
- adds Monotone to the system **PATH**, so typing `Monotone` in a terminal opens it
- listed in **Settings → Apps**, where uninstalling removes the app, its shortcuts and its PATH entry. Your Library and settings are kept.

Everything Monotone needs (yt-dlp, ffmpeg, deno, Qt) is already inside. There's nothing else to install.

## Updates

When a new version is released, Monotone shows **Update ready** in the sidebar with what's new. Click **Download & install**: the installer runs, and Monotone reopens on the new version. You can also check by hand in **Settings → Updates**.

## Build it yourself

Double-click **`build_windows.bat`** in this folder. It installs whatever is missing (Python and Inno Setup, through winget) and builds everything into `windows\dist\`:

- `Monotone for Windows\`: the same folder as the download
- `Monotone-Windows.zip`: that folder, zipped
- `Monotone-Setup-Windows.exe`: the installer on its own

The first build takes a few minutes. To run straight from the source code instead, double-click **`run_from_source.bat`** (needs Python).

## Files in this folder

| File | Purpose |
|---|---|
| `build_windows.bat` | Double-click to build. Runs `build_windows.ps1`. |
| `build_windows.ps1` | The build: app, installer, folder and zip |
| `Monotone.iss` | The installer: Program Files, PATH, shortcuts, uninstall |
| `READ ME.txt` | Goes into the download folder |
| `make_ico.py` | Draws the app icon from the logo |
| `make_version_file.py` | File details shown in Explorer (version, "Developed by J4zz") |
| `run_from_source.bat` | Run without building |

## Good to know

- Shortcuts use **Ctrl** where the Mac uses ⌘: Ctrl+L search, Ctrl+S save, Ctrl+Shift+L dark/light, Ctrl+1–4 pages.
- Library and settings: `%APPDATA%\Monotone\`. Offline copies: `Videos\Monotone Library`.
- Health check: `Monotone.exe --selftest --selftest-out check.txt` writes the versions of yt-dlp, ffmpeg and the JavaScript runtime it found.
