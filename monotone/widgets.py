"""Shared UI building blocks."""
import traceback

from PySide6.QtCore import (QAbstractListModel, QEasingCurve, QModelIndex, QObject, QPropertyAnimation, QRect,
                            QRectF, QRunnable, QSize, Qt, QThreadPool, QTimer, QUrl, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (QGraphicsOpacityEffect, QHBoxLayout, QLabel, QStyle, QStyledItemDelegate, QWidget)

from . import theme


# ------------------------------------------------------------------ jobs
class _JobSignals(QObject):
    done = Signal(object)
    failed = Signal(object)


class _Job(QRunnable):
    def __init__(self, fn, args):
        super().__init__()
        self.fn, self.args = fn, args
        self.signals = _JobSignals()
        self.setAutoDelete(False)

    def run(self):
        try:
            res = self.fn(*self.args)
        except Exception as e:  # noqa
            e.__traceback_text__ = traceback.format_exc()
            self.signals.failed.emit(e)
        else:
            self.signals.done.emit(res)


_live = set()
_pool = QThreadPool()
_pool.setMaxThreadCount(8)


def run_async(fn, *args, on_done=None, on_error=None):
    job = _Job(fn, args)
    _live.add(job)

    def fin(_=None):
        _live.discard(job)

    if on_done:
        job.signals.done.connect(on_done)
    if on_error:
        job.signals.failed.connect(on_error)
    job.signals.done.connect(fin)
    job.signals.failed.connect(fin)
    _pool.start(job)
    return job


# ------------------------------------------------------------------ thumbnails
class ThumbLoader(QObject):
    loaded = Signal(str)

    def __init__(self):
        super().__init__()
        self.nam = QNetworkAccessManager(self)
        self.cache = {}
        self.pending = set()

    def get(self, url):
        if not url:
            return None
        pm = self.cache.get(url)
        if pm is None and url not in self.pending:
            self.pending.add(url)
            req = QNetworkRequest(QUrl(url))
            req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
            reply = self.nam.get(req)
            reply.finished.connect(lambda r=reply, u=url: self._done(r, u))
        return pm

    def _done(self, reply, url):
        self.pending.discard(url)
        pm = QPixmap()
        if pm.loadFromData(bytes(reply.readAll())):
            self.cache[url] = pm
            if len(self.cache) > 600:
                for k in list(self.cache)[:200]:
                    self.cache.pop(k, None)
            self.loaded.emit(url)
        reply.deleteLater()


def rounded(pm: QPixmap, w: int, h: int, radius: float, dpr: float = 2.0) -> QPixmap:
    out = QPixmap(int(w * dpr), int(h * dpr))
    out.fill(Qt.GlobalColor.transparent)
    out.setDevicePixelRatio(dpr)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, w, h), radius, radius)
    p.setClipPath(path)
    scaled = pm.scaled(int(w * dpr), int(h * dpr), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                       Qt.TransformationMode.SmoothTransformation)
    scaled.setDevicePixelRatio(dpr)
    sx = (scaled.width() / dpr - w) / 2
    sy = (scaled.height() / dpr - h) / 2
    p.drawPixmap(QRectF(-sx, -sy, scaled.width() / dpr, scaled.height() / dpr), scaled, QRectF(scaled.rect()))
    p.end()
    return out


# ------------------------------------------------------------------ toast
class Toast(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setFont(theme.base_font(12.5, QFont.Weight.Medium))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.addWidget(self.label)
        self.fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.fx)
        self.anim = QPropertyAnimation(self.fx, b"opacity", self)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.timer = QTimer(self, singleShot=True, timeout=self._fade_out)
        self.anim.finished.connect(self._anim_done)
        self.hide()

    def _anim_done(self):
        if self.fx.opacity() < 0.05:
            self.hide()

    def show_text(self, text, ms=4200):
        self.label.setText(text)
        width = min(388, self.label.fontMetrics().horizontalAdvance(text) + 4)
        self.label.setFixedWidth(width)
        self.label.setFixedHeight(self.label.heightForWidth(width))
        self.adjustSize()
        par = self.parentWidget()
        self.move(par.width() - self.width() - 24, par.height() - self.height() - 24)
        self.raise_()
        self.show()
        self.anim.stop()
        self.anim.setDuration(220)
        self.anim.setStartValue(self.fx.opacity() if self.isVisible() else 0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()
        self.timer.start(ms)

    def _fade_out(self):
        self.anim.stop()
        self.anim.setDuration(380)
        self.anim.setStartValue(1.0)
        self.anim.setEndValue(0.0)
        self.anim.start()


# ------------------------------------------------------------------ entry list
ROLE_ENTRY = Qt.ItemDataRole.UserRole + 1


class EntryModel(QAbstractListModel):
    def __init__(self):
        super().__init__()
        self.entries = []
        self.checked = set()
        self.current = -1

    def set_entries(self, entries):
        self.beginResetModel()
        self.entries = list(entries)
        self.checked = set()
        self.current = -1
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.entries)

    def data(self, idx, role=Qt.ItemDataRole.DisplayRole):
        if not idx.isValid():
            return None
        e = self.entries[idx.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return e["title"]
        if role == ROLE_ENTRY:
            return e
        if role == Qt.ItemDataRole.CheckStateRole:
            return Qt.CheckState.Checked if idx.row() in self.checked else Qt.CheckState.Unchecked
        return None

    def toggle(self, row):
        if row in self.checked:
            self.checked.discard(row)
        else:
            self.checked.add(row)
        i = self.index(row)
        self.dataChanged.emit(i, i)

    def set_all(self, on):
        self.checked = set(range(len(self.entries))) if on else set()
        if self.entries:
            self.dataChanged.emit(self.index(0), self.index(len(self.entries) - 1))

    def set_current(self, row):
        old = self.current
        self.current = row
        for r in (old, row):
            if 0 <= r < len(self.entries):
                i = self.index(r)
                self.dataChanged.emit(i, i)


def fmt_duration(sec):
    if not sec:
        return ""
    sec = int(sec)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_views(n):
    if not n:
        return ""
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= div:
            v = n / div
            return f"{v:.1f}".rstrip("0").rstrip(".") + f"{suf} views"
    return f"{n} views"


class EntryDelegate(QStyledItemDelegate):
    """Paints a playlist/search row: checkbox · thumbnail · title / meta."""
    TH_W, TH_H, H = 112, 63, 82
    CB = 18

    def __init__(self, thumbs: ThumbLoader, view):
        super().__init__(view)
        self.thumbs = thumbs
        self.view = view
        self.colors = theme.PALETTES["dark"]
        self.title_font = theme.base_font(12.5, QFont.Weight.Medium)
        self.meta_font = theme.base_font(11)
        self.dur_font = theme.base_font(9.5, QFont.Weight.DemiBold)
        self._rounded = {}
        self.show_checkbox = True
        thumbs.loaded.connect(lambda _u: view.viewport().update())

    def sizeHint(self, opt, idx):
        return QSize(opt.rect.width(), self.H)

    def checkbox_rect(self, rect: QRect) -> QRect:
        if not self.show_checkbox:
            return QRect(rect.left() - 2, rect.center().y(), 0, 0)
        return QRect(rect.left() + 10, rect.center().y() - self.CB // 2, self.CB, self.CB)

    def paint(self, p: QPainter, opt, idx):
        c = self.colors
        e = idx.data(ROLE_ENTRY)
        model = idx.model()
        r = opt.rect.adjusted(2, 3, -2, -3)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hovered = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        is_current = idx.row() == model.current
        if is_current:
            p.setBrush(QColor(c["select"]))
            p.setPen(QColor(c["border2"]))
            p.drawRoundedRect(QRectF(r), 12, 12)
        elif hovered:
            p.setBrush(QColor(c["hover"]))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(r), 12, 12)

        # checkbox
        cb = self.checkbox_rect(r)
        checked = idx.row() in model.checked
        if not self.show_checkbox:
            pass
        elif checked:
            p.setBrush(QColor(c["inv_bg"]))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(cb), 5, 5)
            p.drawPixmap(cb, theme.icon_pixmap("check", c["inv_text"], self.CB))
        else:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QColor(c["faint"]))
            p.drawRoundedRect(QRectF(cb).adjusted(0.75, 0.75, -0.75, -0.75), 5, 5)

        # thumbnail
        tr = QRect(cb.right() + 12, r.top() + (r.height() - self.TH_H) // 2, self.TH_W, self.TH_H)
        url = e.get("thumb")
        pm = self.thumbs.get(url)
        if pm is not None:
            key = (url, self.TH_W, self.TH_H)
            rp = self._rounded.get(key)
            if rp is None:
                rp = rounded(pm, self.TH_W, self.TH_H, 8)
                self._rounded[key] = rp
                if len(self._rounded) > 500:
                    self._rounded.clear()
            p.drawPixmap(tr.topLeft(), rp)
        else:
            p.setBrush(QColor(c["surface2"]))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(tr), 8, 8)
        dur = fmt_duration(e.get("duration"))
        if dur:
            p.setFont(self.dur_font)
            fm = QFontMetrics(self.dur_font)
            bw = fm.horizontalAdvance(dur) + 10
            br = QRectF(tr.right() - bw - 4, tr.bottom() - 18 - 4, bw, 18)
            p.setBrush(QColor(0, 0, 0, 200))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(br, 5, 5)
            p.setPen(QColor("#ffffff"))
            p.drawText(br, Qt.AlignmentFlag.AlignCenter, dur)
        if is_current:
            p.setBrush(QColor(0, 0, 0, 140))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(tr), 8, 8)
            p.drawPixmap(QRect(tr.center().x() - 11, tr.center().y() - 11, 22, 22),
                         theme.icon_pixmap("play", "#ffffff", 22))

        # text
        tx = tr.right() + 12
        tw = r.right() - tx - 10
        p.setFont(self.title_font)
        p.setPen(QColor(c["text"]))
        fm = QFontMetrics(self.title_font)
        title = e.get("title") or ""
        lines = self._wrap(title, fm, tw, 2)
        y = r.top() + 12
        for ln in lines:
            p.drawText(QRect(tx, y, tw, fm.height()), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, ln)
            y += fm.height() + 1
        p.setFont(self.meta_font)
        p.setPen(QColor(c["muted"]))
        meta = e.get("meta") or " · ".join(x for x in (e.get("channel"), fmt_views(e.get("views"))) if x)
        mfm = QFontMetrics(self.meta_font)
        mx, mw = tx, tw
        if e.get("offline"):
            ih = mfm.height()
            p.drawPixmap(QRect(mx, y + 3 + (mfm.height() - ih) // 2, ih, ih),
                         theme.icon_pixmap("offline", c["text"], ih))
            p.setPen(QColor(c["text"]))
            p.drawText(QRect(mx + ih + 4, y + 3, mw, mfm.height()), Qt.AlignmentFlag.AlignLeft, "Offline")
            adv = ih + 4 + mfm.horizontalAdvance("Offline  ·  ")
            mx, mw = mx + adv, mw - adv
            p.setPen(QColor(c["muted"]))
        p.drawText(QRect(mx, y + 3, mw, mfm.height()), Qt.AlignmentFlag.AlignLeft,
                   mfm.elidedText(meta, Qt.TextElideMode.ElideRight, mw))
        p.restore()

    @staticmethod
    def _wrap(text, fm, width, max_lines):
        words, lines, cur = text.split(), [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if fm.horizontalAdvance(t) <= width or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = w
                if len(lines) == max_lines - 1:
                    break
        rest = " ".join(words[sum(len(l.split()) for l in lines):])
        if rest:
            lines.append(fm.elidedText(rest, Qt.TextElideMode.ElideRight, width))
        return lines[:max_lines]

    def editorEvent(self, event, model, opt, idx):
        from PySide6.QtCore import QEvent
        if not self.show_checkbox:
            return super().editorEvent(event, model, opt, idx)
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            r = opt.rect.adjusted(2, 3, -2, -3)
            hit = self.checkbox_rect(r).adjusted(-8, -8, 8, 8)
            if hit.contains(event.position().toPoint()):
                model.toggle(idx.row())
                return True
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            r = opt.rect.adjusted(2, 3, -2, -3)
            if self.checkbox_rect(r).adjusted(-8, -8, 8, 8).contains(event.position().toPoint()):
                return True
        return super().editorEvent(event, model, opt, idx)
