# Monotone for Mac

<b>Developed by J4zz</b>

## Download the ready-made app (no setup needed)

> The ready-made app is for Macs with an **Apple chip (M1, M2, M3, M4…)**. To check: Apple menu  → **About This Mac**. On an **Intel** Mac, use *Build it yourself* below instead.

1. Sign in to GitHub and open **[Actions → Build](https://github.com/jaydeepofficepc-web/Monotone-by-J4zz/actions/workflows/build.yml?query=branch%3Amain+is%3Asuccess)**. This shows the successful builds, newest first.
2. Click the top one, scroll to the bottom, to **Artifacts**, and click **Monotone-macOS**.
3. In Downloads, double-click `Monotone-macOS.zip`, then double-click the `Monotone-<version>-macOS.dmg` inside.
4. Drag **Monotone.app** into **Applications**. If you're asked, replace the old one; your Library and settings stay.

**The first time you open it**, macOS blocks it, because the app isn't registered with Apple:
1. Double-click Monotone and click **Done** on the warning.
2. Open **System Settings → Privacy & Security**, scroll down, and click **Open Anyway** next to "Monotone was blocked". Enter your password.

After that it opens normally. If it says **"Monotone is damaged and can't be opened"**, the app is fine: run this once in Terminal, then open it again:
```bash
xattr -cr /Applications/Monotone.app
```

**Updating:** download the newer `.dmg` and replace the app in Applications. The download engine (yt-dlp and friends) updates itself.

## Build it yourself (any Mac, including Intel)

You need **Python 3.10+**. If `python3 --version` shows an older version, run `brew install python`.

```bash
cd ~/Downloads/Monotone-by-J4zz
./mac/build_mac.sh
```

This creates `mac/dist/Monotone.app` and `mac/dist/Monotone.dmg`. Drag **Monotone.app** into **Applications**. The first build takes a few minutes.

To run straight from the source code instead, double-click **`run_from_source.command`** in this folder.

## Files in this folder

| File | Purpose |
|---|---|
| `build_mac.sh` | The build: PyInstaller app and `.dmg` |
| `make_icns.py` | Draws the app icon (`Monotone.icns`) from the logo |
| `run_from_source.command` | Run without building |

## Good to know

- Shortcuts: ⌘L search, ⌘S save, ⌘⇧L dark/light, ⌘1–4 pages.
- Settings, Library and component updates are stored in `~/Library/Application Support/Monotone/`. Offline copies go to `~/Movies/Monotone Library`.
- Health check: `/Applications/Monotone.app/Contents/MacOS/Monotone --selftest`
