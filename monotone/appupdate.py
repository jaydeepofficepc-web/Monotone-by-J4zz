"""App updates from the project's GitHub releases.

Monotone asks GitHub for the latest release of UPDATE_REPO. Its tag (v1.3.0)
is the version and its description is the changelog shown to the user. Each
release carries one file per platform; installing it replaces the whole app,
which brings the components pinned in requirements.txt (yt-dlp, ffmpeg, ...)
along. Nothing is downloaded from anywhere else.

No Qt in here, so it can be tested on its own.
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from packaging.version import InvalidVersion, Version

from . import APP_NAME, APP_VERSION, UPDATE_REPO
from .paths import IS_MAC, IS_WIN, no_window, ssl_context

# The file each platform installs. The release workflow uploads exactly these names.
ASSET_WINDOWS = "Monotone-Setup-Windows.exe"
ASSET_MAC = "Monotone-Mac.zip"
RELEASES_PAGE = f"https://github.com/{UPDATE_REPO}/releases/latest"
NOTES_END = "<!-- downloads -->"


def api_url() -> str:
    # MONOTONE_UPDATE_API lets the tests point at a local fake release.
    return os.environ.get("MONOTONE_UPDATE_API") or f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"


class UpdateError(Exception):
    """Message is shown to the user as is."""


@dataclass
class Release:
    version: str
    notes: str
    page: str
    published: str = ""
    assets: dict = field(default_factory=dict)      # file name -> download url

    @property
    def newer(self) -> bool:
        return is_newer(self.version)

    def asset(self):
        name = ASSET_WINDOWS if IS_WIN else ASSET_MAC if IS_MAC else None
        return (name, self.assets[name]) if name in self.assets else (None, None)


def _ver(v: str) -> Version:
    try:
        return Version(v.strip().lstrip("vV"))
    except InvalidVersion:
        return Version("0")


def is_newer(v: str, than: str = APP_VERSION) -> bool:
    return _ver(v) > _ver(than)


def _open(url, timeout):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{APP_NAME}/{APP_VERSION}",
    })
    return urllib.request.urlopen(req, timeout=timeout, context=ssl_context())


def fetch_latest(timeout=15) -> Release:
    try:
        with _open(api_url(), timeout) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise UpdateError("No update information is published yet.") from None
        if e.code in (403, 429):
            raise UpdateError("GitHub is busy right now. Try again in a little while.") from None
        raise UpdateError(f"Couldn't check for updates (GitHub answered {e.code}).") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise UpdateError("Couldn't reach GitHub. Check your internet connection.") from None
    except ValueError:
        raise UpdateError("Couldn't read the update information.") from None
    tag = str(data.get("tag_name") or "")
    if not tag:
        raise UpdateError("Couldn't read the update information.")
    # Release notes may end with download instructions for new users after this
    # marker; the app shows only what's above it.
    notes = (data.get("body") or "").split(NOTES_END)[0].strip()
    return Release(
        version=tag.lstrip("vV"),
        notes=notes,
        page=data.get("html_url") or RELEASES_PAGE,
        published=(data.get("published_at") or "")[:10],
        assets={a.get("name"): a.get("browser_download_url") for a in data.get("assets") or []
                if a.get("name") and a.get("browser_download_url")},
    )


def download(url, name, progress=None, cancelled=lambda: False) -> Path:
    """Downloads into a fresh temp folder. progress(done_bytes, total_bytes)."""
    folder = Path(tempfile.mkdtemp(prefix="monotone-update-"))
    dest = folder / name
    part = dest.with_suffix(dest.suffix + ".part")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}",
                                                   "Accept": "application/octet-stream"})
        with urllib.request.urlopen(req, timeout=30, context=ssl_context()) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                if cancelled():
                    raise UpdateError("Cancelled.")
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        if total and done != total:
            raise UpdateError("The download was interrupted. Please try again.")
        part.replace(dest)
        return dest
    except UpdateError:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise UpdateError("The download was interrupted. Please try again.") from None


def can_self_install() -> bool:
    """Only the built app can replace itself; from source, users get the page instead."""
    return bool(getattr(sys, "frozen", False)) and (IS_WIN or (IS_MAC and _mac_bundle() is not None))


def _mac_bundle():
    p = Path(sys.executable).resolve()
    for parent in p.parents:
        if parent.suffix == ".app":
            return parent
    return None


def start_install(path: Path) -> None:
    """Starts the installer; the caller quits the app right after."""
    if IS_WIN:
        # Setup asks for administrator rights (UAC) itself, closes Monotone if it's
        # still open, installs, and opens the new version.
        os.startfile(str(path), "open", "/SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /RELAUNCH=1")
        return
    if IS_MAC:
        _mac_install(path)
        return
    raise UpdateError("Updates install automatically only in the Windows and Mac apps.")


def _mac_install(zip_path: Path) -> None:
    bundle = _mac_bundle()
    if bundle is None:
        raise UpdateError("Couldn't find Monotone.app to update.")
    work = zip_path.parent / "unpacked"
    subprocess.run(["/usr/bin/ditto", "-x", "-k", str(zip_path), str(work)], check=True, **no_window())
    new = next(work.rglob("Monotone.app"), None)
    if new is None:
        raise UpdateError("The update file doesn't contain Monotone.app.")
    q = shlex.quote
    # Waits for this app to quit, swaps the bundle, clears the download quarantine, reopens.
    script = (f"while kill -0 {os.getpid()} 2>/dev/null; do sleep 0.3; done; "
              f"rm -rf {q(str(bundle))} && /usr/bin/ditto {q(str(new))} {q(str(bundle))} && "
              f"/usr/bin/xattr -cr {q(str(bundle))}; ")
    if os.access(bundle.parent, os.W_OK):
        subprocess.Popen(["/bin/sh", "-c", script + f"open {q(str(bundle))}; rm -rf {q(str(zip_path.parent))}"],
                         start_new_session=True)
    else:
        # /Applications owned by an admin: macOS asks for the password once.
        esc = script.replace("\\", "\\\\").replace('"', '\\"')
        osa = f'do shell script "{esc}" with administrator privileges'
        subprocess.Popen(["/bin/sh", "-c", f"/usr/bin/osascript -e {q(osa)} && open {q(str(bundle))}"],
                         start_new_session=True)
