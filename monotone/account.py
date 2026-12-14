"""YouTube sign-in through the user's browser.

Monotone never asks for a password. It reads the YouTube session from a
browser the user is already signed in to, keeps only YouTube/Google cookies
in a private file (mode 600), refreshes it every 30 minutes so it follows the
browser (sign out there = signed out here), and never writes cookies back."""
import http.cookiejar
import os
import sys
import threading
import time
from pathlib import Path

from .paths import app_support_dir

BROWSERS = [  # (yt-dlp name, label, macOS app bundles)
    ("chrome", "Google Chrome", ["Google Chrome.app"]),
    ("safari", "Safari", ["Safari.app"]),
    ("firefox", "Firefox", ["Firefox.app"]),
    ("brave", "Brave", ["Brave Browser.app"]),
    ("edge", "Microsoft Edge", ["Microsoft Edge.app"]),
    ("chromium", "Chromium", ["Chromium.app"]),
    ("opera", "Opera", ["Opera.app"]),
    ("vivaldi", "Vivaldi", ["Vivaldi.app"]),
]
LABELS = {b: label for b, label, _ in BROWSERS}
SHORT = {"chrome": "Chrome", "safari": "Safari", "firefox": "Firefox", "brave": "Brave", "edge": "Edge",
         "chromium": "Chromium", "opera": "Opera", "vivaldi": "Vivaldi"}
_KEEP_DOMAINS = ("youtube.com", "google.com", "youtu.be", "googlevideo.com", "ytimg.com")
REFRESH_SECONDS = 30 * 60

_lock = threading.Lock()
_snap_lock = threading.RLock()     # one browser read at a time
_state = {"browser": "", "loaded_at": 0.0, "name": "", "handle": "", "avatar": "", "ok": False}

FEEDS = [  # signed-in pages shown in the Library
    ("Liked videos", "https://www.youtube.com/playlist?list=LL", "liked"),
    ("Watch later", "https://www.youtube.com/playlist?list=WL", "later"),
    ("History", "https://www.youtube.com/feed/history", "history"),
    ("Subscriptions", "https://www.youtube.com/feed/subscriptions", "subs"),
]


def installed_browsers():
    """Browsers present on this Mac (all supported ones elsewhere)."""
    if sys.platform != "darwin":
        return [(b, label) for b, label, _ in BROWSERS]
    roots = [Path("/Applications"), Path.home() / "Applications", Path("/System/Applications"),
             Path("/System/Volumes/Preboot/Cryptexes/App/System/Applications")]
    found = []
    for b, label, bundles in BROWSERS:
        if any((r / bundle).exists() for r in roots for bundle in bundles) or b == "safari":
            found.append((b, label))
    return found


def cookie_file() -> Path:
    return app_support_dir() / "youtube-session.txt"


def cookie_path_if_signed_in(browser: str):
    """Path for yt-dlp's cookiefile, refreshing it from the browser if stale."""
    if not browser:
        return None
    p = cookie_file()
    with _snap_lock:
        with _lock:
            fresh = _state["browser"] == browser and time.time() - _state["loaded_at"] < REFRESH_SECONDS
        if not (fresh and p.exists()):
            try:
                snapshot(browser)
            except Exception:
                pass
    return str(p) if p.exists() else None


def mark_stale():
    """Re-read the browser sign-in at the next request."""
    with _lock:
        _state["loaded_at"] = 0.0


def snapshot(browser: str) -> int:
    """Copy the browser's YouTube/Google cookies into our private file.
    Returns the number of cookies kept. Raises a friendly error on failure."""
    with _snap_lock:
        return _snapshot(browser)


def _snapshot(browser: str) -> int:
    from yt_dlp.cookies import extract_cookies_from_browser
    try:
        jar = extract_cookies_from_browser(browser, logger=_SilentLogger())
    except PermissionError:
        raise SignInError(_perm_message(browser))
    except Exception as e:
        msg = str(e)
        if "Operation not permitted" in msg or "Permission denied" in msg:
            raise SignInError(_perm_message(browser))
        if "could not find" in msg.lower() or "not find" in msg.lower():
            raise SignInError(f"{LABELS.get(browser, browser)} doesn't seem to be set up on this Mac.")
        raise SignInError(f"Couldn't read the sign-in from {LABELS.get(browser, browser)}: {msg[:160]}")
    out = http.cookiejar.MozillaCookieJar()
    kept = 0
    for c in jar:
        if any(c.domain.lstrip(".").endswith(d) for d in _KEEP_DOMAINS):
            out.set_cookie(c)
            kept += 1
    p = cookie_file()
    tmp = p.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.close(fd)
    out.save(str(tmp), ignore_discard=True, ignore_expires=True)
    os.chmod(tmp, 0o600)
    tmp.replace(p)
    with _lock:
        _state.update(browser=browser, loaded_at=time.time())
    return kept


def forget():
    cookie_file().unlink(missing_ok=True)
    with _lock:
        _state.update(browser="", loaded_at=0.0, name="", handle="", avatar="", ok=False)


def _perm_message(browser):
    if browser == "safari":
        return ("macOS blocked access to Safari's sign-in. Open System Settings → Privacy & Security → "
                "Full Disk Access, turn on Monotone, then try again.")
    return (f"macOS blocked access to {LABELS.get(browser, browser)}'s sign-in. If a Keychain prompt appeared, "
            "choose “Always Allow” and try again.")


class SignInError(Exception):
    pass


class _SilentLogger:
    def debug(self, m):
        pass

    def info(self, m):
        pass

    def warning(self, m, only_once=False):
        pass

    def error(self, m):
        pass

    def progress_bar(self):
        import contextlib

        class _P:
            def print(self, *a):
                pass
        return contextlib.nullcontext(_P())


def connect(browser: str, settings=None) -> dict:
    """Read the sign-in from `browser` and confirm YouTube accepts it."""
    kept = snapshot(browser)
    if not kept:
        raise SignInError(f"No YouTube sign-in found in {LABELS.get(browser, browser)}. "
                          f"Open {LABELS.get(browser, browser)}, sign in at youtube.com, then try again.")
    return status(browser, settings)


def status(browser: str, settings=None) -> dict:
    """Who is signed in? Uses YouTube's own account menu (best effort)."""
    from . import engine
    from yt_dlp.utils import traverse_obj
    info = {"browser": browser, "ok": False, "name": "", "handle": "", "avatar": ""}
    path = cookie_path_if_signed_in(browser)
    if not path:
        return info
    opts = engine.base_opts(None)
    opts["cookiefile"] = path
    with engine.YDL(opts) as ydl:
        ie = ydl.get_info_extractor("YoutubeTab")
        try:
            ie.initialize()
        except Exception:
            pass
        try:
            ok = bool(ie.is_authenticated)
        except Exception:
            ok = False
        if not ok:
            raise SignInError(f"No YouTube sign-in found in {LABELS.get(browser, browser)}. "
                              f"Open {LABELS.get(browser, browser)}, sign in at youtube.com, then try again.")
        info["ok"] = True
        try:
            data = ie._call_api("account/account_menu", {}, None, fatal=False,
                                note="Reading account", errnote=False) or {}
            header = traverse_obj(data, (..., "activeAccountHeaderRenderer"), get_all=False) or \
                traverse_obj(data, ("actions", ..., "openPopupAction", "popup", "multiPageMenuRenderer",
                                    "header", "activeAccountHeaderRenderer"), get_all=False) or {}
            if not header:
                header = _find_key(data, "activeAccountHeaderRenderer") or {}
            info["name"] = traverse_obj(header, ("accountName", ("simpleText", ("runs", 0, "text"))),
                                        get_all=False) or ""
            info["handle"] = traverse_obj(header, ("channelHandle", ("simpleText", ("runs", 0, "text"))),
                                          get_all=False) or ""
            info["avatar"] = traverse_obj(header, ("accountPhoto", "thumbnails", -1, "url"), get_all=False) or ""
        except Exception:
            pass
    with _lock:
        _state.update(ok=True, name=info["name"], handle=info["handle"], avatar=info["avatar"])
    return info


def _find_key(obj, key, depth=0):
    if depth > 12:
        return None
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            r = _find_key(v, key, depth + 1)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_key(v, key, depth + 1)
            if r is not None:
                return r
    return None


def my_playlists(settings) -> list:
    """The signed-in user's own and saved playlists."""
    from . import engine
    info = engine._extract("https://www.youtube.com/feed/playlists",
                           {"extract_flat": "in_playlist", "noplaylist": False}, settings)
    out, seen = [], set()

    def walk(entries):
        for e in entries or []:
            if not e:
                continue
            if e.get("_type") == "playlist" and e.get("entries") and not e.get("url"):
                walk(e["entries"])
                continue
            url = e.get("url") or ""
            pid = e.get("id") or ""
            if "list=" not in url and pid.startswith(("PL", "OL", "FL", "LL", "WL", "RD", "UU")):
                url = f"https://www.youtube.com/playlist?list={pid}"
            if "list=" not in url or url in seen:
                continue
            seen.add(url)
            th = e.get("thumbnails") or []
            out.append({"title": e.get("title") or "Playlist", "url": url,
                        "count": e.get("playlist_count"), "thumb": th[-1]["url"] if th else ""})
    walk(info.get("entries"))
    return out
