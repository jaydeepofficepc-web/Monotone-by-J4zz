# Monotone for Windows

<b>Developed by J4zz</b>

Works on Windows 10 and 11 (64-bit).

## Download the ready-made app (no setup needed)

1. Sign in to GitHub and open **[Actions → Build](https://github.com/jaydeepofficepc-web/Monotone-by-J4zz/actions/workflows/build.yml?query=branch%3Amain+is%3Asuccess)**. This shows the successful builds, newest first.
2. Click the top one, scroll to the bottom, to **Artifacts**, and click **Monotone-Windows**.
3. In your Downloads folder, right-click `Monotone-Windows.zip` → **Extract All… → Extract**.

Inside you'll find two versions. Use either one:

| File | What it is |
|---|---|
| `Monotone-Setup-<version>.exe` | **Installer (recommended).** Adds Monotone to the Start menu (desktop shortcut optional). No admin password needed. Uninstall from **Settings → Apps**. |
| `Monotone-<version>-Windows.zip` | **Portable.** Extract it and double-click `Monotone.exe`. Nothing gets installed, and it works from a USB stick too. |

> **"Windows protected your PC"?** Click **More info → Run anyway**. It only asks the first time, because the app isn't signed with a paid certificate.

Then open it from the Start menu: press the **Windows key**, type **Monotone**, press Enter.

**Updating:** run the newer installer over the old one. Your Library, folders and settings stay. The download engine (yt-dlp and friends) updates itself.

## Build it yourself

1. Install **Python 3.10+** from [python.org](https://www.python.org/downloads/) and tick **"Add python.exe to PATH"**.
2. Optional, for the installer: install **[Inno Setup 6](https://jrsoftware.org/isinfo.php)**. Without it you still get the app and the portable zip.
3. Double-click **`build_windows.bat`** in this folder. The first build takes a few minutes.

The results land in `windows\dist\`:
- `Monotone\Monotone.exe`: the app
- `Monotone-<version>-Windows.zip`: portable copy
- `Monotone-Setup-<version>.exe`: installer

To run straight from the source code instead, double-click **`run_from_source.bat`**.

## Files in this folder

| File | Purpose |
|---|---|
| `build_windows.bat` | Double-click to build. Runs `build_windows.ps1`. |
| `build_windows.ps1` | The build: PyInstaller app, portable zip, installer |
| `Monotone.iss` | Inno Setup installer script |
| `make_ico.py` | Draws the app icon (`Monotone.ico`) from the logo |
| `make_version_file.py` | File properties shown in Explorer (version, "Developed by J4zz") |
| `run_from_source.bat` | Run without building |

## Good to know

- Shortcuts use **Ctrl** where the Mac uses ⌘: Ctrl+L search, Ctrl+S save, Ctrl+Shift+L dark/light, Ctrl+1–4 pages.
- Settings, Library and component updates are stored in `%APPDATA%\Monotone\`. Offline copies go to `Videos\Monotone Library`.
- Health check: `Monotone.exe --selftest --selftest-out check.txt` writes the versions of yt-dlp, ffmpeg and the JavaScript runtime it found.
