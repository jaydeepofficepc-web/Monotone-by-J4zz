"""End-to-end check of a built Monotone, used by CI on each platform.

    Monotone --smoke-test OUT_DIR [--youtube URL]

Opens the real window, plays a generated clip (picture + sound), goes full
screen, switches theme, runs real downloads (video, MP3, thumbnail) through
the download manager from a local server, and optionally one real YouTube
download. Writes report.txt and screenshots into OUT_DIR. Exit code 0 = pass.
YouTube results are reported but never fail the run: CI machines are often
blocked by YouTube's bot check, which has nothing to do with the app.
"""
import functools
import os
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def run(out_dir: str, youtube: str | None) -> int:
    out = Path(out_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = open(out / "report.txt", "w", encoding="utf-8")
    results = []

    def log(msg):
        report.write(msg + "\n")
        report.flush()

    def check(cond, msg, required=True):
        results.append((bool(cond), required))
        log(("PASS " if cond else ("FAIL " if required else "WARN ")) + msg)

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QScrollArea

    from . import APP_VERSION, engine
    from .paths import no_window
    app = QApplication.instance()
    log(f"Monotone {APP_VERSION} on {sys.platform}, frozen={getattr(sys, 'frozen', False)}")
    st = engine.engine_status()
    log(f"yt-dlp {st['yt_dlp']} | ffmpeg {st['ffmpeg']} | js {st['js']}")
    check(st["ffmpeg"] and st["js"], "ffmpeg and JS runtime found")

    # test media made with the app's own ffmpeg
    media = out / "media"
    media.mkdir(exist_ok=True)
    ff = engine.ffmpeg_path()
    clip, thumb = media / "clip.mp4", media / "thumb.jpg"
    subprocess.run([ff, "-y", "-loglevel", "error",
                    "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=8",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=8",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                    str(clip)], check=True, **no_window())
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(clip), "-frames:v", "1", str(thumb)],
                   check=True, **no_window())
    check(clip.exists() and thumb.exists(), "bundled ffmpeg encodes test media")

    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(media)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    # a fake "latest release" for the update check, served like GitHub's API
    import json
    from . import appupdate
    asset = appupdate.ASSET_WINDOWS if sys.platform == "win32" else appupdate.ASSET_MAC
    (media / "latest.json").write_text(json.dumps({
        "tag_name": "v99.0.0", "html_url": base + "/release", "published_at": "2026-12-31T00:00:00Z",
        "body": "## Big update\n\n- First **new** thing\n- Second new thing",
        "assets": [{"name": asset, "browser_download_url": base + "/thumb.jpg"}]}))
    os.environ["MONOTONE_UPDATE_API"] = base + "/latest.json"

    from .app import MainWindow
    from .downloads import DONE
    from .settings import Settings
    s = Settings()
    s.set("last_seen_version", APP_VERSION)        # no "What's new" dialog
    s.set("ask_every_download", False)
    dl_dir = out / "downloads"
    s.set("download_dir", str(dl_dir))
    w = MainWindow(s)
    w.resize(1360, 860)
    w.show()
    shot = lambda name: w.grab().save(str(out / f"{name}.png"))
    p = w.watch.player
    lib = w.library

    entry = {"id": "smoketest01", "title": "Smoke test clip", "channel": "Monotone CI",
             "duration": 8, "url": "https://www.youtube.com/watch?v=smoketest01", "thumb": ""}

    def step_library():
        shot("01-watch-dark")
        fid = lib.create_folder("CI folder")
        lib.save(entry, fid)
        lib.set_local_file(entry["id"], str(clip))
        w.go_page(1)
        lp = w.library_page
        lp.source = ("folder", fid)
        lp.rebuild_sources()
        lp._load()
        check([e["id"] for e in lp.model.entries] == [entry["id"]], "Library folder holds the saved video")
        shot("02-library")
        lp._play(0)
        QTimer.singleShot(3000, step_playing)

    def step_playing():
        pos = p.vplayer.position()
        playing_audio = p.aout.volume() > 0 or p.vout.volume() > 0
        check(pos > 1000, f"offline copy plays (position {pos} ms)")
        check(p.vplayer.hasAudio() or p.aplayer.hasAudio(), "sound track detected")
        log(f"     audio outputs: vout={p.vout.device().description()!r} volume ok={playing_audio}")
        shot("03-playing")
        p.enter_fullscreen()
        QTimer.singleShot(1200, step_fullscreen)

    def step_fullscreen():
        check(p.fs_controls.isVisible(), "full-screen controls visible")
        check(p.fs_controls.dur.text() == "0:08", f"full-screen shows duration ({p.fs_controls.dur.text()})")
        from PySide6.QtWidgets import QApplication as A
        A.primaryScreen().grabWindow(0).save(str(out / "04-fullscreen.png"))
        p.exit_fullscreen()
        QTimer.singleShot(600, step_theme)

    def step_theme():
        check(not p.fs_controls.isVisible(), "exit full screen")
        w.set_theme("light")
        QTimer.singleShot(400, step_downloads)

    def step_downloads():
        shot("05-watch-light")
        w.set_theme("dark")
        p.stop()
        m = w.manager
        tasks = [
            m.add(base + "/clip.mp4", "CI video", {"kind": "video", "spec": "best", "fallback": "best", "tag": "best"}, str(dl_dir)),
            m.add(base + "/clip.mp4", "CI audio", {"kind": "audio", "spec": "bestaudio/best", "fallback": "best",
                                                   "convert": ("mp3", "192"), "tag": "MP3 192"}, str(dl_dir)),
            m.add(base + "/thumb.jpg", "CI thumb", {"kind": "thumbnail", "url": base + "/thumb.jpg", "tag": "640x360"}, str(dl_dir)),
        ]
        w.go_page(2)
        started = time.time()

        def wait():
            if all(t.finished for t in tasks) or time.time() - started > 120:
                shot("06-downloads")
                for t in tasks:
                    ok = t.status == DONE and t.filepath and os.path.exists(t.filepath)
                    check(ok, f"download '{t.title}': {t.status} {os.path.basename(t.filepath or '')} {t.error or ''}".rstrip())
                QTimer.singleShot(100, step_update)
                return
            QTimer.singleShot(250, wait)
        wait()

    def step_update():
        from . import update_ui
        seen = []
        orig = update_ui.UpdateDialog.exec

        def fake_exec(dlg):
            seen.append(dlg)
            dlg.show()
            QTimer.singleShot(400, lambda: (dlg.grab().save(str(out / "07-update-available.png")), dlg.reject()))
            return 0
        update_ui.UpdateDialog.exec = fake_exec
        w.updater.check(manual=True)
        started = time.time()

        def wait():
            if not seen and time.time() - started < 20:
                return QTimer.singleShot(200, wait)
            update_ui.UpdateDialog.exec = orig
            check(seen and seen[0].rel.version == "99.0.0", "update check finds the new version (99.0.0)")
            check(seen and "First new thing" in seen[0].findChild(update_ui.QTextBrowser).toPlainText(),
                  "update window shows the changelog")
            check(w.b_update.isVisible(), "sidebar shows \"Update ready\"")
            name, url = asset, (seen[0].rel.assets.get(asset) if seen else None)
            try:
                path = appupdate.download(url, name)
                ok = path.stat().st_size == thumb.stat().st_size
            except Exception as e:  # noqa: BLE001
                ok, path = False, e
            check(ok, f"update file downloads ({name})")
            w.go_page(3)
            sp = w.settings_page
            sp.findChild(QScrollArea).verticalScrollBar().setValue(sp.b_check.mapTo(sp.findChild(QScrollArea).widget(), sp.b_check.rect().topLeft()).y() - 200)
            QTimer.singleShot(400, lambda: (shot("09-settings-updates"), QTimer.singleShot(300, step_youtube)))
        wait()

    def step_youtube():
        if not youtube:
            return finish()
        m = w.manager
        t = m.add(youtube, "YouTube", {"kind": "video", "spec": "bv*[height<=360]+ba/b[height<=360]/b",
                                       "fallback": "best", "tag": "360p"}, str(dl_dir))
        started = time.time()

        def wait():
            if t.finished or time.time() - started > 240:
                ok = t.status == DONE and t.filepath and os.path.exists(t.filepath)
                check(ok, f"real YouTube download: {t.status} {os.path.basename(t.filepath or '')} {t.error or ''}".rstrip(),
                      required=False)
                shot("08-youtube")
                return finish()
            QTimer.singleShot(500, wait)
        wait()

    def finish():
        p.stop()
        failed = [r for r, req in results if not r and req]
        req = [r for r, rq in results if rq]
        warns = sum(1 for r, rq in results if not r and not rq)
        log(f"\n{len(req) - len(failed)}/{len(req)} required checks passed"
            + (f", {warns} warning(s)" if warns else "") + (" - FAILED" if failed else ""))
        report.close()
        srv.shutdown()
        w.close()
        app.exit(1 if failed else 0)

    def guard():
        log("FAIL timed out")
        report.close()
        os._exit(2)
    QTimer.singleShot(600_000, guard)
    QTimer.singleShot(1500, step_library)
    return app.exec()
