"""Main window."""
import os
import subprocess
import sys

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QFontMetrics, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame,
                               QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit, QListView, QMainWindow,
                               QMenu, QMessageBox, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSpinBox,
                               QSplitter, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from . import APP_AUTHOR, APP_NAME, APP_VERSION, account, engine, theme, updater
from .library import OFFLINE_QUALITIES, Library, offline_option
from .library_ui import AboutCard, AccountChip, Brand, LibraryPage, SignInDialog, WhatsNewDialog, build_save_menu
from .dialogs import BatchDialog, DownloadDialog
from .downloads import ACTIVE, CANCELLED, DONE, DOWNLOADING, FAILED, PROCESSING, QUEUED, DownloadManager
from .paths import app_support_dir
from .player import Player
from .streamproxy import StreamProxy
from .update_service import ComponentsPanel, UpdateService, spawn_new_instance
from .widgets import EntryDelegate, EntryModel, ThumbLoader, Toast, fmt_duration, fmt_views, run_async


def _label(text="", obj=None, font=None, wrap=False):
    l = QLabel(text)
    if obj:
        l.setObjectName(obj)
    if font:
        l.setFont(font)
    l.setWordWrap(wrap)
    return l


def _short(path):
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path.startswith(home) else path


def reveal(path):
    if not path:
        return
    if sys.platform == "darwin":
        if os.path.isfile(path):
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["open", path if os.path.isdir(path) else os.path.dirname(path)])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(path if os.path.isdir(path) else os.path.dirname(path)))


def _speed(b):
    if not b:
        return ""
    for unit in ("B/s", "KB/s", "MB/s", "GB/s"):
        if b < 1024:
            return f"{b:.0f} {unit}" if unit in ("B/s", "KB/s") else f"{b:.1f} {unit}"
        b /= 1024
    return ""


def _eta(s):
    if s is None:
        return ""
    s = int(s)
    if s >= 3600:
        return f"{s // 3600}h {s % 3600 // 60}m left"
    if s >= 60:
        return f"{s // 60}m {s % 60:02d}s left"
    return f"{s}s left"


# ====================================================================== location
class LocationPicker(QWidget):
    """'Ask for every download' tick box sitting above the default folder."""

    def __init__(self, settings, colors_fn):
        super().__init__()
        self.settings = settings
        self.colors_fn = colors_fn
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.ask = QCheckBox("Ask for every download")
        self.ask.setCursor(Qt.CursorShape.PointingHandCursor)
        lay.addWidget(self.ask)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.icon = QLabel()
        self.path = QLabel()
        self.path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.change = QPushButton("Change…")
        self.change.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.icon)
        row.addWidget(self.path, 1)
        row.addWidget(self.change)
        self.box = QFrame()
        self.box.setObjectName("Card")
        self.box.setLayout(row)
        row.setContentsMargins(14, 10, 10, 10)
        lay.addWidget(self.box)
        self.hint = _label("", "Muted", wrap=True)
        lay.addWidget(self.hint)
        self.ask.toggled.connect(lambda v: settings.set("ask_every_download", v))
        self.change.clicked.connect(self._choose)
        settings.changed.connect(self._sync)
        self._sync()

    def _choose(self):
        d = QFileDialog.getExistingDirectory(self, "Default download folder", self.settings.download_dir)
        if d:
            self.settings.set("download_dir", d)

    def _sync(self, *_):
        ask = self.settings.ask_every_download
        self.ask.blockSignals(True)
        self.ask.setChecked(ask)
        self.ask.blockSignals(False)
        self.path.setText(_short(self.settings.download_dir))
        self.box.setEnabled(not ask)
        fx = self.box.graphicsEffect() or QGraphicsOpacityEffect(self.box)
        fx.setOpacity(0.45 if ask else 1.0)
        self.box.setGraphicsEffect(fx)
        self.hint.setText("A folder picker opens for each download." if ask
                          else "Every download is saved to this folder automatically.")
        self.apply_theme()

    def apply_theme(self):
        self.icon.setPixmap(theme.icon_pixmap("folder", self.colors_fn()["text"], 18))


# ====================================================================== download row
class DownloadRow(QFrame):
    def __init__(self, task, manager, colors):
        super().__init__()
        self.task, self.manager = task, manager
        self.setObjectName("Row")
        self.colors = colors
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 14, 14, 14)
        lay.setSpacing(14)
        self.kind_icon = QLabel()
        self.kind_icon.setFixedSize(36, 36)
        self.kind_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.kind_icon)

        mid = QVBoxLayout()
        mid.setSpacing(6)
        self.title = _label("", font=theme.base_font(13, QFont.Weight.Medium))
        self.title.setMinimumWidth(100)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.sub = _label("", "Muted", font=theme.base_font(11.5))
        self.sub.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        mid.addWidget(self.title)
        mid.addWidget(self.bar)
        mid.addWidget(self.sub)
        lay.addLayout(mid, 1)

        self.pct = _label("", font=theme.base_font(20, QFont.Weight.Light, display=True))
        self.pct.setFixedWidth(84)
        self.pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self.pct)

        self.b_cancel = self._tb("close", "Cancel download")
        self.b_retry = self._tb("retry", "Try again")
        self.b_open = self._tb("folder", "Show in Finder")
        self.b_remove = self._tb("close", "Remove from list")
        for b in (self.b_retry, self.b_open, self.b_cancel, self.b_remove):
            lay.addWidget(b)
        self.b_cancel.clicked.connect(lambda: manager.cancel(task))
        self.b_retry.clicked.connect(lambda: manager.retry(task))
        self.b_open.clicked.connect(lambda: reveal(task.filepath or task.outdir))
        self.b_remove.clicked.connect(self._remove)
        self.apply_theme(colors)
        self.refresh()

    def _tb(self, name, tip):
        b = QToolButton()
        b.setObjectName("Ghost")
        b.setProperty("icon_name", name)
        b.setToolTip(tip)
        b.setIconSize(QSize(16, 16))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        return b

    def _remove(self):
        self.manager.remove(self.task)  # the page drops this row on counts_changed

    def apply_theme(self, colors):
        self.colors = colors
        for b in (self.b_cancel, self.b_retry, self.b_open, self.b_remove):
            b.setIcon(theme.icon(b.property("icon_name"), colors["text"], 16))
        name = {"video": "watch", "audio": "music", "thumbnail": "image"}.get(self.task.kind, "watch")
        self.kind_icon.setPixmap(theme.icon_pixmap(name, colors["text"], 20))
        self.kind_icon.setStyleSheet(f"background:{colors['surface2']}; border-radius: 18px;")

    def refresh(self):
        t = self.task
        fm = QFontMetrics(self.title.font())
        self.title.setText(fm.elidedText(t.title, Qt.TextElideMode.ElideRight, max(120, self.title.width())))
        self.title.setToolTip(t.title)
        pct = int(t.progress * 100)
        self.bar.setValue(int(t.progress * 1000))
        parts = [t.tag]
        if t.status == DOWNLOADING:
            from .engine import human_size
            parts += [human_size(t.size) if t.size else "", _speed(t.speed), _eta(t.eta)]
            self.pct.setText(f"{pct}%")
        elif t.status == PROCESSING:
            parts.append(t.detail or "Processing")
            self.pct.setText(f"{pct}%")
        elif t.status == DONE:
            parts.append("Completed · " + _short(os.path.dirname(t.filepath) if t.filepath else t.outdir))
            self.pct.setText("100%")
        elif t.status == FAILED:
            parts.append(t.error or "Failed")
            self.pct.setText("")
        elif t.status == CANCELLED:
            parts.append("Cancelled")
            self.pct.setText("")
        elif t.status == QUEUED:
            parts.append("Waiting in queue")
            self.pct.setText("0%")
        else:
            parts.append(t.detail or "Starting")
            self.pct.setText(f"{pct}%")
        text = "  ·  ".join(p for p in parts if p)
        self.sub.setText(text)
        self.sub.setToolTip(t.error or text)
        active = t.status in ACTIVE or t.status == QUEUED
        self.b_cancel.setVisible(active)
        self.b_retry.setVisible(t.status in (FAILED, CANCELLED))
        self.b_open.setVisible(t.status == DONE)
        self.b_remove.setVisible(not active)
        self.bar.setVisible(t.status not in (FAILED, CANCELLED))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.refresh()


# ====================================================================== pages
class WatchPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.settings = win.settings
        self.setObjectName("Page")
        self.info = None
        self.entry = None
        self._token = 0
        self._retry_used = False

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 22, 28, 22)
        root.setSpacing(18)

        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText("Paste a YouTube link, playlist, or search…")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self.go)
        self.search_icon = QLabel(self.search)
        self.search_icon.move(14, 12)
        self.busy = _label("", "Muted")
        top.addWidget(self.search, 1)
        top.addSpacing(10)
        top.addWidget(self.busy)
        root.addLayout(top)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(24)

        # left column - player and details
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(14)
        self.player = Player(self.settings)
        self.player.show_message("Paste a link or search to begin")
        ll.addWidget(self.player)
        self.title = _label("", "H1", theme.base_font(19, QFont.Weight.DemiBold, display=True), wrap=True)
        self.meta = _label("", "Muted")
        ll.addWidget(self.title)
        ll.addWidget(self.meta)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.b_dl = QPushButton("  Download")
        self.b_dl.setObjectName("Primary")
        self.b_audio = QPushButton("  Audio")
        self.b_thumb = QPushButton("  Thumbnail")
        self.b_save = QPushButton("  Save")
        self.b_save.setToolTip("Save to a folder in your Library")
        self.b_save.clicked.connect(self._save_menu)
        for b in (self.b_dl, self.b_audio, self.b_thumb, self.b_save):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setEnabled(False)
            actions.addWidget(b)
        actions.addStretch(1)
        self.quality = QComboBox()
        self.quality.setMinimumWidth(96)
        self.quality.setToolTip("Playback quality")
        self.quality.setEnabled(False)
        # quality lives in the player's control bar, next to volume
        self.player.bar.insertWidget(self.player.bar.indexOf(self.player.status) + 1, self.quality)
        ll.addLayout(actions)
        self._action_texts = {self.b_dl: "  Download", self.b_audio: "  Audio",
                              self.b_thumb: "  Thumbnail", self.b_save: self.b_save.text()}
        self._compact = None
        ll.addStretch(1)
        self.left = left
        split.addWidget(left)
        split.splitterMoved.connect(lambda *_: self._fit_player())

        # right column - list
        right = QWidget()
        right.setMinimumWidth(380)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        self.list_title = _label("Up next", font=theme.base_font(14, QFont.Weight.DemiBold))
        self.list_count = _label("", "Muted")
        hl = QHBoxLayout()
        hl.addWidget(self.list_title, 1)
        hl.addWidget(self.list_count)
        rl.addLayout(hl)
        sel = QHBoxLayout()
        self.select_all = QCheckBox("Select all")
        self.select_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_batch = QPushButton("Download selected")
        self.b_batch.setEnabled(False)
        self.b_batch.setCursor(Qt.CursorShape.PointingHandCursor)
        sel.addWidget(self.select_all)
        sel.addStretch(1)
        sel.addWidget(self.b_batch)
        rl.addLayout(sel)
        self.model = EntryModel()
        self.view = QListView()
        self.view.setModel(self.model)
        self.delegate = EntryDelegate(win.thumbs, self.view)
        self.view.setItemDelegate(self.delegate)
        self.view.setMouseTracking(True)
        self.view.setUniformItemSizes(True)
        self.view.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.view.verticalScrollBar().setSingleStep(18)
        self.view.setSelectionMode(QListView.SelectionMode.NoSelection)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.view.customContextMenuRequested.connect(self._row_menu)
        self.empty = _label("Search results and playlist videos appear here.", "Faint", wrap=True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.list_stack = QStackedWidget()
        self.list_stack.addWidget(self.empty)
        self.list_stack.addWidget(self.view)
        rl.addWidget(self.list_stack, 1)
        split.addWidget(right)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        split.setSizes([880, 420])
        root.addWidget(split, 1)

        self.view.clicked.connect(lambda i: self.play_row(i.row()))
        # Start preparing a video as soon as the mouse rests on it.
        self._hover_row = -1
        self._hover_timer = QTimer(self, singleShot=True, interval=250, timeout=self._prefetch_hovered)
        self.view.entered.connect(self._hovered)
        self.model.dataChanged.connect(self._update_batch)
        self.model.modelReset.connect(self._update_batch)
        self.select_all.toggled.connect(self.model.set_all)
        self.b_batch.clicked.connect(self.batch_download)
        self.b_dl.clicked.connect(lambda: self.download_current("video"))
        self.b_audio.clicked.connect(lambda: self.download_current("audio"))
        self.b_thumb.clicked.connect(lambda: self.download_current("thumbnail"))
        self.quality.activated.connect(self._quality_changed)
        self.player.ended.connect(self._ended)
        self.player.error.connect(self._play_error)
        self.player.next_requested.connect(lambda: self.step(1))
        self.player.prev_requested.connect(lambda: self.step(-1))
        QShortcut(QKeySequence("Ctrl+L"), self, activated=lambda: (self.search.setFocus(), self.search.selectAll()))
        QShortcut(QKeySequence("Ctrl+S"), self, activated=lambda: self.b_save.isEnabled() and self._save_menu())
        # Remember where saved videos were left off.
        self._pos_timer = QTimer(self, interval=5000, timeout=self._remember_position)
        self._pos_timer.start()
        win.library.changed.connect(self._update_save_button)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self._fit_player)

    def _fit_player(self):
        w = self.left.width()
        compact = w < 600
        if compact != self._compact:
            self._compact = compact
            self._apply_action_texts()
        h = min(int(w * 9 / 16), max(220, self.height() - 330))
        self.player.box.setFixedHeight(h)

    def apply_theme(self, c):
        self.search_icon.setPixmap(theme.icon_pixmap("search", c["muted"], 18))
        self.b_dl.setIcon(theme.icon("download", c["inv_text"], 16))
        self.b_audio.setIcon(theme.icon("music", c["text"], 16))
        self.b_thumb.setIcon(theme.icon("image", c["text"], 16))
        self._update_save_button()
        self.player.apply_theme(c)
        self.delegate.colors = c
        self.delegate._rounded.clear()
        self.view.viewport().update()

    # -------------------------------------------------------------- search / resolve
    def go(self, text=None):
        text = (text or self.search.text()).strip()
        if not text:
            return
        self._token += 1
        tok = self._token
        self.busy.setText("Loading…")
        self.search.setEnabled(False)
        run_async(engine.resolve, text, self.settings,
                  on_done=lambda r: self._resolved(tok, r), on_error=lambda e: self._resolve_failed(tok, e))

    def _resolved(self, tok, res):
        self.search.setEnabled(True)
        self.busy.setText("")
        if tok != self._token:
            return
        entries = res.get("entries") or []
        if not entries:
            self.win.toast("Nothing found.")
            return
        kind = res.get("kind")
        start = res.get("start", 0)
        self.load_list(entries, res.get("title") or "Up next", -1)
        if kind == "video" and res.get("info"):
            self.play_row(0, info=res["info"])
        elif start is not None and start >= 0:
            self.play_row(start)

    def load_list(self, entries, title, start=0):
        """Show a list (search, playlist, Library folder) and optionally play one."""
        self.model.set_entries(entries)
        self.select_all.blockSignals(True)
        self.select_all.setChecked(False)
        self.select_all.blockSignals(False)
        self.list_stack.setCurrentWidget(self.view)
        self.list_title.setText(QFontMetrics(self.list_title.font()).elidedText(
            title or "Up next", Qt.TextElideMode.ElideRight, 260))
        self.list_title.setToolTip(title or "")
        n = len(entries)
        self.list_count.setText(f"{n} video{'s' if n != 1 else ''}")
        if start is not None and start >= 0:
            self.play_row(start)

    def _resolve_failed(self, tok, e):
        self.search.setEnabled(True)
        self.busy.setText("")
        if tok == self._token:
            self.win.toast(engine.friendly_error(e))

    # -------------------------------------------------------------- playback
    def play_row(self, row, info=None):
        if not (0 <= row < len(self.model.entries)):
            return
        self._remember_position()
        self.model.set_current(row)
        self.view.scrollTo(self.model.index(row))
        self.entry = self.model.entries[row]
        self.info = None
        self._retry_used = False
        self.title.setText(self.entry["title"])
        self.meta.setText(" · ".join(x for x in (self.entry.get("channel"), fmt_views(self.entry.get("views")),
                                                  fmt_duration(self.entry.get("duration"))) if x))
        for b in (self.b_dl, self.b_audio, self.b_thumb, self.b_save):
            b.setEnabled(True)
        self._update_save_button()
        self.player.set_title(self.entry["title"], self.entry.get("channel"))
        self.player.set_neighbours(row > 0, row < len(self.model.entries) - 1)
        self.player.show_message("Loading…")
        self._token += 1
        tok = self._token
        saved = self.win.library.get(self.entry.get("id")) if self.entry.get("id") else None
        resume = self._resume_point(saved)
        if saved and saved["offline"]:
            # Offline copy: play the file on this Mac, no internet needed.
            self._play_local(saved, resume)
            return
        if info:
            self._got_info(tok, info, resume)
        else:
            run_async(engine.get_info, self.entry["url"], self.settings,
                      on_done=lambda i: self._got_info(tok, i, resume), on_error=lambda e: self._info_failed(tok, e))

    @staticmethod
    def _resume_point(saved):
        if not saved:
            return 0
        pos, dur = saved.get("position_ms") or 0, (saved.get("duration") or 0) * 1000
        if pos < 15000 or (dur and pos > dur - 20000):
            return 0
        return pos

    def _play_local(self, saved, start_ms=0):
        from PySide6.QtCore import QUrl as _U
        self.quality.blockSignals(True)
        self.quality.clear()
        self.quality.addItem("Offline", "offline")
        self.quality.setEnabled(False)
        self.quality.blockSignals(False)
        self.meta.setText(" · ".join(x for x in ("Offline copy", self.entry.get("channel"),
                                                  fmt_duration(self.entry.get("duration"))) if x))
        self.player.load(_U.fromLocalFile(saved["local_file"]).toString(), None, "", start_ms)

    def _remember_position(self):
        e = self.entry
        if not e or not e.get("id") or not self.player.is_active():
            return
        if self.win.library.is_saved(e["id"]):
            self.win.library.set_position(e["id"], self.player.vplayer.position())

    def _update_save_button(self, *_):
        e = self.entry
        saved = bool(e and e.get("id") and self.win.library.is_saved(e["id"]))
        c = self.win.colors
        self._action_texts[self.b_save] = "  Saved" if saved else "  Save"
        self.b_save.setIcon(theme.icon("bookmark_on" if saved else "bookmark", c["text"], 16))
        self._apply_action_texts()

    def _apply_action_texts(self):
        """Icon-only buttons when the player column is narrow."""
        tips = {self.b_dl: "Download video", self.b_audio: "Download audio only",
                self.b_thumb: "Download thumbnail", self.b_save: "Save to a folder  (⌘S)"}
        for b, t in self._action_texts.items():
            b.setText("" if self._compact else t)
            b.setToolTip(tips[b])

    def _save_menu(self):
        if not self.entry:
            return
        e = dict(self.entry)
        if self.info:
            e.update(title=self.info.get("title") or e["title"],
                     channel=self.info.get("channel") or self.info.get("uploader") or e.get("channel"),
                     duration=self.info.get("duration") or e.get("duration"))
        menu = build_save_menu(self.win, e, self)
        menu.exec(self.b_save.mapToGlobal(self.b_save.rect().bottomLeft()))
        self._update_save_button()

    def _row_menu(self, pos):
        idx = self.view.indexAt(pos)
        if not idx.isValid():
            return
        e = self.model.entries[idx.row()]
        menu = QMenu(self)
        menu.addAction("Play", lambda: self.play_row(idx.row()))
        sub = build_save_menu(self.win, e, menu)
        sub.setTitle("Save to folder")
        menu.addMenu(sub)
        menu.addAction("Download…", lambda: self.win.open_download_dialog(e, None, "video"))
        menu.addSeparator()
        menu.addAction("Open on YouTube", lambda: QDesktopServices.openUrl(QUrl(e["url"])))
        menu.exec(self.view.viewport().mapToGlobal(pos))

    def _got_info(self, tok, info, start_ms=0, fresh=False):
        if tok != self._token:
            return
        self.info = info
        self.title.setText(info.get("title") or self.entry["title"])
        self.player.set_title(info.get("title") or self.entry["title"],
                              info.get("channel") or info.get("uploader") or self.entry.get("channel"))
        meta = " · ".join(x for x in (info.get("channel") or info.get("uploader"),
                                      fmt_views(info.get("view_count")), fmt_duration(info.get("duration")),
                                      self._date(info.get("upload_date"))) if x)
        self.meta.setText(meta)
        if info.get("is_live") or info.get("live_status") == "is_live":
            self.meta.setText(meta + " · LIVE")
        heights = engine.playback_qualities(info)
        self.quality.blockSignals(True)
        self.quality.clear()
        self.quality.addItem("Auto", "auto")
        for h in heights:
            self.quality.addItem(f"{h}p", str(h))
        want = self.settings.playback_quality
        i = self.quality.findData(want)
        self.quality.setCurrentIndex(i if i >= 0 else 0)
        self.quality.setEnabled(True)
        self.quality.blockSignals(False)
        self._start(start_ms)

    def _start(self, start_ms=0):
        data = self.quality.currentData() or "auto"
        max_h = 1080 if data == "auto" else int(data)
        try:
            s = engine.playback_streams(self.info, max_h)
        except Exception as e:
            self.player.show_message(engine.friendly_error(e))
            return
        proxy = self.win.proxy
        v = s["video"]
        vurl = v["url"] if "m3u8" in str(v.get("protocol")) else proxy.register(v)
        aurl = proxy.register(s["audio"]) if s["audio"] else None
        self.player.load(vurl, aurl, "", start_ms)
        # Get the next video in the list ready while this one plays.
        QTimer.singleShot(3000, self._prefetch_next)

    def _hovered(self, idx):
        self._hover_row = idx.row()
        self._hover_timer.start()

    def _prefetch_hovered(self):
        r = self._hover_row
        if 0 <= r < len(self.model.entries) and r != self.model.current:
            engine.prefetch(self.model.entries[r]["url"], self.settings)

    def _prefetch_next(self):
        r = self.model.current + 1
        if 0 <= r < len(self.model.entries):
            engine.prefetch(self.model.entries[r]["url"], self.settings)

    def _quality_changed(self, _i):
        data = self.quality.currentData()
        if data == "offline":
            return
        self.settings.set("playback_quality", data)
        if self.info:
            self._start(self.player.vplayer.position())

    def _info_failed(self, tok, e):
        if tok != self._token:
            return
        msg = engine.friendly_error(e)
        self.player.show_message(msg)
        self.win.toast(msg)

    def _play_error(self, msg):
        if self.quality.currentData() == "offline":
            # The offline file is gone or unreadable: forget it and stream instead.
            self.win.library.set_local_file(self.entry["id"], "")
            self.win.toast("The offline copy couldn't be played, so it's streaming instead.")
            self.play_row(self.model.current)
            return
        # Stream URLs can expire or be refused; fetch fresh ones once.
        if self.entry and not self._retry_used:
            self._retry_used = True
            pos = self.player.vplayer.position()
            tok = self._token
            run_async(engine.get_info, self.entry["url"], self.settings, True,
                      on_done=lambda i: self._got_info(tok, i, pos),
                      on_error=lambda e: self._info_failed(tok, e))
        else:
            self.player.show_message("Couldn't play this video. You can still download it.")

    def _ended(self):
        if self.settings.autoplay_next:
            self.step(1)

    def step(self, d):
        r = self.model.current + d
        if 0 <= r < len(self.model.entries):
            self.play_row(r)

    @staticmethod
    def _date(d):
        if not d or len(d) != 8:
            return ""
        import calendar
        return f"{calendar.month_abbr[int(d[4:6])]} {int(d[6:])}, {d[:4]}"

    # -------------------------------------------------------------- downloads
    def download_current(self, tab):
        if not self.entry:
            return
        self.win.open_download_dialog(self.entry, self.info, tab)

    def _update_batch(self, *_):
        n = len(self.model.checked)
        self.b_batch.setEnabled(n > 0)
        self.b_batch.setText(f"Download selected ({n})" if n else "Download selected")
        self.b_batch.setObjectName("Primary" if n else "")
        self.b_batch.style().unpolish(self.b_batch)
        self.b_batch.style().polish(self.b_batch)

    def batch_download(self):
        rows = sorted(self.model.checked)
        if rows:
            self.win.open_batch_dialog([self.model.entries[r] for r in rows])


class DownloadsPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("Page")
        self.rows = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 30, 36, 24)
        root.setSpacing(18)
        head = QHBoxLayout()
        head.addWidget(_label("Downloads", "H1", theme.base_font(26, QFont.Weight.DemiBold, display=True)), 1)
        self.b_clear = QPushButton("Clear finished")
        self.b_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_clear.clicked.connect(self.clear)
        self.b_folder = QPushButton("Open folder")
        self.b_folder.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_folder.clicked.connect(lambda: reveal(win.settings.download_dir))
        head.addWidget(self.b_folder)
        head.addWidget(self.b_clear)
        root.addLayout(head)

        self.location = LocationPicker(win.settings, lambda: win.colors)
        root.addWidget(self.location)

        self.summary = _label("", "Muted")
        root.addWidget(self.summary)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        inner = QWidget()
        self.list = QVBoxLayout(inner)
        self.list.setContentsMargins(0, 0, 6, 0)
        self.list.setSpacing(10)
        self.list.addStretch(1)
        self.scroll.setWidget(inner)
        self.empty = _label("No downloads yet.\nPick a video and press Download.", "Faint")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setFont(theme.base_font(14))
        self.stack = QStackedWidget()
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.scroll)
        root.addWidget(self.stack, 1)

        m = win.manager
        m.added.connect(self._added)
        m.updated.connect(self._updated)
        m.counts_changed.connect(self._counts)

    def _added(self, task):
        row = DownloadRow(task, self.win.manager, self.win.colors)
        self.rows[task.id] = row
        self.list.insertWidget(0, row)
        self.stack.setCurrentWidget(self.scroll)

    def _updated(self, task):
        row = self.rows.get(task.id)
        if row:
            row.refresh()

    def _counts(self, active, total):
        self.summary.setText(f"{active} active  ·  {total} total" if total else "")
        for tid in list(self.rows):
            if not any(t.id == tid for t in self.win.manager.tasks):
                r = self.rows.pop(tid)
                r.setParent(None)
                r.deleteLater()
        self.stack.setCurrentWidget(self.scroll if self.rows else self.empty)

    def clear(self):
        self.win.manager.clear_finished()

    def apply_theme(self, c):
        self.location.apply_theme()
        for r in self.rows.values():
            r.apply_theme(c)


class SettingsPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        s = win.settings
        self.setObjectName("Page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)
        body = QWidget()
        scroll.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(36, 30, 36, 30)
        lay.setSpacing(8)
        lay.addWidget(_label("Settings", "H1", theme.base_font(26, QFont.Weight.DemiBold, display=True)))
        lay.addSpacing(14)

        def section(title, sub=""):
            lay.addSpacing(16)
            lay.addWidget(_label(title.upper(), "Muted", theme.base_font(10.5, QFont.Weight.DemiBold)))
            if sub:
                lay.addWidget(_label(sub, "Faint", wrap=True))
            lay.addSpacing(6)

        def row(text, widget, sub=""):
            r = QHBoxLayout()
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(_label(text, font=theme.base_font(13)))
            if sub:
                col.addWidget(_label(sub, "Muted", wrap=True))
            r.addLayout(col, 1)
            r.addWidget(widget)
            lay.addLayout(r)
            lay.addSpacing(10)

        # appearance
        section("Appearance")
        seg = QWidget()
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(0)
        self.b_dark = QPushButton("Dark")
        self.b_light = QPushButton("Light")
        grp = QButtonGroup(self)
        for i, b in enumerate((self.b_dark, self.b_light)):
            b.setObjectName("Seg")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            rad = ("border-top-left-radius:9px;border-bottom-left-radius:9px;" if i == 0 else
                   "border-top-right-radius:9px;border-bottom-right-radius:9px;margin-left:-1px;")
            b.setStyleSheet(f"QPushButton#Seg {{ {rad} }}")
            grp.addButton(b)
            sl.addWidget(b)
        self.b_dark.clicked.connect(lambda: win.set_theme("dark"))
        self.b_light.clicked.connect(lambda: win.set_theme("light"))
        row("Theme", seg)

        # downloads
        section("Downloads")
        self.location = LocationPicker(s, lambda: win.colors)
        lay.addWidget(self.location)
        lay.addSpacing(14)
        self.conc = QSpinBox()
        self.conc.setRange(1, 10)
        self.conc.setValue(s.max_concurrent)
        self.conc.setFixedWidth(70)
        self.conc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.conc.valueChanged.connect(lambda v: s.set("max_concurrent", v))
        row("Simultaneous downloads", self.conc, "How many downloads run at the same time. The rest wait in a queue.")
        self.embed = QCheckBox("")
        self.embed.setChecked(s.embed_metadata)
        self.embed.toggled.connect(lambda v: s.set("embed_metadata", v))
        row("Embed title, artist & cover art", self.embed, "Adds metadata to files and cover art to audio files.")

        # playback
        section("Playback")
        self.autoplay = QCheckBox("")
        self.autoplay.setChecked(s.autoplay_next)
        self.autoplay.toggled.connect(lambda v: s.set("autoplay_next", v))
        row("Autoplay next in playlist", self.autoplay)

        # account
        section("YouTube account",
                "Sign in through your browser to see your playlists, liked videos and Watch later, and to "
                "play age-restricted videos. It also helps when YouTube asks to “confirm you’re not a bot”.")
        acc = QHBoxLayout()
        self.acc_status = _label("", wrap=True)
        acc.addWidget(self.acc_status, 1)
        self.b_account = QPushButton("Sign in…")
        self.b_account.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_account.clicked.connect(win.open_account)
        acc.addWidget(self.b_account)
        lay.addLayout(acc)
        lay.addSpacing(10)

        # library
        section("Library", "Saved videos and folders are kept on this Mac and are there every time you open "
                           "Monotone. Offline copies are stored as normal video files in this folder.")
        lib_row = QHBoxLayout()
        self.lib_path = _label("", "Muted")
        self.lib_path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        b_lib = QPushButton("Change…")
        b_lib.setCursor(Qt.CursorShape.PointingHandCursor)
        b_lib.clicked.connect(self._choose_library)
        b_show = QPushButton("Show")
        b_show.setCursor(Qt.CursorShape.PointingHandCursor)
        b_show.clicked.connect(lambda: win.reveal(win.library.offline_dir()))
        lib_row.addWidget(_label("Offline copies folder", font=theme.base_font(13)))
        lib_row.addStretch(1)
        lib_row.addWidget(self.lib_path)
        lib_row.addSpacing(8)
        lib_row.addWidget(b_show)
        lib_row.addWidget(b_lib)
        lay.addLayout(lib_row)
        lay.addSpacing(10)
        self.offq = QComboBox()
        for val, text in OFFLINE_QUALITIES:
            self.offq.addItem(text, val)
        self.offq.setCurrentIndex(max(0, self.offq.findData(s.offline_quality)))
        self.offq.currentIndexChanged.connect(lambda _i: s.set("offline_quality", self.offq.currentData()))
        self.offq.setMinimumWidth(200)
        row("Offline copy quality", self.offq, "Used for “Keep offline copy”. Files play on any Mac.")
        s.changed.connect(lambda k: self._sync_library() if k == "library_dir" else None)
        self._sync_library()

        section("Components",
                "Everything Monotone needs to run. New versions are found and installed automatically, "
                "so downloads keep working when YouTube changes.")
        self.components = ComponentsPanel(win.updates, s, win.toast, win.restart)
        lay.addWidget(self.components)
        lay.addSpacing(8)
        self.engine_label = _label("", "Faint", wrap=True)
        lay.addWidget(self.engine_label)
        section("About")
        self.about = AboutCard(win)
        self.about.whats_new.connect(lambda: WhatsNewDialog(win).exec())
        lay.addWidget(self.about)
        lay.addStretch(1)
        self.refresh_engine()

    def _sync_library(self):
        self.lib_path.setText(_short(self.win.library.offline_dir()))

    def _choose_library(self):
        d = QFileDialog.getExistingDirectory(self, "Folder for offline copies", self.win.library.offline_dir())
        if d:
            self.win.settings.set("library_dir", d)
            self.win.library.relink_offline()
            self.win.library.changed.emit()

    def refresh_account(self):
        w = self.win
        if w.is_signed_in():
            nm = w.account_info.get("name") or w.settings.account_name or "your account"
            br = account.LABELS.get(w.settings.cookies_browser, w.settings.cookies_browser)
            self.acc_status.setText(f"Signed in as {nm} through {br}.")
            self.b_account.setText("Manage…")
        elif w.settings.cookies_browser:
            self.acc_status.setText("Your browser sign-in couldn't be read. Click Reconnect to fix it.")
            self.b_account.setText("Reconnect…")
        else:
            self.acc_status.setText("Not signed in.")
            self.b_account.setText("Sign in…")

    def refresh_engine(self):
        st = engine.engine_status()
        parts = [f"Running yt-dlp {st['yt_dlp']}",
                 f"ffmpeg: {_short(st['ffmpeg'])}" if st["ffmpeg"] else "ffmpeg missing — merging & audio conversion unavailable",
                 f"JavaScript runtime: {st['js']}" if st["js"] else "No JavaScript runtime (install deno for best results)"]
        self.engine_label.setText("   ·   ".join(parts))

    def apply_theme(self, c, name):
        self.b_dark.setChecked(name == "dark")
        self.b_light.setChecked(name == "light")
        self.location.apply_theme()
        self.about.apply_theme(c)


# ====================================================================== window
class MainWindow(QMainWindow):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.colors = theme.PALETTES.get(settings.theme, theme.PALETTES["dark"])
        self.thumbs = ThumbLoader()
        self.proxy = StreamProxy()
        self.manager = DownloadManager(settings)
        self.updates = UpdateService(settings)
        self.library = Library(settings)
        self.account_info = {"ok": bool(settings.cookies_browser), "name": settings.account_name}
        self.account_checking = bool(settings.cookies_browser)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(theme.app_icon())
        self.resize(1360, 860)
        self.setMinimumSize(1020, 660)
        self.setAcceptDrops(True)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        side = QWidget()
        side.setObjectName("Sidebar")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        side.setFixedWidth(214)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 24, 14, 16)
        sl.setSpacing(4)
        self.brand = Brand(30, 13, 9.5)
        self.brand.setContentsMargins(12, 0, 0, 0)
        sl.addWidget(self.brand)
        sl.addSpacing(26)

        self.stack = QStackedWidget()
        self.watch = WatchPage(self)
        self.library_page = LibraryPage(self)
        self.downloads = DownloadsPage(self)
        self.settings_page = SettingsPage(self)
        for p in (self.watch, self.library_page, self.downloads, self.settings_page):
            p.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            self.stack.addWidget(p)

        self.nav = QButtonGroup(self)
        self.nav_buttons = []
        for i, (name, text) in enumerate((("watch", "Watch"), ("library", "Library"), ("downloads", "Downloads"),
                                          ("settings", "Settings"))):
            b = QPushButton(f"   {text}")
            b.setObjectName("Nav")
            b.setCheckable(True)
            b.setProperty("icon_name", name)
            b.setIconSize(QSize(18, 18))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav.addButton(b, i)
            self.nav_buttons.append(b)
            if name == "downloads":
                wrap = QHBoxLayout()
                wrap.setContentsMargins(0, 0, 0, 0)
                wrap.addWidget(b, 1)
                self.badge = _label("", "Badge")
                self.badge.setFixedHeight(18)
                self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
                self.badge.hide()
                self.badge.setParent(b)
                sl.addLayout(wrap)
            else:
                sl.addWidget(b)
        self.nav.idClicked.connect(self.stack.setCurrentIndex)
        self.nav_buttons[0].setChecked(True)
        sl.addStretch(1)

        self.b_theme = QPushButton()
        self.b_theme.setObjectName("Nav")
        self.b_theme.setIconSize(QSize(18, 18))
        self.b_theme.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_theme.setToolTip("Toggle dark / light  (⌘⇧L)")
        self.b_theme.clicked.connect(self.toggle_theme)
        self.b_restart = QPushButton("   Apply updates")
        self.b_restart.setObjectName("Nav")
        self.b_restart.setIconSize(QSize(18, 18))
        self.b_restart.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_restart.setToolTip("New component versions are ready. Click to restart Monotone and use them.")
        self.b_restart.clicked.connect(self.restart)
        self.b_restart.hide()
        self.account_chip = AccountChip(self)
        sl.addWidget(self.b_restart)
        sl.addWidget(self.b_theme)
        div = QFrame()
        div.setObjectName("Divider")
        sl.addSpacing(6)
        sl.addWidget(div)
        sl.addSpacing(6)
        sl.addWidget(self.account_chip)
        sl.addSpacing(8)
        self.credit = _label(f"v{APP_VERSION}  ·  Developed by {APP_AUTHOR}", "Faint", theme.base_font(10))
        self.credit.setContentsMargins(12, 0, 0, 0)
        self.credit.setToolTip(f"{APP_NAME} {APP_VERSION}, developed by {APP_AUTHOR}. "
                               "Components update automatically; see Settings → About.")
        sl.addWidget(self.credit)
        QShortcut(QKeySequence("Ctrl+Shift+L"), self, activated=self.toggle_theme)
        for i in range(4):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self,
                      activated=lambda i=i: (self.nav_buttons[i].setChecked(True), self.stack.setCurrentIndex(i)))

        h.addWidget(side)
        h.addWidget(self.stack, 1)
        self.toast_w = Toast(root)
        self.manager.counts_changed.connect(self._badge)
        self.manager.updated.connect(self._task_update)
        self.library.video_changed.connect(self.library_page.video_changed)
        self.library.video_changed.connect(lambda _v: self.watch._update_save_button())
        self.apply_theme(animate=False)
        self.refresh_account_ui()
        # Stay signed in: re-read the browser sign-in regularly.
        self._account_timer = QTimer(self, interval=account.REFRESH_SECONDS * 1000,
                                     timeout=lambda: self.check_account(refresh=True))
        self._account_timer.start()

        self.updates.restart_needed.connect(self.b_restart.setVisible)
        self.updates.finished.connect(self._updates_finished)

    # -------------------------------------------------------------- theme
    def toggle_theme(self):
        self.set_theme("light" if self.settings.theme == "dark" else "dark")

    def set_theme(self, name):
        if name == self.settings.theme:
            self.settings_page.apply_theme(self.colors, name)
            return
        self.settings.set("theme", name)
        self.colors = theme.PALETTES[name]
        self.apply_theme(animate=True)

    def apply_theme(self, animate=False):
        c = self.colors
        overlay = None
        if animate and self.isVisible():
            overlay = QLabel(self)
            overlay.setPixmap(self.grab())
            overlay.setGeometry(self.rect())
            overlay.show()
            overlay.raise_()
        check = app_support_dir() / f"check-{c['inv_text'].lstrip('#')}.png"
        chevron = app_support_dir() / f"chevron-{c['muted'].lstrip('#')}.png"
        if not check.exists():
            theme.icon("check", c["inv_text"], 16).pixmap(32, 32).save(str(check))
        if not chevron.exists():
            theme.icon("chevron", c["muted"], 12).pixmap(24, 24).save(str(chevron))
        qss = theme.stylesheet(c).replace("__CHECK__", check.as_posix()).replace("__CHEVRON__", chevron.as_posix())
        QApplication.instance().setStyleSheet(qss)
        for b in self.nav_buttons:
            b.setIcon(theme.icon(b.property("icon_name"), c["text"], 18))
        dark = self.settings.theme == "dark"
        self.b_theme.setIcon(theme.icon("sun" if dark else "moon", c["text"], 18))
        self.b_restart.setIcon(theme.icon("retry", c["text"], 18))
        self.b_theme.setText("   Light mode" if dark else "   Dark mode")
        self.watch.apply_theme(c)
        self.library_page.apply_theme(c)
        self.brand.apply_theme(c)
        self.account_chip.refresh()
        self.downloads.apply_theme(c)
        self.settings_page.apply_theme(c, self.settings.theme)
        if overlay:
            fx = QGraphicsOpacityEffect(overlay)
            overlay.setGraphicsEffect(fx)
            anim = QPropertyAnimation(fx, b"opacity", overlay)
            anim.setDuration(320)
            anim.setStartValue(1.0)
            anim.setEndValue(0.0)
            anim.setEasingCurve(QEasingCurve.Type.InOutQuad)
            anim.finished.connect(overlay.deleteLater)
            anim.start()

    # -------------------------------------------------------------- misc
    def toast(self, text, ms=4200):
        self.toast_w.show_text(text, ms)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast_w.isVisible():
            tw = self.toast_w
            tw.move(self.centralWidget().width() - tw.width() - 24, self.centralWidget().height() - tw.height() - 24)

    def _badge(self, active, total):
        if active:
            self.badge.setText(str(active))
            self.badge.adjustSize()
            w = max(18, self.badge.width())
            self.badge.setFixedWidth(w)
            b = self.nav_buttons[2]
            self.badge.move(b.width() - w - 12, (b.height() - 18) // 2)
            self.badge.show()
        else:
            self.badge.hide()

    def _task_update(self, task):
        vid = task.option.get("library_vid")
        if vid and task.status == DONE and not getattr(task, "_announced", False):
            path = task.filepath if os.path.isfile(task.filepath or "") else self.library.find_offline_file(vid)
            if path:
                self.library.set_local_file(vid, path)
        if vid and task.status == DONE and not getattr(task, "_announced", False):
            task._announced = True
            self.toast(f"Available offline  ·  {task.title}")
        elif task.status == DONE and not getattr(task, "_announced", False):
            task._announced = True
            self.toast(f"Downloaded  ·  {task.title}")
        elif task.status == FAILED and not getattr(task, "_announced", False):
            task._announced = True
            self.toast(f"Download failed  ·  {task.error}", 6000)
        elif task.status not in (DONE, FAILED):
            task._announced = False

    def reveal(self, path):
        reveal(path)

    # -------------------------------------------------------------- navigation
    def go_page(self, i):
        self.nav_buttons[i].setChecked(True)
        self.stack.setCurrentIndex(i)

    def play_entries(self, entries, title, row=0):
        """Play a list (e.g. a Library folder) on the Watch page."""
        self.go_page(0)
        self.watch.load_list([dict(e) for e in entries], title, row)

    def open_in_watch(self, url):
        self.go_page(0)
        self.watch.search.setText(url)
        self.watch.go()

    # -------------------------------------------------------------- library
    def make_offline(self, entry, quiet=False):
        vid = entry.get("id")
        if not vid:
            return
        lib = self.library
        if not lib.is_saved(vid):
            lib.save(entry)
        v = lib.get(vid)
        if v and v["offline"]:
            if not quiet:
                self.toast("This video is already available offline.")
            return
        found = lib.find_offline_file(vid)
        if found:
            lib.set_local_file(vid, found)
            return
        if any(t.option.get("library_vid") == vid and not t.finished for t in self.manager.tasks):
            return
        out = lib.offline_dir()
        try:
            os.makedirs(out, exist_ok=True)
        except OSError:
            self.toast("The offline folder isn't available. Choose another in Settings → Library.")
            return
        opt = offline_option(self.settings.offline_quality)
        opt["library_vid"] = vid
        self.manager.add(entry.get("url") or f"https://www.youtube.com/watch?v={vid}", entry.get("title") or vid,
                         opt, out, entry.get("thumb", ""))
        if not quiet:
            self.toast("Saving an offline copy  ·  progress is in Downloads", 3000)

    # -------------------------------------------------------------- account
    def is_signed_in(self):
        return bool(self.settings.cookies_browser and self.account_info.get("ok"))

    def open_account(self):
        SignInDialog(self).exec()

    def signed_in(self, browser, info):
        self.settings.set("cookies_browser", browser)
        if info.get("name"):
            self.settings.set("account_name", info["name"])
        self.account_info = dict(info, ok=True)
        self.account_checking = False
        engine.clear_cache()
        self.refresh_account_ui()
        self.toast(f"Signed in{(' as ' + info['name']) if info.get('name') else ''}. "
                   "Your playlists are in the Library.")

    def sign_out(self):
        self.settings.set("cookies_browser", "")
        self.settings.set("account_name", "")
        account.forget()
        engine.clear_cache()
        self.account_info = {"ok": False}
        self.account_checking = False
        self.refresh_account_ui()
        self.toast("Signed out. Your Library folders are still here.")

    def check_account(self, refresh=False):
        browser = self.settings.cookies_browser
        if not browser:
            return
        if refresh:
            account.mark_stale()     # re-read in the background check below
        self.account_checking = True
        self.account_chip.refresh()

        def done(info):
            self.account_checking = False
            if self.settings.cookies_browser != browser:
                return
            self.account_info = dict(info, ok=True)
            if info.get("name"):
                self.settings.set("account_name", info["name"])
            self.refresh_account_ui()

        def failed(e):
            self.account_checking = False
            if self.settings.cookies_browser != browser:
                return
            if isinstance(e, account.SignInError):
                self.account_info = {"ok": False}
            # network errors: keep the last known state
            self.refresh_account_ui()
        run_async(account.status, browser, self.settings, on_done=done, on_error=failed)

    def refresh_account_ui(self):
        self.account_chip.refresh()
        self.settings_page.refresh_account()
        self.library_page.signed_in_changed()

    def choose_dir(self):
        if self.settings.ask_every_download:
            d = QFileDialog.getExistingDirectory(self, "Save to…", self.settings.download_dir)
            return d or None
        d = self.settings.download_dir
        try:
            os.makedirs(d, exist_ok=True)
        except OSError:
            self.toast("The default download folder isn't available. Choose another in Downloads.")
            return None
        return d

    def open_download_dialog(self, entry, info, tab):
        dlg = DownloadDialog(self, self.settings, self.colors, entry, info, tab, self.thumbs)
        if dlg.exec() and dlg.result_option:
            if dlg.info and self.watch.entry is entry and not self.watch.info:
                self.watch.info = dlg.info
            out = self.choose_dir()
            if not out:
                return
            title = (dlg.info or {}).get("title") or entry["title"]
            self.manager.add(entry["url"], title, dlg.result_option, out, entry.get("thumb", ""))
            self.toast(f"Added to downloads  ·  {dlg.result_option.get('tag', '')}", 2500)

    def open_batch_dialog(self, entries):
        dlg = BatchDialog(self, self.settings, self.colors, len(entries))
        if dlg.exec() and dlg.result_option:
            out = self.choose_dir()
            if not out:
                return
            for e in entries:
                self.manager.add(e["url"], e["title"], dlg.result_option, out, e.get("thumb", ""))
            self.toast(f"Added {len(entries)} downloads", 2500)
            self.watch.model.set_all(False)
            self.watch.select_all.setChecked(False)

    # -------------------------------------------------------------- updates
    def after_start(self, boot):
        """Called once the window is up: confirm this set of components works,
        then check for updates in the background."""
        def healthy():
            try:
                engine.engine_status()      # yt-dlp imported & tools resolved
            except Exception:
                return False
            updater.mark_good()
            return True

        def started():
            if healthy():
                self.b_restart.setVisible(updater.restart_pending())
                QTimer.singleShot(1500, lambda: self.updates.check(manual=False))
        QTimer.singleShot(1000, started)
        QTimer.singleShot(300, self.check_account)
        run_async(self.library.relink_offline, on_done=lambda _r: self.library.changed.emit())
        if self.settings.last_seen_version != APP_VERSION:
            first = not self.settings.last_seen_version
            QTimer.singleShot(700, lambda: self._whats_new(first))
        # Quitting normally also proves this set of components works.
        QApplication.instance().aboutToQuit.connect(healthy)
        if boot.get("rolled_back"):
            QTimer.singleShot(800, lambda: self.toast(
                "A recent update didn't start correctly, so Monotone went back to the last working versions.", 8000))

    def _whats_new(self, first):
        self.settings.set("last_seen_version", APP_VERSION)
        WhatsNewDialog(self, first_run=first).exec()

    def _updates_finished(self, summary, manual):
        staged = summary.get("staged") or []
        if staged:
            names = ", ".join(f"{updater.BY_DIST[d].label} {v}" for d, v in staged)
            self.toast(f"Updated {names}. Restart Monotone to use the new versions.", 8000)
        elif summary.get("available") and not self.settings.auto_update_engine:
            n = len(summary["available"])
            self.toast(f"{n} update{'s' if n != 1 else ''} available. Settings → Components → Update all.", 7000)
        elif manual and summary.get("failed"):
            self.toast("Some components couldn't be updated. See Settings → Components.", 6000)
        elif manual and summary.get("errors"):
            self.toast("Couldn't reach the update server. Check your connection.", 5000)
        elif manual and not summary.get("busy"):
            self.toast("Everything is up to date." if not summary.get("available") else
                       "Updates found. Press Update all to install them.")
        self.settings_page.refresh_engine()

    def restart(self):
        if self.manager.active_count():
            box = QMessageBox(self)
            box.setWindowTitle("Restart Monotone?")
            box.setText("Downloads are still in progress.")
            box.setInformativeText("Restarting will cancel them.")
            box.setStandardButtons(QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Ok)
            box.button(QMessageBox.StandardButton.Ok).setText("Restart")
            if box.exec() != QMessageBox.StandardButton.Ok:
                return
            self.manager.cancel_all()
        spawn_new_instance()
        self._restarting = True
        self.close()
        QApplication.quit()

    # -------------------------------------------------------------- drag & drop
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasText():
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        text = md.urls()[0].toString() if md.hasUrls() else md.text()
        if text:
            self.open_in_watch(text.strip())

    def closeEvent(self, e):
        if self.manager.active_count() and not getattr(self, "_restarting", False):
            box = QMessageBox(self)
            box.setWindowTitle("Quit Monotone?")
            box.setText("Downloads are still in progress.")
            box.setInformativeText("Quitting will cancel them.")
            box.setStandardButtons(QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Ok)
            box.button(QMessageBox.StandardButton.Ok).setText("Quit")
            if box.exec() != QMessageBox.StandardButton.Ok:
                e.ignore()
                return
            self.manager.cancel_all()
        self.watch._remember_position()
        self.watch.player.exit_fullscreen()
        self.watch.player.stop()
        e.accept()
