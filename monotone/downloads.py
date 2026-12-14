"""Concurrent download queue with progress, cancel and automatic recovery."""
import glob
import itertools
import os
import re
import shutil
import threading
import time
import urllib.request

from PySide6.QtCore import QObject, Signal
from yt_dlp.utils import DownloadCancelled

from . import engine

_ids = itertools.count(1)

QUEUED, STARTING, DOWNLOADING, PROCESSING, DONE, FAILED, CANCELLED = (
    "Queued", "Starting", "Downloading", "Processing", "Done", "Failed", "Cancelled")
ACTIVE = (STARTING, DOWNLOADING, PROCESSING)


class _Cancel(Exception):
    pass


def _safe(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name).strip(" .")
    return name[:180] or "download"


class Task:
    def __init__(self, url, title, option, outdir, thumb=""):
        self.id = next(_ids)
        self.url = url
        self.title = title or url
        self.option = dict(option)      # a row from engine.*_options / BATCH_PRESETS
        self.outdir = outdir
        self.thumb = thumb
        self.status = QUEUED
        self.progress = 0.0             # 0..1
        self.speed = None               # bytes/s
        self.eta = None                 # seconds
        self.size = None                # bytes total (estimate)
        self.detail = ""
        self.error = ""
        self.filepath = ""
        self.cancel_event = threading.Event()
        self._files = set()

    @property
    def kind(self):
        return self.option.get("kind", "video")

    @property
    def tag(self):
        return self.option.get("tag") or self.option.get("label") or ""

    @property
    def finished(self):
        return self.status in (DONE, FAILED, CANCELLED)


class DownloadManager(QObject):
    added = Signal(object)
    updated = Signal(object)
    counts_changed = Signal(int, int)   # active, total

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.tasks = []
        self._lock = threading.Lock()
        self._last_emit = {}
        settings.changed.connect(lambda k: self._pump() if k == "max_concurrent" else None)

    # ------------------------------------------------------------ public
    def add(self, url, title, option, outdir, thumb=""):
        os.makedirs(outdir, exist_ok=True)
        t = Task(url, title, option, outdir, thumb)
        self.tasks.append(t)
        self.added.emit(t)
        self._pump()
        return t

    def cancel(self, task):
        if task.finished:
            return
        task.cancel_event.set()
        if task.status == QUEUED:
            task.status = CANCELLED
            self._emit(task, force=True)
            self._pump()

    def retry(self, task):
        if task.status not in (FAILED, CANCELLED):
            return
        task.cancel_event = threading.Event()
        task.status, task.progress, task.error, task.detail = QUEUED, 0.0, "", ""
        self._emit(task, force=True)
        self._pump()

    def remove(self, task):
        if not task.finished:
            return
        if task in self.tasks:
            self.tasks.remove(task)
        self._counts()

    def clear_finished(self):
        self.tasks = [t for t in self.tasks if not t.finished]
        self._counts()

    def active_count(self):
        return sum(1 for t in self.tasks if t.status in ACTIVE or t.status == QUEUED)

    def cancel_all(self):
        for t in list(self.tasks):
            self.cancel(t)

    # ------------------------------------------------------------ internals
    def _counts(self):
        self.counts_changed.emit(self.active_count(), len(self.tasks))

    def _emit(self, task, force=False):
        now = time.monotonic()
        if not force and now - self._last_emit.get(task.id, 0) < 0.12:
            return
        self._last_emit[task.id] = now
        self.updated.emit(task)
        if force:
            self._counts()

    def _pump(self):
        with self._lock:
            running = sum(1 for t in self.tasks if t.status in ACTIVE)
            for t in self.tasks:
                if running >= self.settings.max_concurrent:
                    break
                if t.status == QUEUED:
                    t.status = STARTING
                    running += 1
                    threading.Thread(target=self._run, args=(t,), daemon=True).start()
                    self._emit(t, force=True)
        self._counts()

    def _run(self, task):
        try:
            if task.kind == "thumbnail" and task.option.get("url"):
                self._run_thumbnail(task)
            else:
                self._run_ytdlp(task)
            if task.cancel_event.is_set():
                raise _Cancel()
            task.status, task.progress = DONE, 1.0
            task.speed = task.eta = None
        except (_Cancel, DownloadCancelled):
            task.status = CANCELLED
            self._cleanup(task)
        except Exception as e:
            if task.cancel_event.is_set():
                task.status = CANCELLED
                self._cleanup(task)
            else:
                task.status = FAILED
                task.error = engine.friendly_error(e)
                self._cleanup(task)
        self._emit(task, force=True)
        self._pump()

    # ------------------------------------------------------------ yt-dlp
    def _attempts(self, task):
        """Ordered list of (format, clients, embed) to try. Each retry relaxes
        something: the exact format, then the YouTube client, then extras."""
        opt = task.option
        spec, fb = opt.get("spec"), opt.get("fallback")
        embed = self.settings.embed_metadata
        tries = [(spec, None, embed)]
        if fb and fb != spec:
            tries.append((fb, None, embed))
        for clients in engine.CLIENT_FALLBACKS[1:]:
            tries.append((fb or spec, clients, embed))
        if embed:
            tries.append((fb or spec, None, False))
        return tries

    def _run_ytdlp(self, task):
        opt = task.option
        last_exc = None
        for fmt, clients, embed in self._attempts(task):
            if task.cancel_event.is_set():
                raise _Cancel()
            task.status, task.detail = STARTING, ("Retrying…" if last_exc else "")
            self._emit(task, force=True)
            state = {"done_ids": [], "max": 0.0}
            o = engine.base_opts(self.settings, clients)
            name = opt.get("filename") or (
                f"%(title).170B ({_safe(task.tag)}).%(ext)s" if task.tag else "%(title).180B.%(ext)s")
            o.update({
                "outtmpl": {"default": name, "thumbnail": name},
                "paths": {"home": task.outdir},
                "progress_hooks": [lambda d: self._hook(task, d, state)],
                "postprocessor_hooks": [lambda d: self._pphook(task, d)],
                "merge_output_format": "mp4/webm/mkv",
                "windowsfilenames": True,
                "trim_file_name": 200,
            })
            pps = []
            if task.kind == "thumbnail":
                o.update({"skip_download": True, "writethumbnail": True})
                pps.append({"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"})
            else:
                o["format"] = fmt
                conv = opt.get("convert")
                if conv:
                    codec, q = conv
                    pps.append({"key": "FFmpegExtractAudio", "preferredcodec": codec,
                                "preferredquality": q if q != "0" else None, "nopostoverwrites": False})
                if embed:
                    pps.append({"key": "FFmpegMetadata", "add_metadata": True, "add_chapters": task.kind == "video"})
                    # Cover art only where every target container supports it.
                    if conv and conv[0] in ("mp3", "m4a", "flac", "opus"):
                        o["writethumbnail"] = True
                        pps.append({"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"})
                        pps.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})
            if pps:
                o["postprocessors"] = pps
            try:
                with engine.YDL(o) as ydl:
                    info = ydl.extract_info(task.url, download=True)
                    info = ydl.sanitize_info(info) if info else {}
                    task.filepath = self._final_path(info, task)
                    if task.title == task.url and info.get("title"):
                        task.title = info["title"]
                return
            except (DownloadCancelled, _Cancel):
                raise
            except Exception as e:
                if task.cancel_event.is_set():
                    raise _Cancel()
                last_exc = e
                if not engine._retryable(e):
                    break
                self._cleanup(task, keep_final=True)
        raise last_exc

    def _final_path(self, info, task):
        for d in info.get("requested_downloads") or []:
            p = d.get("filepath") or d.get("_filename")
            if p:
                return p
        for t in info.get("thumbnails") or []:
            if t.get("filepath"):
                return t["filepath"]
        return task.outdir

    def _hook(self, task, d, state):
        if task.cancel_event.is_set():
            raise DownloadCancelled("Cancelled by user")
        for k in ("filename", "tmpfilename"):
            if d.get(k):
                task._files.add(d[k])
        info = d.get("info_dict") or {}
        reqs = info.get("requested_formats") or []
        fid = info.get("format_id")
        status = d.get("status")
        if status == "downloading":
            task.status = DOWNLOADING
            task.detail = ""
            done = d.get("downloaded_bytes") or 0
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                frac = min(done / total, 1.0)
            elif d.get("fragment_count"):
                frac = (d.get("fragment_index") or 0) / d["fragment_count"]
            else:
                frac = 0.0
            if len(reqs) > 1:
                sizes = [f.get("filesize") or f.get("filesize_approx") or 0 for f in reqs]
                idx = next((i for i, f in enumerate(reqs) if f.get("format_id") == fid), len(state["done_ids"]))
                if all(sizes):
                    whole = sum(sizes)
                    overall = (sum(sizes[:idx]) + frac * sizes[idx]) / whole
                    task.size = whole
                else:
                    overall = (idx + frac) / len(reqs)
                    task.size = None
            else:
                overall = frac
                task.size = total
            overall = min(overall, 0.995)
            state["max"] = max(state["max"], overall)
            task.progress = state["max"]
            task.speed = d.get("speed")
            task.eta = d.get("eta")
            self._emit(task)
        elif status == "finished":
            if fid:
                state["done_ids"].append(fid)
            self._emit(task, force=True)

    def _pphook(self, task, d):
        if task.cancel_event.is_set():
            raise DownloadCancelled("Cancelled by user")
        if d.get("status") == "started":
            pp = d.get("postprocessor") or ""
            label = {"Merger": "Merging audio & video", "ExtractAudio": "Converting audio",
                     "EmbedThumbnail": "Adding cover art", "Metadata": "Writing metadata",
                     "ThumbnailsConvertor": "Preparing thumbnail", "FixupM3u8": "Finalizing",
                     "MoveFiles": "Finishing"}
            task.status = PROCESSING
            task.detail = next((v for k, v in label.items() if k in pp), "Processing")
            task.speed = task.eta = None
            self._emit(task, force=True)

    # ------------------------------------------------------------ thumbnails
    def _run_thumbnail(self, task):
        url = task.option["url"]
        task.status = DOWNLOADING
        self._emit(task, force=True)
        from .paths import ssl_context
        ctx = ssl_context()
        data = bytearray()
        for attempt in range(5):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
                    total = int(r.headers.get("Content-Length") or 0)
                    task.size = total or None
                    data = bytearray()
                    t0 = time.monotonic()
                    while True:
                        if task.cancel_event.is_set():
                            raise _Cancel()
                        buf = r.read(32 * 1024)
                        if not buf:
                            break
                        data += buf
                        el = max(time.monotonic() - t0, 1e-3)
                        task.speed = len(data) / el
                        task.progress = min(len(data) / total, 0.99) if total else 0.5
                        self._emit(task)
                break
            except _Cancel:
                raise
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(1 + attempt)
        task.status, task.detail = PROCESSING, "Saving image"
        self._emit(task, force=True)
        base = os.path.join(task.outdir, _safe(f"{task.title} (thumbnail {task.tag})"))
        path = _unique(base + ".jpg")
        from PySide6.QtGui import QImage
        img = QImage()
        if img.loadFromData(bytes(data)) and img.save(path, "JPG", 95):
            task.filepath = path
            return
        ext = os.path.splitext(url.split("?")[0])[1] or ".jpg"
        path = _unique(base + ext)
        with open(path, "wb") as f:
            f.write(data)
        task.filepath = path

    # ------------------------------------------------------------ cleanup
    def _cleanup(self, task, keep_final=False):
        for f in list(task._files):
            candidates = [f, f + ".part", f + ".ytdl"] + glob.glob(glob.escape(f) + ".part-Frag*")
            if f.endswith(".part"):
                candidates.append(f[:-5] + ".ytdl")
            for c in candidates:
                if keep_final and c == task.filepath:
                    continue
                try:
                    if os.path.isfile(c):
                        os.remove(c)
                    elif os.path.isdir(c):
                        shutil.rmtree(c, ignore_errors=True)
                except OSError:
                    pass
        task._files.clear()


def _unique(path):
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    for i in range(2, 1000):
        p = f"{base} {i}{ext}"
        if not os.path.exists(p):
            return p
    return path
