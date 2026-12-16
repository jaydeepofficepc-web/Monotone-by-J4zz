# Monotone for Mac

<b>Developed by J4zz</b>

The download is for Macs with an **Apple chip (M1, M2, M3, M4…)**. To check: Apple menu  → **About This Mac**. On an **Intel** Mac, use [Build it yourself](#build-it-yourself).

## Install (about 2 minutes)

1. Open **[Releases](https://github.com/jaydeepofficepc-web/Monotone-by-J4zz/releases/latest)** and download **`Monotone-Mac.zip`**.
2. Double-click it in Downloads. You get one folder, **Monotone for Mac**, with everything inside:

   | Inside the folder | What it is |
   |---|---|
   | **Install Monotone.command** | The installer. Double-click this. |
   | Monotone.app | The app itself |
   | READ ME.txt | These steps |

3. Double-click **Install Monotone.command**. It copies Monotone into **Applications**, unblocks it, and opens it. If Applications needs it, it asks for your Mac password.
   - **"Install Monotone.command can't be opened"?** Open **System Settings → Privacy & Security**, scroll down, click **Open Anyway**, and double-click it again. Monotone isn't registered with Apple, so macOS asks once.

Everything Monotone needs (yt-dlp, ffmpeg, deno, Qt) is already inside. There's nothing else to install.

## Updates

When a new version is released, Monotone shows **Update ready** in the sidebar with what's new. Click **Download & install**: Monotone replaces itself and reopens. If Applications needs it, it asks for your password. You can also check by hand in **Settings → Updates**.

## Build it yourself

Works on any Mac, including Intel. In Terminal:

```bash
cd ~/Downloads/Monotone-by-J4zz
./mac/build_mac.sh
```

It installs Python through Homebrew if it's missing, then builds into `mac/dist/`:
- `Monotone for Mac/`: the same folder as the download. Double-click **Install Monotone.command** in it.
- `Monotone-Mac.zip`: that folder, zipped

To run straight from the source code instead, double-click **`run_from_source.command`** in this folder.

## Files in this folder

| File | Purpose |
|---|---|
| `build_mac.sh` | The build: app, folder and zip |
| `Install Monotone.command` | Goes into the download folder: installs into Applications |
| `READ ME.txt` | Goes into the download folder |
| `make_icns.py` | Draws the app icon from the logo |
| `run_from_source.command` | Run without building |

## Good to know

- Shortcuts: ⌘L search, ⌘S save, ⌘⇧L dark/light, ⌘1–4 pages.
- Library and settings: `~/Library/Application Support/Monotone/`. Offline copies: `~/Movies/Monotone Library`.
- Health check: `/Applications/Monotone.app/Contents/MacOS/Monotone --selftest`
