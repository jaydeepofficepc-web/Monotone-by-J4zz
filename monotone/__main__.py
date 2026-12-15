import sys


def main():
    from monotone.paths import fix_path
    fix_path()
    # Newer engine versions downloaded by the updater must win over the bundled
    # ones, so this runs before anything imports yt_dlp.
    from monotone import updater
    if "--verify-components" in sys.argv:
        # Child process used to test freshly downloaded components.
        payload = sys.argv[sys.argv.index("--verify-components") + 1]
        sys.exit(updater.run_verification(payload))
    if "--check-updates" in sys.argv:
        # Terminal: Monotone --check-updates   (installs too, unless --dry-run)
        def show(dist, status, detail):
            if status != updater.CHECKING:
                print(f"  {updater.BY_DIST[dist].label:20} {status}  {detail}")
        res = updater.check(install="--dry-run" not in sys.argv, progress=show)
        print("staged:", ", ".join(f"{d} {v}" for d, v in res.get("staged", [])) or "nothing")
        sys.exit(1 if res.get("failed") else 0)
    boot = updater.activate()

    if "--selftest" in sys.argv:
        # A windowed Windows app has no console: --selftest-out FILE writes the report there.
        if "--selftest-out" in sys.argv:
            sys.stdout = open(sys.argv[sys.argv.index("--selftest-out") + 1], "w", encoding="utf-8")
        from monotone import engine
        st = engine.engine_status()
        import yt_dlp
        print(f"yt-dlp: {st['yt_dlp']} ({yt_dlp.__file__})\nffmpeg: {st['ffmpeg']}\njs runtimes: {st['js']}")
        __import__("yt_dlp_ejs")  # bundled JS challenge solver must be importable
        print("yt-dlp-ejs: ok")
        sys.stdout.flush()
        ok = bool(st["ffmpeg"] and st["js"])
        if ok:
            updater.mark_good()
        sys.exit(0 if ok else 1)

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    if sys.platform == "win32":
        # Own taskbar identity, so Windows shows Monotone's icon instead of Python's.
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("J4zz.Monotone")
        except Exception:
            pass
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    from monotone import APP_NAME, theme
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setFont(theme.base_font(13))
    app.setWindowIcon(theme.app_icon())
    app.setStyle("Fusion")

    if "--smoke-test" in sys.argv:
        from monotone import smoketest
        yt = sys.argv[sys.argv.index("--youtube") + 1] if "--youtube" in sys.argv else None
        sys.exit(smoketest.run(sys.argv[sys.argv.index("--smoke-test") + 1], yt))

    from monotone.settings import Settings
    from monotone.app import MainWindow
    win = MainWindow(Settings())
    win.show()
    win.after_start(boot)
    if len(sys.argv) > 1 and sys.argv[1].startswith("http"):
        win.watch.search.setText(sys.argv[1])
        win.watch.go()
    sys.exit(app.exec())


if __name__ == "__main__":
    if getattr(sys, "frozen", False):
        import multiprocessing
        multiprocessing.freeze_support()
    main()
