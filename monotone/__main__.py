import sys


def main():
    from monotone.paths import fix_path
    fix_path()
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
    win.after_start()
    if len(sys.argv) > 1 and sys.argv[1].startswith("http"):
        win.watch.search.setText(sys.argv[1])
        win.watch.go()
    sys.exit(app.exec())


if __name__ == "__main__":
    if getattr(sys, "frozen", False):
        import multiprocessing
        multiprocessing.freeze_support()
    main()
