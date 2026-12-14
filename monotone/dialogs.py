"""Download option pickers."""
import os

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (QButtonGroup, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QStackedWidget, QStyle, QStyledItemDelegate, QVBoxLayout)

from . import engine, theme
from .widgets import fmt_duration, rounded, run_async

ROLE_OPT = Qt.ItemDataRole.UserRole + 7


class OptionDelegate(QStyledItemDelegate):
    def __init__(self, parent, colors):
        super().__init__(parent)
        self.colors = colors
        self.f1 = theme.base_font(13, QFont.Weight.DemiBold)
        self.f2 = theme.base_font(11.5)

    def sizeHint(self, opt, idx):
        return QSize(opt.rect.width(), 46)

    def paint(self, p, opt, idx):
        c = self.colors
        o = idx.data(ROLE_OPT) or {}
        r = opt.rect.adjusted(0, 2, -4, -2)
        sel = bool(opt.state & QStyle.StateFlag.State_Selected)
        hov = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if sel:
            p.setBrush(QColor(c["inv_bg"]))
            p.setPen(Qt.PenStyle.NoPen)
        elif hov:
            p.setBrush(QColor(c["hover"]))
            p.setPen(QColor(c["border"]))
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QColor(c["border"]))
        p.drawRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        fg = c["inv_text"] if sel else c["text"]
        mu = c["inv_text"] if sel else c["muted"]
        p.setFont(self.f1)
        p.setPen(QColor(fg))
        p.drawText(r.adjusted(16, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   o.get("label", ""))
        p.setFont(self.f2)
        p.setPen(QColor(mu))
        fm = QFontMetrics(self.f2)
        txt = fm.elidedText(o.get("detail", ""), Qt.TextElideMode.ElideLeft, int(r.width() * 0.62))
        p.drawText(r.adjusted(0, 0, -16, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, txt)
        p.restore()


def _option_list(colors):
    lw = QListWidget()
    lw.setItemDelegate(OptionDelegate(lw, colors))
    lw.setMouseTracking(True)
    lw.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
    lw.setStyleSheet("QListWidget::item { border: none; padding: 0; margin: 0; }"
                     "QListWidget::item:selected { background: transparent; }")
    return lw


class _Base(QDialog):
    def __init__(self, parent, settings, colors):
        super().__init__(parent)
        self.settings = settings
        self.colors = colors
        self.result_option = None
        self.setModal(True)
        self.setMinimumSize(620, 560)

    def _footer(self, lay, ok_text="Download"):
        self.loc = QLabel()
        self.loc.setObjectName("Muted")
        self.loc.setWordWrap(True)
        self._update_loc()
        self.ok = QPushButton("  " + ok_text)
        self.ok.setObjectName("Primary")
        self.ok.setIcon(theme.icon("download", self.colors["inv_text"], 16))
        self.ok.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ok.setDefault(True)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addWidget(self.loc, 1)
        row.addSpacing(12)
        row.addWidget(cancel)
        row.addWidget(self.ok)
        lay.addSpacing(6)
        lay.addLayout(row)

    def _update_loc(self):
        if self.settings.ask_every_download:
            self.loc.setText("You'll choose where to save after clicking Download.")
        else:
            home = os.path.expanduser("~")
            d = self.settings.download_dir
            self.loc.setText(f"Saving to  {('~' + d[len(home):]) if d.startswith(home) else d}")


class DownloadDialog(_Base):
    """Pick an exact quality for a single video."""

    def __init__(self, parent, settings, colors, entry, info=None, tab="video", thumbs=None):
        super().__init__(parent, settings, colors)
        self.entry = entry
        self.info = info
        self.setWindowTitle("Download")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 24, 26, 22)
        lay.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(16)
        self.thumb = QLabel()
        self.thumb.setFixedSize(144, 81)
        self.thumb.setStyleSheet(f"background:{colors['surface2']}; border-radius: 8px;")
        head.addWidget(self.thumb)
        tcol = QVBoxLayout()
        tcol.setSpacing(4)
        title = QLabel(entry.get("title", ""))
        title.setFont(theme.base_font(16, QFont.Weight.DemiBold, display=True))
        title.setWordWrap(True)
        meta = QLabel(" · ".join(x for x in (entry.get("channel"), fmt_duration(entry.get("duration"))) if x))
        meta.setObjectName("Muted")
        tcol.addStretch(1)
        tcol.addWidget(title)
        tcol.addWidget(meta)
        tcol.addStretch(1)
        head.addLayout(tcol, 1)
        lay.addLayout(head)
        if thumbs is not None:
            self._thumbs = thumbs
            self._thumb_url = entry.get("thumb")
            thumbs.loaded.connect(self._thumb_loaded)
            self._thumb_loaded(self._thumb_url)

        seg = QHBoxLayout()
        seg.setSpacing(0)
        self.group = QButtonGroup(self)
        self.tabs = {}
        names = [("video", "Video"), ("audio", "Audio only"), ("thumbnail", "Thumbnail")]
        for i, (key, text) in enumerate(names):
            b = QPushButton(text)
            b.setObjectName("Seg")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            extra = "SegL" if i == 0 else "SegR" if i == len(names) - 1 else ""
            if extra:
                b.setProperty("class", extra)
                rad = "border-top-left-radius:9px;border-bottom-left-radius:9px;" if i == 0 else \
                      "border-top-right-radius:9px;border-bottom-right-radius:9px;"
                b.setStyleSheet(f"QPushButton#Seg {{ {rad} }}")
            if i > 0:
                b.setStyleSheet(b.styleSheet() + "QPushButton#Seg { margin-left: -1px; }")
            self.group.addButton(b, i)
            self.tabs[key] = b
            seg.addWidget(b)
        seg.addStretch(1)
        lay.addLayout(seg)

        self.pages = QStackedWidget()
        self.lists = {}
        for key, _ in names:
            lw = _option_list(colors)
            lw.itemDoubleClicked.connect(lambda _i: self._accept())
            self.lists[key] = lw
            self.pages.addWidget(lw)
        self.loading = QLabel("Fetching available qualities…")
        self.loading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.loading.setObjectName("Muted")
        self.pages.addWidget(self.loading)
        lay.addWidget(self.pages, 1)
        self._footer(lay)
        self.ok.clicked.connect(self._accept)

        self.group.idClicked.connect(self._switch)
        self._tab = tab
        self.tabs[tab].setChecked(True)
        if info:
            self._fill(info)
        else:
            self.pages.setCurrentWidget(self.loading)
            self.ok.setEnabled(False)
            run_async(engine.get_info, entry["url"], settings, on_done=self._fill, on_error=self._fail)

    def _thumb_loaded(self, url):
        if url != self._thumb_url:
            return
        pm = self._thumbs.cache.get(url)
        if pm is not None:
            self.thumb.setPixmap(rounded(pm, 144, 81, 8))

    def _fail(self, e):
        self.loading.setText(engine.friendly_error(e))

    def _fill(self, info):
        self.info = info
        data = {"video": engine.video_options(info), "audio": engine.audio_options(info),
                "thumbnail": engine.thumbnail_options(info)}
        for key, rows in data.items():
            lw = self.lists[key]
            lw.clear()
            for o in rows:
                it = QListWidgetItem(o["label"])
                it.setData(ROLE_OPT, o)
                lw.addItem(it)
            if rows:
                lw.setCurrentRow(0)
        if not data["video"]:
            self.tabs["video"].setEnabled(False)
            if self._tab == "video":
                self._tab = "audio"
                self.tabs["audio"].setChecked(True)
        self.ok.setEnabled(True)
        self._switch(["video", "audio", "thumbnail"].index(self._tab))

    def _switch(self, i):
        self._tab = ["video", "audio", "thumbnail"][i]
        if self.info:
            self.pages.setCurrentWidget(self.lists[self._tab])

    def _accept(self):
        if not self.info:
            return
        it = self.lists[self._tab].currentItem()
        if not it:
            return
        self.result_option = it.data(ROLE_OPT)
        self.accept()


class BatchDialog(_Base):
    """Choose one preset for many videos."""

    def __init__(self, parent, settings, colors, count):
        super().__init__(parent, settings, colors)
        self.setWindowTitle("Download selected")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 24, 26, 22)
        lay.setSpacing(12)
        t = QLabel(f"Download {count} video{'s' if count != 1 else ''}")
        t.setFont(theme.base_font(18, QFont.Weight.DemiBold, display=True))
        sub = QLabel("Choose a quality. If a video doesn't have it, the closest lower quality is used.")
        sub.setObjectName("Muted")
        sub.setWordWrap(True)
        lay.addWidget(t)
        lay.addWidget(sub)
        self.list = _option_list(colors)
        for o in engine.BATCH_PRESETS:
            o = dict(o)
            o.setdefault("detail", {"video": "Video + audio", "audio": "Audio only",
                                    "thumbnail": "Image"}[o["kind"]])
            it = QListWidgetItem(o["label"])
            it.setData(ROLE_OPT, o)
            self.list.addItem(it)
        self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _i: self._accept())
        lay.addWidget(self.list, 1)
        self._footer(lay, f"Download {count}")
        self.ok.clicked.connect(self._accept)

    def _accept(self):
        it = self.list.currentItem()
        if it:
            self.result_option = it.data(ROLE_OPT)
            self.accept()
