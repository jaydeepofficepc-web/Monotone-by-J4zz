"""Everything that talks to yt-dlp lives here."""
import os
import re
import shutil
import threading
import time

import yt_dlp
from yt_dlp.utils import DownloadCancelled, DownloadError

# Player-client sets tried in order when YouTube refuses the default one.
# None = yt-dlp's own (best, constantly maintained) default.
CLIENT_FALLBACKS = [
    None,
    ["tv", "web_safari"],
    ["mweb", "web_embedded"],
    ["android_vr", "ios"],
    ["tv_simply", "web"],
]

_URL_RE = re.compile(r"^(https?://|www\.|youtu\.be/|youtube\.com/|m\.youtube\.com/|music\.youtube\.com/)", re.I)
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


class _Logger:
    def __init__(self):
        self.errors = []

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        self.errors.append(msg)


# ---------------------------------------------------------------- tools
_tools_lock = threading.Lock()
_tools = {}


def _bundled(name):
    """Binaries shipped inside the .app (Contents/Resources/bin or _MEIPASS/bin)."""
    from .paths import resource_path
    p = resource_path("bin", name)
    if p.is_file() and os.access(p, os.X_OK):
        return str(p)
    return None


def ffmpeg_path():
    with _tools_lock:
        if "ffmpeg" not in _tools:
            # Homebrew ffmpeg (comes with ffprobe) > auto-updated > bundled > pip copy
            from . import updater
            path = shutil.which("ffmpeg") or updater.active_tool("ffmpeg") or _bundled("ffmpeg")
            if not path:
                try:
                    import imageio_ffmpeg
                    path = imageio_ffmpeg.get_ffmpeg_exe()
                except Exception:
                    path = None
            _tools["ffmpeg"] = path
        return _tools["ffmpeg"]


def js_runtimes():
    with _tools_lock:
        if "js" not in _tools:
            rt = {}
            from . import updater
            if updater.active_tool("deno"):
                rt["deno"] = {"path": updater.active_tool("deno")}
            elif _bundled("deno"):
                rt["deno"] = {"path": _bundled("deno")}
            try:
                import deno
                p = deno.find_deno_bin()
                if p and os.path.exists(p) and "deno" not in rt:
                    rt["deno"] = {"path": p}
            except Exception:
                pass
            if "deno" not in rt and shutil.which("deno"):
                rt["deno"] = {"path": shutil.which("deno")}
            for name in ("node", "bun"):
                p = shutil.which(name)
                if p:
                    rt[name] = {"path": p}
            _tools["js"] = rt
        return _tools["js"]


def engine_status():
    from yt_dlp.version import __version__
    return {
        "yt_dlp": __version__,
        "ffmpeg": ffmpeg_path(),
        "js": ", ".join(js_runtimes().keys()) or None,
    }


# ---------------------------------------------------------------- options
class YDL(yt_dlp.YoutubeDL):
    """YoutubeDL that never writes cookies back: the browser stays the one
    source of truth for the sign-in."""

    def save_cookies(self):
        pass


def base_opts(settings=None, clients=None):
    o = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": _Logger(),
        "noplaylist": True,
        "retries": 15,
        "fragment_retries": 15,
        "extractor_retries": 5,
        "file_access_retries": 10,
        "retry_sleep_functions": {"http": lambda n: min(2 ** n, 20),
                                  "fragment": lambda n: min(2 ** n, 20),
                                  "extractor": lambda n: min(2 ** n, 10)},
        "socket_timeout": 25,
        "concurrent_fragment_downloads": 4,
        "continuedl": True,
        "overwrites": False,
        "remote_components": ["ejs:github"],
        "js_runtimes": js_runtimes() or {"deno": {}},
        "compat_opts": [],
    }
    ff = ffmpeg_path()
    if ff:
        o["ffmpeg_location"] = ff
    if settings is not None and settings.cookies_browser:
        # Signed in through the browser: use the private, regularly refreshed
        # snapshot (fast, no Keychain prompt per request). Fall back to reading
        # the browser directly if the snapshot can't be made.
        from . import account
        path = account.cookie_path_if_signed_in(settings.cookies_browser)
        if path:
            o["cookiefile"] = path
        else:
            o["cookiesfrombrowser"] = (settings.cookies_browser,)
    if clients:
        o["extractor_args"] = {"youtube": {"player_client": clients}}
    return o


def friendly_error(exc) -> str:
    msg = re.sub(r"\x1b\[[0-9;]*m", "", str(exc))
    msg = re.sub(r"^ERROR:\s*", "", msg)
    low = msg.lower()
    if "sign in to confirm" in low and "bot" in low:
        return ("YouTube wants to confirm you're not a bot. Open Settings → Reliability "
                "and choose the browser you're signed in to YouTube with.")
    if "age" in low and ("confirm your age" in low or "age-restricted" in low or "inappropriate" in low):
        return "This video is age-restricted. Choose your browser in Settings → Reliability to use your YouTube sign-in."
    if "private video" in low:
        return "This video is private."
    if "members-only" in low or "join this channel" in low:
        return "This video is for channel members only."
    if "video unavailable" in low or "not available" in low and "format" not in low:
        return "This video is unavailable."
    if "premieres in" in low or "live event will begin" in low:
        return "This video hasn't started yet."
    if "unable to download webpage" in low or "getaddrinfo" in low or "timed out" in low or "connection" in low:
        return "Network problem — check your connection and try again."
    if "no space left" in low:
        return "Your disk is full."
    if "permission denied" in low:
        return "No permission to write to the chosen folder."
    msg = msg.split("\n")[0]
    msg = re.sub(r"^\[[^\]]+\]\s*[\w-]+:\s*", "", msg)
    return msg[:240] or "Something went wrong."


def _retryable(exc) -> bool:
    low = str(exc).lower()
    hard = ("private video", "members-only", "join this channel", "premieres in",
            "live event will begin", "no space left", "permission denied", "copyright")
    return not any(h in low for h in hard)


# ---------------------------------------------------------------- queries
def is_url(text: str) -> bool:
    return bool(_URL_RE.match(text.strip()))


def normalize_input(text: str) -> str:
    t = text.strip()
    if _ID_RE.match(t):
        return f"https://www.youtube.com/watch?v={t}"
    if is_url(t) and not t.lower().startswith("http"):
        return "https://" + t
    return t


def video_url(entry: dict) -> str:
    url = entry.get("webpage_url") or entry.get("url") or ""
    vid = entry.get("id")
    if (not url or not url.startswith("http")) and vid:
        return f"https://www.youtube.com/watch?v={vid}"
    return url


def thumb_for(entry: dict) -> str:
    vid = entry.get("id")
    if vid and _ID_RE.match(vid):
        return f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"
    th = entry.get("thumbnails") or []
    if th:
        return th[-1].get("url", "")
    return entry.get("thumbnail") or ""


def _extract(url, opts_extra, settings, download=False):
    last = None
    for clients in CLIENT_FALLBACKS:
        opts = base_opts(settings, clients)
        opts.update(opts_extra)
        try:
            with YDL(opts) as ydl:
                info = ydl.extract_info(url, download=download)
                if info is None:
                    raise DownloadError("No data returned")
                return ydl.sanitize_info(info)
        except DownloadCancelled:
            raise
        except Exception as e:
            last = e
            if not _retryable(e):
                break
    raise last


def resolve(text: str, settings=None) -> dict:
    """Turn user input into a list of entries.

    Returns {"title", "kind": "video|playlist|search", "entries": [...], "start": index}"""
    q = normalize_input(text)
    if not is_url(q):
        info = _extract(f"ytsearch40:{q}", {"extract_flat": "in_playlist", "noplaylist": False}, settings)
        entries = [_flat_entry(e) for e in info.get("entries") or [] if e]
        return {"title": f"Results for “{text.strip()}”", "kind": "search", "entries": entries, "start": -1}

    m = re.search(r"[?&]list=([A-Za-z0-9_-]+)", q)
    vm = re.search(r"(?:[?&]v=|youtu\.be/|/shorts/|/live/)([A-Za-z0-9_-]{11})", q)
    if m and not m.group(1).startswith(("RD", "UL")) or ("/playlist" in q) or ("/feed/" in q) or ("/@" in q) or ("/channel/" in q) or ("/c/" in q):
        target = q
        if m and vm:
            target = f"https://www.youtube.com/playlist?list={m.group(1)}"
        try:
            info = _extract(target, {"extract_flat": "in_playlist", "noplaylist": False}, settings)
            entries = [_flat_entry(e) for e in _flatten(info) if e]
            if entries:
                start = 0
                if vm:
                    start = next((i for i, e in enumerate(entries) if e["id"] == vm.group(1)), 0)
                return {"title": info.get("title") or "Playlist", "kind": "playlist",
                        "entries": entries, "start": start}
        except Exception:
            if not vm:
                raise
    if m and vm and m.group(1).startswith("RD"):
        # YouTube Mix: extract flat too, it's a finite list
        try:
            info = _extract(q, {"extract_flat": "in_playlist", "noplaylist": False}, settings)
            entries = [_flat_entry(e) for e in _flatten(info) if e]
            if len(entries) > 1:
                return {"title": info.get("title") or "Mix", "kind": "playlist", "entries": entries, "start": 0}
        except Exception:
            pass
    info = get_info(q, settings)
    return {"title": info.get("title") or "", "kind": "video",
            "entries": [_flat_entry(info)], "start": 0, "info": info}


def _flatten(info):
    for e in info.get("entries") or []:
        if e and e.get("_type") == "playlist" and e.get("entries"):
            yield from _flatten(e)
        elif e and (e.get("_type") in (None, "url", "video")) and e.get("id"):
            if e.get("ie_key") in ("YoutubeTab",) and not _ID_RE.match(e.get("id", "")):
                continue
            yield e


def _flat_entry(e: dict) -> dict:
    return {
        "id": e.get("id") or "",
        "title": e.get("title") or e.get("id") or "Untitled",
        "url": video_url(e),
        "channel": e.get("channel") or e.get("uploader") or "",
        "duration": e.get("duration"),
        "views": e.get("view_count"),
        "thumb": thumb_for(e),
    }


_info_cache = {}
_cache_lock = threading.Lock()


_inflight = {}          # url -> threading.Event while an extraction is running


def clear_cache():
    """Forget looked-up videos (e.g. after signing in or out)."""
    with _cache_lock:
        _info_cache.clear()


def is_cached(url: str) -> bool:
    with _cache_lock:
        hit = _info_cache.get(url)
    return bool(hit and time.time() - hit[0] < 3 * 3600)


def get_info(url: str, settings=None, fresh=False) -> dict:
    """Full info for one video. Cached for 3 h; concurrent requests for the
    same URL (e.g. a hover-prefetch and then the click) share one extraction."""
    while True:
        with _cache_lock:
            hit = _info_cache.get(url)
            if hit and not fresh and time.time() - hit[0] < 3 * 3600:
                return hit[1]
            ev = _inflight.get(url)
            if ev is None:
                ev = _inflight[url] = threading.Event()
                break
        ev.wait(120)        # someone else is fetching it: use their result
        fresh = False
        with _cache_lock:
            if url in _info_cache:
                continue
        # their attempt failed; try ourselves
        with _cache_lock:
            if _inflight.get(url) is ev:
                _inflight.pop(url, None)
    try:
        info = _extract(url, {"noplaylist": True}, settings)
        if info.get("_type") == "playlist":
            entries = [e for e in info.get("entries") or [] if e]
            if not entries:
                raise DownloadError("Nothing playable found at this link.")
            info = entries[0]
        with _cache_lock:
            _info_cache[url] = (time.time(), info)
            if info.get("webpage_url"):
                _info_cache[info["webpage_url"]] = (time.time(), info)
        return info
    finally:
        with _cache_lock:
            _inflight.pop(url, None)
        ev.set()


def prefetch(url: str, settings=None) -> None:
    """Warm the cache in the background; errors are ignored."""
    if not url or is_cached(url):
        return
    with _cache_lock:
        if url in _inflight:
            return

    def run():
        try:
            get_info(url, settings)
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


# ---------------------------------------------------------------- formats
def _codec_family(vcodec: str) -> str:
    v = (vcodec or "").lower()
    if v.startswith(("avc", "h264")):
        return "H.264"
    if v.startswith(("hev", "hvc", "h265")):
        return "HEVC"
    if v.startswith("vp09") or v.startswith("vp9"):
        return "VP9"
    if v.startswith("av01"):
        return "AV1"
    return v.split(".")[0].upper() or "Video"


def _acodec_name(acodec: str) -> str:
    a = (acodec or "").lower()
    if a.startswith("mp4a"):
        return "AAC"
    if a.startswith("opus"):
        return "Opus"
    if a.startswith("vorbis"):
        return "Vorbis"
    if a.startswith("ac-3") or a.startswith("ec-3"):
        return "Dolby"
    return a.split(".")[0].upper() or "Audio"


def human_size(n) -> str:
    if not n:
        return ""
    n = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return ""


def _size(f):
    return f.get("filesize") or f.get("filesize_approx") or 0


def _usable(f):
    return (f.get("ext") != "mhtml" and "storyboard" not in (f.get("format_note") or "").lower()
            and f.get("protocol") not in ("mhtml",) and f.get("format_id"))


def _best_audio(info, prefer_ext=None):
    auds = [f for f in info.get("formats") or [] if _usable(f)
            and f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
    if prefer_ext:
        pref = [f for f in auds if f.get("ext") == prefer_ext]
        auds = pref or auds
    auds.sort(key=lambda f: (f.get("abr") or f.get("tbr") or 0, "drc" not in (f.get("format_id") or "")))
    return auds[-1] if auds else None


def video_options(info) -> list:
    """One row per (resolution, fps, codec) - best bitrate wins."""
    groups = {}
    for f in info.get("formats") or []:
        if not _usable(f) or f.get("vcodec") in (None, "none"):
            continue
        h = f.get("height") or 0
        if not h:
            continue
        fps = int(round(f.get("fps") or 30))
        fam = _codec_family(f.get("vcodec"))
        hdr = (f.get("dynamic_range") or "SDR") != "SDR"
        key = (h, fps, fam, hdr)
        cur = groups.get(key)
        score = (f.get("protocol", "").startswith("http"), f.get("tbr") or 0)
        if cur is None or score > cur[0]:
            groups[key] = (score, f)
    rows = []
    fam_rank = {"H.264": 3, "VP9": 2, "AV1": 1, "HEVC": 2}
    for (h, fps, fam, hdr), (_, f) in groups.items():
        muxed = f.get("acodec") not in (None, "none")
        fid = f["format_id"]
        if muxed:
            spec, audio = fid, None
        else:
            prefer = "m4a" if f.get("ext") == "mp4" else "webm"
            audio = _best_audio(info, prefer)
            spec = f"{fid}+bestaudio[ext={prefer}]/{fid}+bestaudio/{fid}"
        size = _size(f) + (_size(audio) if audio else 0)
        ext = "mp4" if (f.get("ext") == "mp4") else ("webm" if f.get("ext") == "webm" else "mkv")
        res = f"{h}p" if h < 2160 else ("4K" if h < 4320 else "8K")
        if h >= 1440 and h < 2160:
            res = "1440p"
        label = f"{res}{fps if fps > 30 else ''}"
        detail = " · ".join(x for x in [fam, "HDR" if hdr else "", ext.upper(), human_size(size)] if x)
        rows.append({
            "kind": "video", "label": label, "detail": detail, "spec": spec, "height": h,
            "fallback": f"bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b",
            "tag": f"{label}", "sort": (h, fps, not hdr, fam_rank.get(fam, 0)),
        })
    rows.sort(key=lambda r: r["sort"], reverse=True)
    return rows


AUDIO_CONVERSIONS = [
    ("MP3", "320 kbps", "mp3", "320"),
    ("MP3", "256 kbps", "mp3", "256"),
    ("MP3", "192 kbps", "mp3", "192"),
    ("MP3", "128 kbps", "mp3", "128"),
    ("M4A", "AAC · best", "m4a", "0"),
    ("FLAC", "Lossless container", "flac", "0"),
    ("WAV", "Uncompressed", "wav", "0"),
    ("OPUS", "Best", "opus", "0"),
]


def audio_options(info) -> list:
    rows = []
    for label, detail, codec, q in AUDIO_CONVERSIONS:
        rows.append({"kind": "audio", "label": label, "detail": detail, "spec": "bestaudio/best",
                     "fallback": "bestaudio*/best", "convert": (codec, q), "tag": f"{label} {detail.split(' ')[0]}"})
    seen = set()
    auds = [f for f in info.get("formats") or [] if _usable(f)
            and f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")]
    auds.sort(key=lambda f: f.get("abr") or f.get("tbr") or 0, reverse=True)
    for f in auds:
        abr = int(round(f.get("abr") or f.get("tbr") or 0))
        name = _acodec_name(f.get("acodec"))
        lang = f.get("language") or ""
        note = (f.get("format_note") or "")
        drc = "drc" in (f.get("format_id") or "").lower() or "drc" in note.lower()
        key = (name, abr, f.get("ext"), lang, drc)
        if key in seen:
            continue
        seen.add(key)
        detail = " · ".join(x for x in [name, f"{abr} kbps" if abr else "", "DRC" if drc else "",
                                         lang.upper() if lang else "", human_size(_size(f))] if x)
        rows.append({"kind": "audio", "label": f"{(f.get('ext') or '').upper()} · Original", "detail": detail,
                     "spec": f["format_id"], "fallback": "bestaudio/best", "convert": None,
                     "tag": f"{name} {abr}k"})
    return rows


def thumbnail_options(info) -> list:
    rows, seen = [], set()
    for t in info.get("thumbnails") or []:
        url = t.get("url")
        if not url or url in seen:
            continue
        seen.add(url)
        w, h = t.get("width"), t.get("height")
        ext = os.path.splitext(url.split("?")[0])[1].lstrip(".").upper() or "IMG"
        rows.append({"kind": "thumbnail", "label": f"{w}×{h}" if w and h else (t.get("id") or "Thumbnail"),
                     "detail": f"{ext} → saved as JPG" if ext == "WEBP" else ext, "url": url,
                     "area": (w or 0) * (h or 0), "tag": f"{w}x{h}" if w and h else "thumb"})
    rows.sort(key=lambda r: r["area"], reverse=True)
    if not rows and info.get("thumbnail"):
        rows.append({"kind": "thumbnail", "label": "Best", "detail": "JPG", "url": info["thumbnail"],
                     "area": 0, "tag": "thumb"})
    return rows


BATCH_PRESETS = [
    {"kind": "video", "label": "Best available", "spec": "bv*+ba/b", "tag": "best"},
    {"kind": "video", "label": "2160p (4K)", "spec": "bv*[height<=2160]+ba/b[height<=2160]/bv*+ba/b", "tag": "2160p"},
    {"kind": "video", "label": "1440p", "spec": "bv*[height<=1440]+ba/b[height<=1440]/bv*+ba/b", "tag": "1440p"},
    {"kind": "video", "label": "1080p", "spec": "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b", "tag": "1080p"},
    {"kind": "video", "label": "720p", "spec": "bv*[height<=720]+ba/b[height<=720]/bv*+ba/b", "tag": "720p"},
    {"kind": "video", "label": "480p", "spec": "bv*[height<=480]+ba/b[height<=480]/bv*+ba/b", "tag": "480p"},
    {"kind": "video", "label": "360p", "spec": "bv*[height<=360]+ba/b[height<=360]/bv*+ba/b", "tag": "360p"},
    {"kind": "audio", "label": "Audio · MP3 320 kbps", "spec": "bestaudio/best", "convert": ("mp3", "320"), "tag": "MP3 320"},
    {"kind": "audio", "label": "Audio · MP3 192 kbps", "spec": "bestaudio/best", "convert": ("mp3", "192"), "tag": "MP3 192"},
    {"kind": "audio", "label": "Audio · M4A (AAC)", "spec": "bestaudio[ext=m4a]/bestaudio/best", "convert": ("m4a", "0"), "tag": "M4A"},
    {"kind": "audio", "label": "Audio · FLAC", "spec": "bestaudio/best", "convert": ("flac", "0"), "tag": "FLAC"},
    {"kind": "audio", "label": "Audio · WAV", "spec": "bestaudio/best", "convert": ("wav", "0"), "tag": "WAV"},
    {"kind": "thumbnail", "label": "Thumbnail only (JPG)", "spec": None, "tag": "thumbnail"},
]
for _p in BATCH_PRESETS:
    _p.setdefault("fallback", "bv*+ba/b" if _p["kind"] == "video" else "bestaudio*/best")
    _p.setdefault("convert", None)


# ---------------------------------------------------------------- playback
def playback_qualities(info) -> list:
    hs = sorted({f.get("height") for f in info.get("formats") or []
                 if _usable(f) and f.get("vcodec") not in (None, "none") and f.get("height")
                 and str(f.get("protocol", "")).startswith("http")}, reverse=True)
    return hs


def playback_streams(info, max_height=1080) -> dict:
    """Pick the streams to play. Returns {"video": fmt, "audio": fmt|None, "height": h}."""
    fmts = [f for f in info.get("formats") or [] if _usable(f) and f.get("url")]
    http = [f for f in fmts if str(f.get("protocol", "")).startswith("http")]
    vids = [f for f in http if f.get("vcodec") not in (None, "none") and f.get("acodec") == "none"
            and (f.get("height") or 0) <= max_height and (f.get("dynamic_range") or "SDR") == "SDR"]
    # Hardware-friendly codecs first on macOS (H.264 > VP9 > AV1), then resolution.
    rank = {"H.264": 3, "VP9": 2, "HEVC": 2, "AV1": 1}
    vids.sort(key=lambda f: (f.get("height") or 0, rank.get(_codec_family(f.get("vcodec")), 0),
                             f.get("fps") or 0, f.get("tbr") or 0))
    audio = _best_audio({"formats": http}, "m4a")
    muxed = [f for f in fmts if f.get("vcodec") not in (None, "none") and f.get("acodec") not in (None, "none")]
    muxed.sort(key=lambda f: (str(f.get("protocol", "")).startswith("http"), f.get("height") or 0, f.get("tbr") or 0))
    if vids and audio:
        best_h = vids[-1].get("height") or 0
        mux_h = muxed[-1].get("height") or 0 if muxed else 0
        if best_h > mux_h:
            return {"video": vids[-1], "audio": audio, "height": best_h}
    if muxed:
        return {"video": muxed[-1], "audio": None, "height": muxed[-1].get("height") or 0}
    if vids:
        return {"video": vids[-1], "audio": audio, "height": vids[-1].get("height") or 0}
    raise DownloadError("No playable stream found for this video.")
