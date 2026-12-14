"""Tiny local HTTP proxy used by the player.

The media player can't send custom headers or split requests into small
ranges, but YouTube's CDN throttles (or rejects) large single-range requests
and some clients' URLs need specific headers. The player talks to
127.0.0.1, and this proxy fetches the real stream in ~10 MB ranges with the
headers yt-dlp gave us, retrying transient failures."""
import re
import secrets
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CHUNK = 10 * 1024 * 1024


def _ctx():
    from .paths import ssl_context
    return ssl_context()


class _Stream:
    def __init__(self, url, headers, size, chunk, mime):
        self.url, self.headers, self.size, self.chunk, self.mime = url, dict(headers or {}), size, chunk, mime
        self.lock = threading.Lock()


class StreamProxy:
    def __init__(self):
        self._streams = {}
        self._ctx = _ctx()
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_HEAD(self):
                self._serve(head=True)

            def do_GET(self):
                self._serve(head=False)

            def _serve(self, head):
                token = self.path.split("?")[0].rstrip("/").split("/")[-1].split(".")[0]
                s = proxy._streams.get(token)
                if not s:
                    self.send_error(404)
                    return
                try:
                    total = proxy._ensure_size(s)
                except Exception:
                    self.send_error(502)
                    return
                rng = self.headers.get("Range")
                start, end = 0, total - 1
                partial = False
                if rng:
                    m = re.match(r"bytes=(\d*)-(\d*)", rng)
                    if m:
                        partial = True
                        if m.group(1):
                            start = int(m.group(1))
                            if m.group(2):
                                end = min(int(m.group(2)), total - 1)
                        elif m.group(2):
                            start = max(0, total - int(m.group(2)))
                if start >= total:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{total}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(206 if partial else 200)
                self.send_header("Content-Type", s.mime)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(end - start + 1))
                if partial:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
                self.end_headers()
                if head:
                    return
                pos = start
                try:
                    while pos <= end:
                        stop = min(pos + s.chunk - 1, end)
                        for part in proxy._fetch(s, pos, stop):
                            self.wfile.write(part)
                            pos += len(part)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, OSError):
                    return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    # ----------------------------------------------------------------
    def register(self, fmt: dict) -> str:
        """Register a yt-dlp format dict; returns a local URL."""
        token = secrets.token_urlsafe(12)
        dl = fmt.get("downloader_options") or {}
        chunk = int(dl.get("http_chunk_size") or CHUNK)
        size = fmt.get("filesize") or None
        ext = fmt.get("ext") or "mp4"
        is_audio = fmt.get("vcodec") == "none"
        mime = f"{'audio' if is_audio else 'video'}/{ 'mp4' if ext in ('mp4', 'm4a') else ext}"
        self._streams[token] = _Stream(fmt["url"], fmt.get("http_headers"), size, chunk, mime)
        if len(self._streams) > 40:
            for k in list(self._streams)[:-20]:
                self._streams.pop(k, None)
        return f"http://127.0.0.1:{self.port}/s/{token}.{ext}"

    def _request(self, s, start, end):
        headers = dict(s.headers)
        headers["Range"] = f"bytes={start}-{end}"
        headers.setdefault("User-Agent", "Mozilla/5.0")
        headers.pop("Accept-Encoding", None)
        req = urllib.request.Request(s.url, headers=headers)
        return urllib.request.urlopen(req, timeout=25, context=self._ctx)

    def _ensure_size(self, s):
        with s.lock:
            if s.size:
                return s.size
            r = self._request(s, 0, 0)
            cr = r.headers.get("Content-Range", "")
            r.read()
            r.close()
            m = re.search(r"/(\d+)", cr)
            if not m:
                raise IOError("unknown size")
            s.size = int(m.group(1))
            return s.size

    def _fetch(self, s, start, end):
        pos, attempts = start, 0
        while pos <= end:
            r = None
            try:
                r = self._request(s, pos, end)
                while True:
                    buf = r.read(64 * 1024)
                    if not buf:
                        break
                    pos += len(buf)
                    attempts = 0
                    yield buf
                if pos <= end:
                    raise IOError("short read")
            except (urllib.error.URLError, IOError, TimeoutError):
                attempts += 1
                if attempts > 5:
                    raise
                time.sleep(min(0.5 * attempts, 2))
            finally:
                if r is not None:
                    try:
                        r.close()
                    except Exception:
                        pass
