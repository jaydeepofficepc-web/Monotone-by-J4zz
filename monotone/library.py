"""Saved videos and folders, kept in a small SQLite database in
~/Library/Application Support/Monotone/library.db so they're there every time
the app opens. Optional offline copies live in a normal folder on disk
(default ~/Movies/Monotone Library) so they can be watched without internet."""
import os
import sqlite3
import sys
import threading
import time
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from .paths import app_support_dir

SAVED = 1          # id of the built-in "Saved" folder (can't be deleted)

OFFLINE_QUALITIES = [("720", "720p · smaller files"), ("1080", "1080p · recommended"),
                     ("best", "Best available (may be large)")]


def default_offline_dir() -> str:
    base = Path.home() / ("Movies" if sys.platform == "darwin" else "Videos")
    if not base.exists():
        base = Path.home()
    return str(base / "Monotone Library")


def offline_option(quality: str) -> dict:
    """A download option producing a file that plays everywhere (H.264/AAC MP4
    when available). The [id] in the name lets us find it again."""
    h = "" if quality == "best" else f"[height<={quality}]"
    spec = (f"bv*{h}[vcodec^=avc1][ext=mp4]+ba[ext=m4a]/b{h}[ext=mp4]/bv*{h}+ba/b{h}/bv*+ba/b")
    return {"kind": "video", "label": "Offline", "spec": spec,
            "fallback": "bv*+ba/b", "tag": "offline",
            "filename": "%(title).150B [%(id)s].%(ext)s"}


class Library(QObject):
    changed = Signal()            # folders or their contents changed
    video_changed = Signal(str)   # one video's details (e.g. offline file) changed

    def __init__(self, settings, path=None):
        super().__init__()
        self.settings = settings
        self._lock = threading.RLock()
        self.path = Path(path) if path else app_support_dir() / "library.db"
        self.thumbs_dir = self.path.parent / "thumbnails"
        self.thumbs_dir.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self._lock, self.db:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.executescript("""
            CREATE TABLE IF NOT EXISTS videos(
                id TEXT PRIMARY KEY, title TEXT, channel TEXT, duration REAL, views INTEGER,
                url TEXT, thumb TEXT, thumb_file TEXT, local_file TEXT,
                position_ms INTEGER DEFAULT 0, added REAL);
            CREATE TABLE IF NOT EXISTS folders(
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                created REAL, sort INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS folder_items(
                folder_id INTEGER REFERENCES folders(id) ON DELETE CASCADE,
                video_id TEXT REFERENCES videos(id) ON DELETE CASCADE,
                added REAL, PRIMARY KEY(folder_id, video_id));
            """)
            if not self.db.execute("SELECT 1 FROM folders WHERE id=?", (SAVED,)).fetchone():
                self.db.execute("INSERT INTO folders(id,name,created,sort) VALUES(?,?,?,0)",
                                (SAVED, "Saved", time.time()))

    # ------------------------------------------------------------ folders
    def folders(self):
        with self._lock:
            rows = self.db.execute("""
                SELECT f.id, f.name, COUNT(i.video_id) AS count
                FROM folders f LEFT JOIN folder_items i ON i.folder_id=f.id
                GROUP BY f.id ORDER BY f.id<>?, f.sort, f.created""", (SAVED,)).fetchall()
        return [dict(r) for r in rows]

    def folder_name(self, fid):
        with self._lock:
            r = self.db.execute("SELECT name FROM folders WHERE id=?", (fid,)).fetchone()
        return r["name"] if r else ""

    def _clean_name(self, name):
        name = " ".join((name or "").split())[:80]
        if not name:
            raise ValueError("Please enter a folder name.")
        return name

    def create_folder(self, name) -> int:
        name = self._clean_name(name)
        with self._lock, self.db:
            if self.db.execute("SELECT 1 FROM folders WHERE lower(name)=lower(?)", (name,)).fetchone():
                raise ValueError(f"A folder called “{name}” already exists.")
            cur = self.db.execute("INSERT INTO folders(name,created,sort) VALUES(?,?,1)", (name, time.time()))
            fid = cur.lastrowid
        self.changed.emit()
        return fid

    def rename_folder(self, fid, name):
        name = self._clean_name(name)
        with self._lock, self.db:
            if self.db.execute("SELECT 1 FROM folders WHERE lower(name)=lower(?) AND id<>?",
                               (name, fid)).fetchone():
                raise ValueError(f"A folder called “{name}” already exists.")
            self.db.execute("UPDATE folders SET name=? WHERE id=?", (name, fid))
        self.changed.emit()

    def delete_folder(self, fid):
        """Deletes the folder. Videos that are in no other folder are removed too
        (with their offline copy and thumbnail)."""
        if fid == SAVED:
            raise ValueError("The Saved folder can't be deleted.")
        with self._lock, self.db:
            vids = [r[0] for r in self.db.execute("SELECT video_id FROM folder_items WHERE folder_id=?", (fid,))]
            self.db.execute("DELETE FROM folders WHERE id=?", (fid,))
        self._drop_orphans(vids)
        self.changed.emit()

    # ------------------------------------------------------------ videos
    def save(self, entry: dict, folder_id=SAVED) -> bool:
        """Add a video (an engine entry dict) to a folder. Returns True if new there."""
        vid = entry.get("id")
        if not vid:
            raise ValueError("This video can't be saved.")
        now = time.time()
        with self._lock, self.db:
            self.db.execute("""
                INSERT INTO videos(id,title,channel,duration,views,url,thumb,added)
                VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET
                  title=coalesce(nullif(excluded.title,''),title),
                  channel=coalesce(nullif(excluded.channel,''),channel),
                  duration=coalesce(excluded.duration,duration),
                  views=coalesce(excluded.views,views),
                  thumb=coalesce(nullif(excluded.thumb,''),thumb)""",
                            (vid, entry.get("title") or vid, entry.get("channel") or "", entry.get("duration"),
                             entry.get("views"), entry.get("url") or f"https://www.youtube.com/watch?v={vid}",
                             entry.get("thumb") or "", now))
            cur = self.db.execute("INSERT OR IGNORE INTO folder_items(folder_id,video_id,added) VALUES(?,?,?)",
                                  (folder_id, vid, now))
            new = cur.rowcount > 0
        self._cache_thumb_async(vid, entry.get("thumb") or "")
        self.changed.emit()
        return new

    def remove(self, vid, folder_id):
        with self._lock, self.db:
            self.db.execute("DELETE FROM folder_items WHERE folder_id=? AND video_id=?", (folder_id, vid))
        self._drop_orphans([vid])
        self.changed.emit()

    def move(self, vid, from_folder, to_folder):
        with self._lock, self.db:
            self.db.execute("INSERT OR IGNORE INTO folder_items(folder_id,video_id,added) VALUES(?,?,?)",
                            (to_folder, vid, time.time()))
            if from_folder != to_folder:
                self.db.execute("DELETE FROM folder_items WHERE folder_id=? AND video_id=?", (from_folder, vid))
        self.changed.emit()

    def folders_of(self, vid):
        with self._lock:
            return {r[0] for r in self.db.execute("SELECT folder_id FROM folder_items WHERE video_id=?", (vid,))}

    def is_saved(self, vid):
        return bool(vid) and bool(self.folders_of(vid))

    def get(self, vid):
        with self._lock:
            r = self.db.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
        return self._entry(r) if r else None

    def videos(self, folder_id):
        with self._lock:
            rows = self.db.execute("""
                SELECT v.* FROM videos v JOIN folder_items i ON i.video_id=v.id
                WHERE i.folder_id=? ORDER BY i.added DESC""", (folder_id,)).fetchall()
        return [self._entry(r) for r in rows]

    def search(self, text):
        like = f"%{text.strip()}%"
        with self._lock:
            rows = self.db.execute("SELECT * FROM videos WHERE title LIKE ? OR channel LIKE ? ORDER BY added DESC",
                                   (like, like)).fetchall()
        return [self._entry(r) for r in rows]

    def _entry(self, r):
        local = r["local_file"] or ""
        if local and not os.path.isfile(local):
            local = ""
        thumb = r["thumb"] or ""
        if r["thumb_file"] and os.path.isfile(r["thumb_file"]):
            thumb = Path(r["thumb_file"]).as_uri()
        return {"id": r["id"], "title": r["title"], "channel": r["channel"] or "",
                "duration": r["duration"], "views": r["views"], "url": r["url"],
                "thumb": thumb, "local_file": local, "position_ms": r["position_ms"] or 0,
                "offline": bool(local)}

    # ------------------------------------------------------------ resume position
    def set_position(self, vid, ms):
        with self._lock, self.db:
            self.db.execute("UPDATE videos SET position_ms=? WHERE id=?", (int(ms), vid))

    # ------------------------------------------------------------ offline copies
    def offline_dir(self):
        return self.settings.library_dir or default_offline_dir()

    def set_local_file(self, vid, path):
        with self._lock, self.db:
            self.db.execute("UPDATE videos SET local_file=? WHERE id=?", (path or None, vid))
        self.video_changed.emit(vid)
        self.changed.emit()

    def find_offline_file(self, vid):
        d = Path(self.offline_dir())
        if not d.is_dir():
            return ""
        for p in d.glob(f"*[[]{vid}[]].*"):
            if p.suffix.lower() in (".mp4", ".webm", ".mkv", ".m4a") and p.is_file():
                return str(p)
        return ""

    def remove_offline(self, vid):
        v = self.get(vid)
        for path in {(v or {}).get("local_file") or "", self.find_offline_file(vid)}:
            if path:
                try:
                    os.remove(path)
                except OSError:
                    pass
        self.set_local_file(vid, "")

    def relink_offline(self):
        """Find offline copies for videos whose file was moved back or re-downloaded."""
        with self._lock:
            rows = self.db.execute("SELECT id, local_file FROM videos").fetchall()
        for r in rows:
            if r["local_file"] and os.path.isfile(r["local_file"]):
                continue
            found = self.find_offline_file(r["id"])
            if found != (r["local_file"] or ""):
                with self._lock, self.db:
                    self.db.execute("UPDATE videos SET local_file=? WHERE id=?", (found or None, r["id"]))

    # ------------------------------------------------------------ internals
    def _drop_orphans(self, vids):
        for vid in vids:
            with self._lock:
                still = self.db.execute("SELECT 1 FROM folder_items WHERE video_id=?", (vid,)).fetchone()
                row = self.db.execute("SELECT local_file, thumb_file FROM videos WHERE id=?", (vid,)).fetchone()
            if still or not row:
                continue
            for f in (row["local_file"], row["thumb_file"]):
                if f:
                    try:
                        os.remove(f)
                    except OSError:
                        pass
            with self._lock, self.db:
                self.db.execute("DELETE FROM videos WHERE id=?", (vid,))

    def _cache_thumb_async(self, vid, url):
        if not url.startswith("http"):
            return
        dest = self.thumbs_dir / f"{vid}.jpg"
        if dest.exists():
            return

        def work():
            from .paths import ssl_context
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=20, context=ssl_context()) as r:
                    data = r.read()
                tmp = dest.with_suffix(".tmp")
                tmp.write_bytes(data)
                tmp.replace(dest)
                with self._lock, self.db:
                    self.db.execute("UPDATE videos SET thumb_file=? WHERE id=?", (str(dest), vid))
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()
