"""“Update available” window and the background check that opens it."""
import shutil
import threading

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QTextBrowser, QVBoxLayout)

from . import APP_AUTHOR, APP_VERSION, appupdate, theme
from .widgets import run_async

CHECK_EVERY_MS = 6 * 60 * 60 * 1000          # while the app stays open


def _label(text="", obj=None, font=None, wrap=False):
    lab = QLabel(text)
    if obj:
        lab.setObjectName(obj)
    if font:
        lab.setFont(font)
    lab.setWordWrap(wrap)
    return lab


class UpdateChecker(QObject):
    """found(release) when a newer version is out; checked(text) after a check."""
    found = Signal(object)
    checked = Signal(str, bool)       # status text, update available

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.latest = None
        self.busy = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.check(manual=False))
        self.timer.start(CHECK_EVERY_MS)

    def check(self, manual=False):
        if self.busy or (not manual and not self.settings.check_app_updates):
            return
        self.busy = True

        def done(rel):
            self.busy = False
            self.latest = rel
            if rel.newer:
                self.checked.emit(f"Monotone {rel.version} is available.", True)
                if manual or self.settings.skipped_version != rel.version:
                    self.found.emit(rel)
            else:
                self.checked.emit(f"You have the latest version ({APP_VERSION}).", False)

        def failed(err):
            self.busy = False
            msg = str(err) if isinstance(err, appupdate.UpdateError) else "Couldn't check for updates."
            self.checked.emit(msg, False)

        run_async(appupdate.fetch_latest, on_done=done, on_error=failed)


class _Progress(QObject):
    step = Signal(int, int)
    done = Signal(object)
    failed = Signal(str)


class UpdateDialog(QDialog):
    def __init__(self, win, rel):
        super().__init__(win)
        self.win, self.rel = win, rel
        self._cancel = False
        self._busy = False
        c = win.colors
        self.setWindowTitle("Update available")
        self.setModal(True)
        self.setMinimumSize(560, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(36, 32, 36, 26)
        lay.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(18)
        logo = QLabel()
        logo.setPixmap(theme.logo_pixmap(64, c["text"], plate=False))
        top.addWidget(logo, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(_label("A new version of Monotone is available", "Muted", theme.base_font(12)))
        col.addWidget(_label(f"Monotone {rel.version}", "H1", theme.base_font(24, QFont.Weight.DemiBold, display=True)))
        when = f"  ·  released {rel.published}" if rel.published else ""
        col.addWidget(_label(f"You have {APP_VERSION}{when}", "Muted"))
        top.addLayout(col, 1)
        lay.addLayout(top)
        lay.addSpacing(14)

        lay.addWidget(_label("WHAT'S NEW", "Muted", theme.base_font(10.5, QFont.Weight.DemiBold)))
        notes = QTextBrowser()
        notes.setOpenExternalLinks(True)
        notes.setMarkdown(rel.notes or "_No details were published for this version._")
        notes.setStyleSheet(f"QTextBrowser {{ background:{c['surface']}; border:1px solid {c['border']};"
                            f" border-radius:10px; padding:10px; color:{c['text']}; }}")
        notes.document().setDefaultFont(theme.base_font(13))
        lay.addWidget(notes, 1)
        lay.addSpacing(6)

        self.status = _label("", "Muted", wrap=True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.hide()
        lay.addWidget(self.bar)
        lay.addWidget(self.status)
        if not appupdate.can_self_install():
            self.status.setText("Download the new version from the release page and install it over this one. "
                                "Your Library, folders and settings stay.")
        lay.addSpacing(8)

        foot = QHBoxLayout()
        self.b_skip = QPushButton("Skip this version")
        self.b_later = QPushButton("Later")
        self.b_go = QPushButton("Download && install" if appupdate.can_self_install() else "Open release page")
        self.b_go.setObjectName("Primary")
        self.b_go.setDefault(True)
        for b in (self.b_skip, self.b_later, self.b_go):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        foot.addWidget(self.b_skip)
        foot.addStretch(1)
        foot.addWidget(self.b_later)
        foot.addWidget(self.b_go)
        lay.addLayout(foot)
        credit = _label(f"Monotone is developed by {APP_AUTHOR}. Updates come from its official GitHub page.",
                        "Faint", theme.base_font(10.5), wrap=True)
        lay.addSpacing(4)
        lay.addWidget(credit)

        self.b_skip.clicked.connect(self._skip)
        self.b_later.clicked.connect(self.reject)
        self.b_go.clicked.connect(self._go)

    def _skip(self):
        self.win.settings.set("skipped_version", self.rel.version)
        self.reject()

    def reject(self):
        if self._busy:
            self._cancel = True        # stops the download; the thread closes the dialog
            self.b_later.setEnabled(False)
            return
        super().reject()

    def _go(self):
        name, url = self.rel.asset()
        if not appupdate.can_self_install() or not url:
            QDesktopServices.openUrl(QUrl(self.rel.page))
            self.accept()
            return
        if self.win.manager.active_count():
            self.status.setText("Downloads are still running. They'll be cancelled when Monotone restarts "
                                "to install the update.")
        self._busy = True
        self.b_go.setEnabled(False)
        self.b_skip.setEnabled(False)
        self.b_later.setText("Cancel")
        self.bar.show()
        self.bar.setValue(0)
        self.status.setText("Downloading the update…")
        sig = _Progress(self)
        sig.step.connect(self._step)
        sig.done.connect(self._install)
        sig.failed.connect(self._failed)

        def work():
            try:
                path = appupdate.download(url, name, lambda d, t: sig.step.emit(d, t), lambda: self._cancel)
                sig.done.emit(path)
            except appupdate.UpdateError as e:
                sig.failed.emit(str(e))
        threading.Thread(target=work, daemon=True).start()

    def _step(self, done, total):
        if total:
            self.bar.setValue(int(done * 1000 / total))
            self.status.setText(f"Downloading the update…  {done / 1048576:.0f} of {total / 1048576:.0f} MB")

    def _failed(self, msg):
        self._busy = False
        if self._cancel:
            super().reject()
            return
        self.bar.hide()
        self.status.setText(msg)
        self.b_go.setEnabled(True)
        self.b_go.setText("Try again")
        self.b_skip.setEnabled(True)
        self.b_later.setEnabled(True)
        self.b_later.setText("Later")

    def _install(self, path):
        self._busy = False
        if self._cancel:
            shutil.rmtree(path.parent, ignore_errors=True)
            super().reject()
            return
        self.status.setText("Installing… Monotone will close and open again in a moment.")
        self.bar.setRange(0, 0)
        try:
            appupdate.start_install(path)
        except Exception as e:      # noqa: BLE001 - shown to the user
            msg = str(e) if isinstance(e, appupdate.UpdateError) else "Couldn't start the installer."
            self.bar.setRange(0, 1000)
            return self._failed(msg)
        self.win.quit_for_update()
        QTimer.singleShot(0, QApplication.quit)
