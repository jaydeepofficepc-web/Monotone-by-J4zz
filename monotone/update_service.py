"""Background update scheduling + the Components panel in Settings."""
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout, QWidget)

from . import theme, updater
from .widgets import run_async

INTERVALS = [("Every hour", 1), ("Every 6 hours", 6), ("Every day", 24), ("Only at launch", 0)]


class UpdateService(QObject):
    component = Signal(str, dict)        # dist, state
    busy_changed = Signal(bool)
    finished = Signal(dict, bool)        # summary, manual
    restart_needed = Signal(bool)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.states = updater.states()
        self.busy = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda: self.check(manual=False))
        settings.changed.connect(self._settings_changed)
        self._schedule()

    def _settings_changed(self, key):
        if key == "update_interval_hours":
            self._schedule()

    def _schedule(self):
        hours = self.settings.update_interval_hours
        self.timer.stop()
        if hours > 0:
            self.timer.start(hours * 3600 * 1000)

    def _progress(self, dist, status, detail):
        # called from the worker thread; signals are queued to the UI thread
        st = dict(self.states.get(dist, {}))
        st["status"], st["detail"] = status, detail
        self.states[dist] = st
        self.component.emit(dist, st)

    def check(self, manual=False, install=None):
        if self.busy:
            return
        if install is None:
            install = manual or self.settings.auto_update_engine
        self.busy = True
        self.busy_changed.emit(True)
        run_async(updater.check, install, self._progress,
                  on_done=lambda s: self._done(s, manual), on_error=lambda e: self._done({"error": str(e)}, manual))

    def _done(self, summary, manual):
        self.busy = False
        fresh = updater.states()
        for dist, st in fresh.items():
            old = self.states.get(dist, {})
            if old.get("status") == updater.FAILED:      # keep the reason visible
                st["status"], st["detail"] = old["status"], old.get("detail", "")
            self.states[dist] = st
            self.component.emit(dist, st)
        self.busy_changed.emit(False)
        self.restart_needed.emit(updater.restart_pending())
        self.finished.emit(summary, manual)


def spawn_new_instance():
    """Start a fresh copy of Monotone (the caller then quits this one)."""
    exe = sys.executable
    if getattr(sys, "frozen", False):
        app_bundle = next((p for p in Path(exe).parents if p.suffix == ".app"), None)
        if sys.platform == "darwin" and app_bundle:
            subprocess.Popen(["/bin/sh", "-c", f'sleep 1; open -n "{app_bundle}"'])
        else:
            QProcess.startDetached(exe, [])
    else:
        QProcess.startDetached(exe, [str(Path(__file__).resolve().parent.parent / "run.py")])


def _ago(ts):
    if not ts:
        return "Never checked"
    d = int(time.time() - ts)
    if d < 60:
        return "Checked just now"
    if d < 3600:
        return f"Checked {d // 60} min ago"
    if d < 86400:
        return f"Checked {d // 3600} h ago"
    return f"Checked {d // 86400} d ago"


class ComponentsPanel(QWidget):
    """Settings → Components: every requirement, its version and status."""

    def __init__(self, service: UpdateService, settings, toast, on_restart):
        super().__init__()
        self.service, self.settings, self.toast = service, settings, toast
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        opts = QHBoxLayout()
        self.auto = QCheckBox("Install updates automatically")
        self.auto.setChecked(settings.auto_update_engine)
        self.auto.setCursor(Qt.CursorShape.PointingHandCursor)
        self.auto.toggled.connect(lambda v: settings.set("auto_update_engine", v))
        self.interval = QComboBox()
        for label, h in INTERVALS:
            self.interval.addItem(label, h)
        self.interval.setCurrentIndex(max(0, self.interval.findData(settings.update_interval_hours)))
        self.interval.currentIndexChanged.connect(
            lambda _i: settings.set("update_interval_hours", self.interval.currentData()))
        opts.addWidget(self.auto)
        opts.addStretch(1)
        opts.addWidget(QLabel("Check"))
        opts.addWidget(self.interval)
        lay.addLayout(opts)

        bar = QHBoxLayout()
        self.b_check = QPushButton("Check for updates")
        self.b_update = QPushButton("Update all")
        self.b_restart = QPushButton("Restart to apply")
        self.b_restart.setObjectName("Primary")
        for b in (self.b_check, self.b_update, self.b_restart):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        self.status = QLabel()
        self.status.setObjectName("Muted")
        bar.addWidget(self.b_check)
        bar.addWidget(self.b_update)
        bar.addSpacing(10)
        bar.addWidget(self.status, 1)
        bar.addWidget(self.b_restart)
        lay.addLayout(bar)

        card = QFrame()
        card.setObjectName("Card")
        self.grid = QGridLayout(card)
        self.grid.setContentsMargins(18, 12, 18, 12)
        self.grid.setHorizontalSpacing(18)
        self.grid.setVerticalSpacing(0)
        self.rows = {}
        head_font = theme.base_font(10.5, QFont.Weight.DemiBold)
        for col, text in enumerate(("COMPONENT", "INSTALLED", "LATEST", "STATUS")):
            h = QLabel(text)
            h.setObjectName("Faint")
            h.setFont(head_font)
            self.grid.addWidget(h, 0, col, Qt.AlignmentFlag.AlignLeft)
        for i, c in enumerate(updater.COMPONENTS, start=1):
            name = QLabel(f"{c.label}")
            name.setFont(theme.base_font(12.5, QFont.Weight.Medium))
            desc = QLabel(c.desc)
            desc.setObjectName("Muted")
            box = QVBoxLayout()
            box.setSpacing(1)
            box.setContentsMargins(0, 8, 0, 8)
            box.addWidget(name)
            box.addWidget(desc)
            w = QWidget()
            w.setLayout(box)
            cur, latest, status = QLabel(), QLabel(), QLabel()
            for lbl in (cur, latest):
                lbl.setFont(theme.base_font(12))
                lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            status.setFont(theme.base_font(12, QFont.Weight.Medium))
            status.setWordWrap(True)
            status.setMinimumWidth(150)
            self.grid.addWidget(w, i, 0)
            self.grid.addWidget(cur, i, 1)
            self.grid.addWidget(latest, i, 2)
            self.grid.addWidget(status, i, 3)
            self.rows[c.dist] = (cur, latest, status)
        self.grid.setColumnStretch(0, 3)
        self.grid.setColumnStretch(3, 2)
        lay.addWidget(card)

        foot = QHBoxLayout()
        note = QLabel("Updates are downloaded from PyPI, checksum-verified and test-started before use. "
                      "If a launch with new components fails, Monotone returns to the last working set automatically.")
        note.setObjectName("Faint")
        note.setWordWrap(True)
        self.b_reset = QPushButton("Use bundled versions")
        self.b_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        foot.addWidget(note, 1)
        foot.addSpacing(12)
        foot.addWidget(self.b_reset)
        lay.addLayout(foot)

        self.b_check.clicked.connect(lambda: service.check(manual=True, install=False))
        self.b_update.clicked.connect(lambda: service.check(manual=True, install=True))
        self.b_restart.clicked.connect(on_restart)
        self.b_reset.clicked.connect(self._reset)
        service.component.connect(self._update_row)
        service.busy_changed.connect(self._busy)
        service.restart_needed.connect(self.b_restart.setVisible)
        service.finished.connect(lambda *_: self._refresh_status())
        for dist, st in service.states.items():
            self._update_row(dist, st)
        self.b_restart.setVisible(updater.restart_pending())
        self._refresh_status()
        self._tick = QTimer(self, interval=30000, timeout=self._refresh_status)
        self._tick.start()

    def _reset(self):
        updater.reset()
        self.b_restart.setVisible(True)
        self.toast("Bundled versions will be used after a restart.")

    def _busy(self, busy):
        self.b_check.setEnabled(not busy)
        self.b_update.setEnabled(not busy)
        self.b_reset.setEnabled(not busy)
        if busy:
            self.status.setText("Checking for updates…")
        else:
            self._refresh_status()

    def _refresh_status(self):
        if self.service.busy:
            return
        n = sum(1 for st in self.service.states.values() if st.get("status") == updater.AVAILABLE)
        r = sum(1 for st in self.service.states.values() if st.get("status") == updater.READY)
        parts = [_ago(updater.last_checked())]
        if n:
            parts.append(f"{n} update{'s' if n != 1 else ''} available")
        if r:
            parts.append(f"{r} ready after restart")
        self.status.setText("  ·  ".join(parts))
        self.b_update.setVisible(bool(n))

    def _update_row(self, dist, st):
        row = self.rows.get(dist)
        if not row:
            return
        cur, latest, status = row
        cur.setText(st.get("current") or "—")
        latest.setText(st.get("latest") or "—")
        s = st.get("status") or ""
        detail = st.get("detail") or ""
        text = s
        if s == updater.READY:
            v = detail or st.get("staged") or ""
            text = f"{v} ready · restart" if v else s
        elif s == updater.UPDATING:
            text = f"Updating to {detail}…" if detail else s
        elif s == updater.AVAILABLE and detail:
            text = f"{detail} available"
        elif s == updater.FAILED and detail:
            text = f"Failed · {detail}"
        status.setText(text)
        status.setToolTip(detail)
        status.setObjectName("" if s in (updater.READY, updater.AVAILABLE, updater.UPDATING, updater.FAILED)
                            else "Muted")
        status.style().unpolish(status)
        status.style().polish(status)
