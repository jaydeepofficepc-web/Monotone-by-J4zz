"""Library page (saved folders + YouTube account), sign-in, About and What's new."""
import subprocess
import sys

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QFontMetrics, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListView,
                               QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton, QScrollArea,
                               QStackedWidget, QStyle, QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

from . import APP_AUTHOR, APP_VERSION, account, engine, theme
from .changelog import CHANGELOG
from .library import SAVED
from .widgets import EntryDelegate, EntryModel, fmt_duration, run_async


def _label(text="", obj=None, font=None, wrap=False):
    lab = QLabel(text)
    if obj:
        lab.setObjectName(obj)
    if font:
        lab.setFont(font)
    lab.setWordWrap(wrap)
    return lab


def ask_text(parent, title, label, text=""):
    dlg = QInputDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    dlg.setTextValue(text)
    dlg.setOkButtonText("Save")
    dlg.resize(380, dlg.sizeHint().height())
    if dlg.exec():
        return dlg.textValue().strip()
    return None


def new_folder(parent, library, toast):
    """Ask for a name and create a folder. Returns its id or None."""
    while True:
        name = ask_text(parent, "New folder", "Folder name:")
        if name is None:
            return None
        try:
            return library.create_folder(name)
        except ValueError as e:
            toast(str(e))


# ====================================================================== save menu
def build_save_menu(win, entry, parent=None):
    """Checkable list of folders + New folder… + offline copy."""
    lib = win.library
    menu = QMenu(parent)
    vid = entry.get("id")
    inside = lib.folders_of(vid) if vid else set()
    title = QAction("Save to folder", menu)
    title.setEnabled(False)
    menu.addAction(title)
    for f in lib.folders():
        a = QAction(f["name"], menu)
        a.setCheckable(True)
        a.setChecked(f["id"] in inside)
        a.toggled.connect(lambda on, fid=f["id"], name=f["name"]: _toggle_folder(win, entry, fid, name, on))
        menu.addAction(a)
    menu.addSeparator()
    a_new = menu.addAction("New folder…")
    a_new.triggered.connect(lambda: _save_new(win, entry))
    menu.addSeparator()
    v = lib.get(vid) if vid else None
    if v and v["offline"]:
        a_off = menu.addAction("Remove offline copy")
        a_off.triggered.connect(lambda: (lib.remove_offline(vid), win.toast("Offline copy removed.")))
    else:
        a_off = menu.addAction("Keep offline copy")
        a_off.setToolTip("Saves the video in this Mac's library folder so it plays without internet.")
        a_off.triggered.connect(lambda: win.make_offline(entry))
    return menu


def _toggle_folder(win, entry, fid, name, on):
    try:
        if on:
            win.library.save(entry, fid)
            win.toast(f"Saved to {name}", 2200)
        else:
            win.library.remove(entry["id"], fid)
            win.toast(f"Removed from {name}", 2200)
    except ValueError as e:
        win.toast(str(e))


def _save_new(win, entry):
    fid = new_folder(win, win.library, win.toast)
    if fid:
        win.library.save(entry, fid)
        win.toast(f"Saved to {win.library.folder_name(fid)}", 2200)


# ====================================================================== avatar
def avatar_pixmap(size, name, colors, photo: QPixmap = None):
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(dpr)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addEllipse(QRectF(0, 0, size, size))
    p.setClipPath(path)
    if photo is not None and not photo.isNull():
        sc = photo.scaled(size * dpr, size * dpr, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                          Qt.TransformationMode.SmoothTransformation)
        sc.setDevicePixelRatio(dpr)
        p.drawPixmap(0, 0, sc)
        # keep it monochrome
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Saturation)
        p.fillRect(QRectF(0, 0, size, size), QColor(0, 0, 0))
    else:
        p.fillRect(QRectF(0, 0, size, size), QColor(colors["inv_bg"]))
        p.setPen(QColor(colors["inv_text"]))
        f = theme.base_font(size * 0.34, QFont.Weight.DemiBold)
        p.setFont(f)
        letter = (name or "?").strip()[:1].upper() or "?"
        if not name:
            p.drawPixmap(QRect(int(size * 0.2), int(size * 0.2), int(size * 0.6), int(size * 0.6)),
                         theme.icon_pixmap("user", colors["inv_text"], int(size * 0.6)))
        else:
            p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, letter)
    p.end()
    return pm


# ====================================================================== account chip
class AccountChip(QPushButton):
    """Sidebar button showing who is signed in."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("Nav")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(52)
        self._photo = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(10)
        self.pic = QLabel()
        self.pic.setFixedSize(30, 30)
        self.pic.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.name = _label("", font=theme.base_font(12.5, QFont.Weight.DemiBold))
        self.sub = _label("", "Muted", theme.base_font(10.5))
        for w in (self.name, self.sub):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        col.addWidget(self.name)
        col.addWidget(self.sub)
        lay.addWidget(self.pic)
        lay.addLayout(col, 1)
        self.clicked.connect(win.open_account)
        win.thumbs.loaded.connect(self._photo_loaded)

    def _photo_loaded(self, url):
        if url and url == self.win.account_info.get("avatar"):
            self.refresh()

    def refresh(self):
        c = self.win.colors
        info = self.win.account_info
        browser = self.win.settings.cookies_browser
        photo = self.win.thumbs.get(info.get("avatar")) if info.get("avatar") else None
        if browser and info.get("ok"):
            nm = info.get("name") or self.win.settings.account_name or "Signed in"
            self.name.setText(QFontMetrics(self.name.font()).elidedText(nm, Qt.TextElideMode.ElideRight, 128))
            self.sub.setText(f"YouTube · {account.SHORT.get(browser, browser)}")
            self.pic.setPixmap(avatar_pixmap(30, nm, c, photo))
            self.setToolTip("Signed in through your browser. Click to manage.")
        elif browser:
            self.name.setText(self.win.settings.account_name or "YouTube")
            self.sub.setText("Checking sign-in…" if self.win.account_checking else "Not signed in · Fix")
            self.pic.setPixmap(avatar_pixmap(30, "", c))
            self.setToolTip("Click to reconnect your YouTube sign-in.")
        else:
            self.name.setText("Sign in")
            self.sub.setText("with YouTube")
            self.pic.setPixmap(avatar_pixmap(30, "", c))
            self.setToolTip("Sign in through your browser to see your playlists.")


# ====================================================================== sign-in dialog
class SignInDialog(QDialog):
    """Signing in always happens in the user's own browser; Monotone only reads
    the YouTube session from it (never the password)."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Sign in with YouTube")
        self.setModal(True)
        self.browser = win.settings.cookies_browser or ""
        lay = QVBoxLayout(self)
        # Size the dialog from its contents (wrapped text included) so nothing is squeezed.
        from PySide6.QtWidgets import QLayout
        lay.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        lay.setContentsMargins(30, 28, 30, 24)
        lay.setSpacing(12)
        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(theme.logo_pixmap(44, win.colors["text"], plate=False))
        head.addWidget(logo)
        head.addSpacing(8)
        tl = QVBoxLayout()
        tl.setSpacing(2)
        self.h = _label("", font=theme.base_font(19, QFont.Weight.DemiBold, display=True))
        self.hsub = _label("", "Muted", wrap=True)
        self.hsub.setFixedWidth(400)
        tl.addWidget(self.h)
        tl.addWidget(self.hsub)
        head.addLayout(tl, 1)
        lay.addLayout(head)
        lay.addSpacing(6)
        # ---- page 1: signed out
        p1 = QWidget()
        l1 = QVBoxLayout(p1)
        l1.setContentsMargins(0, 0, 0, 0)
        l1.setSpacing(10)
        l1.addWidget(_label("1   Choose the browser you use for YouTube", font=theme.base_font(13, QFont.Weight.DemiBold)))
        from PySide6.QtWidgets import QButtonGroup, QGridLayout
        grid = QGridLayout()
        grid.setSpacing(8)
        self.browsers = QButtonGroup(self)
        self.browsers.setExclusive(True)
        found = account.installed_browsers()
        for i, (b, label) in enumerate(found):
            btn = QPushButton(label)
            btn.setObjectName("Choice")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setProperty("browser", b)
            btn.setMinimumHeight(38)
            self.browsers.addButton(btn)
            grid.addWidget(btn, i // 2, i % 2)
            if b == self.browser:
                btn.setChecked(True)
        if self.browsers.checkedButton() is None and self.browsers.buttons():
            self.browsers.buttons()[0].setChecked(True)
        l1.addLayout(grid)
        l1.addSpacing(4)
        l1.addWidget(_label("2   Make sure you're signed in to YouTube there", font=theme.base_font(13, QFont.Weight.DemiBold)))
        self.b_open = QPushButton("Open YouTube sign-in in this browser")
        self.b_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_open.clicked.connect(self._open_browser)
        r = QHBoxLayout()
        r.addWidget(self.b_open)
        r.addStretch(1)
        l1.addLayout(r)
        l1.addSpacing(4)
        l1.addWidget(_label("3   Connect", font=theme.base_font(13, QFont.Weight.DemiBold)))
        self.note = _label("", "Muted", wrap=True)
        l1.addWidget(self.note)
        self.p1 = p1
        p1.setFixedWidth(470)
        lay.addWidget(p1)

        # ---- page 2: signed in
        p2 = QWidget()
        l2 = QVBoxLayout(p2)
        l2.setContentsMargins(0, 0, 0, 0)
        l2.setSpacing(12)
        card = QFrame()
        card.setObjectName("Card")
        cl = QHBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(14)
        self.pic = QLabel()
        self.pic.setFixedSize(48, 48)
        cl.addWidget(self.pic)
        cc = QVBoxLayout()
        cc.setSpacing(2)
        self.who = _label("", font=theme.base_font(15, QFont.Weight.DemiBold))
        self.who_sub = _label("", "Muted")
        cc.addWidget(self.who)
        cc.addWidget(self.who_sub)
        cl.addLayout(cc, 1)
        l2.addWidget(card)
        l2.addWidget(_label("Monotone stays signed in as long as you're signed in to YouTube in this browser. "
                            "It re-reads the sign-in every 30 minutes, so signing out there signs you out here too.",
                            "Muted", wrap=True))
        self.p2 = p2
        p2.setFixedWidth(470)
        lay.addWidget(p2)

        self.error = _label("", wrap=True)
        self.error.setFixedWidth(470)
        self.error.setStyleSheet("padding: 10px 12px; border-radius: 10px;")
        self.error.hide()
        lay.addWidget(self.error)
        lay.addSpacing(6)
        foot = QHBoxLayout()
        self.b_signout = QPushButton("Sign out")
        self.b_signout.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_signout.clicked.connect(self._sign_out)
        self.b_switch = QPushButton("Use another browser")
        self.b_switch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_switch.clicked.connect(lambda: self._show(False))
        foot.addWidget(self.b_signout)
        foot.addWidget(self.b_switch)
        foot.addStretch(1)
        self.b_close = QPushButton("Close")
        self.b_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_close.clicked.connect(self.reject)
        self.b_connect = QPushButton("Connect")
        self.b_connect.setObjectName("Primary")
        self.b_connect.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_connect.setDefault(True)
        self.b_connect.clicked.connect(self._connect)
        foot.addWidget(self.b_close)
        foot.addWidget(self.b_connect)
        lay.addLayout(foot)
        self.browsers.buttonClicked.connect(lambda *_: self._update_note())
        self._show(bool(win.settings.cookies_browser and win.account_info.get("ok")))

    def _current_browser(self):
        b = self.browsers.checkedButton()
        return b.property("browser") if b else ""

    def _update_note(self):
        b = self._current_browser()
        if b == "safari":
            t = ("Safari keeps its data private, so macOS will ask you to give Monotone Full Disk Access "
                 "(System Settings → Privacy & Security). Chrome, Firefox, Brave and Edge don't need this.")
        elif b in ("chrome", "brave", "edge", "chromium", "opera", "vivaldi"):
            t = ("macOS may ask whether Monotone can use the browser's “Safe Storage” key. "
                 "Choose “Always Allow” so it doesn't ask again.")
        else:
            t = "Monotone reads only the YouTube sign-in from it."
        self.note.setText(t + " Your password never passes through Monotone.")

    def _show(self, signed_in):
        c = self.win.colors
        self.p1.setVisible(not signed_in)
        self.p2.setVisible(signed_in)
        self.b_signout.setVisible(signed_in)
        self.b_switch.setVisible(signed_in)
        self.b_connect.setVisible(not signed_in)
        self.b_close.setText("Done" if signed_in else "Cancel")
        if signed_in:
            info = self.win.account_info
            nm = info.get("name") or self.win.settings.account_name or "Signed in"
            self.h.setText("You're signed in")
            self.hsub.setText("Your YouTube playlists are in the Library.")
            self.who.setText(nm)
            br = account.LABELS.get(self.win.settings.cookies_browser, self.win.settings.cookies_browser)
            self.who_sub.setText(" · ".join(x for x in (info.get("handle"), f"through {br}" if br else "") if x))
            photo = self.win.thumbs.get(info.get("avatar")) if info.get("avatar") else None
            self.pic.setPixmap(avatar_pixmap(48, nm, c, photo))
        else:
            self.h.setText("Sign in with YouTube")
            self.hsub.setText("Monotone uses the YouTube sign-in from your browser, so you never type "
                              "your password here.")
            self._update_note()
        self.error.hide()
        self.adjustSize()

    def _open_browser(self):
        b = self._current_browser()
        url = "https://accounts.google.com/ServiceLogin?service=youtube&continue=https://www.youtube.com/"
        app = {"chrome": "Google Chrome", "safari": "Safari", "firefox": "Firefox", "brave": "Brave Browser",
               "edge": "Microsoft Edge", "chromium": "Chromium", "opera": "Opera", "vivaldi": "Vivaldi"}.get(b)
        if sys.platform == "darwin" and app:
            try:
                subprocess.Popen(["open", "-a", app, url])
                return
            except Exception:
                pass
        QDesktopServices.openUrl(QUrl(url))

    def _set_error(self, text):
        c = self.win.colors
        self.error.setStyleSheet(f"padding: 10px 12px; border-radius: 10px; background:{c['surface']};"
                                 f"border: 1px solid {c['border2']}; color:{c['text']};")
        self.error.setText(text)
        self.error.show()
        self.adjustSize()

    def _connect(self):
        b = self._current_browser()
        if not b:
            return
        self.b_connect.setEnabled(False)
        self.b_connect.setText("Connecting…")
        self.error.hide()
        run_async(account.connect, b, self.win.settings, on_done=lambda info: self._connected(b, info),
                  on_error=self._failed)

    def _connected(self, browser, info):
        self.b_connect.setEnabled(True)
        self.b_connect.setText("Connect")
        self.win.signed_in(browser, info)
        self._show(True)

    def _failed(self, e):
        self.b_connect.setEnabled(True)
        self.b_connect.setText("Try again")
        msg = str(e) if isinstance(e, account.SignInError) else engine.friendly_error(e)
        self._set_error(msg)

    def _sign_out(self):
        self.win.sign_out()
        self._show(False)


# ====================================================================== folder list
ROLE_KIND = Qt.ItemDataRole.UserRole + 1
ROLE_KEY = Qt.ItemDataRole.UserRole + 2
ROLE_COUNT = Qt.ItemDataRole.UserRole + 3
ROLE_ICON = Qt.ItemDataRole.UserRole + 4


class SourceDelegate(QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view)
        self.colors = theme.PALETTES["dark"]
        self.f = theme.base_font(13)
        self.fh = theme.base_font(10.5, QFont.Weight.DemiBold)
        self.fc = theme.base_font(11)

    def sizeHint(self, opt, idx):
        return QSize(opt.rect.width(), 34 if idx.data(ROLE_KIND) == "header" else 38)

    def paint(self, p, opt, idx):
        c = self.colors
        kind = idx.data(ROLE_KIND)
        r = opt.rect
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if kind == "header":
            p.setFont(self.fh)
            p.setPen(QColor(c["muted"]))
            p.drawText(r.adjusted(12, 8, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       idx.data(Qt.ItemDataRole.DisplayRole).upper())
            p.restore()
            return
        sel = bool(opt.state & QStyle.StateFlag.State_Selected)
        hov = bool(opt.state & QStyle.StateFlag.State_MouseOver)
        rr = QRectF(r.adjusted(2, 2, -2, -2))
        if sel:
            p.setBrush(QColor(c["inv_bg"]))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(rr, 9, 9)
        elif hov:
            p.setBrush(QColor(c["hover"]))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(rr, 9, 9)
        fg = c["inv_text"] if sel else c["text"]
        mu = c["inv_text"] if sel else c["muted"]
        icon_name = idx.data(ROLE_ICON) or "folder"
        p.drawPixmap(QRect(r.left() + 12, r.center().y() - 8, 16, 16), theme.icon_pixmap(icon_name, fg, 16))
        p.setFont(self.fc)
        cnt = idx.data(ROLE_COUNT)
        cnt_s = "" if cnt is None else str(cnt)
        cw = QFontMetrics(self.fc).horizontalAdvance(cnt_s) + 12 if cnt_s else 0
        p.setPen(QColor(mu))
        p.drawText(r.adjusted(0, 0, -12, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, cnt_s)
        p.setFont(self.f)
        p.setPen(QColor(fg))
        fm = QFontMetrics(self.f)
        tr = r.adjusted(38, 0, -12 - cw, 0)
        p.drawText(tr, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(idx.data(Qt.ItemDataRole.DisplayRole), Qt.TextElideMode.ElideRight, tr.width()))
        p.restore()


# ====================================================================== library page
class LibraryPage(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.lib = win.library
        self.setObjectName("Page")
        self.source = ("folder", SAVED)
        self._token = 0
        self._feed_cache = {}

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --------------------------------------------- left: sources
        side = QWidget()
        side.setFixedWidth(250)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(22, 30, 10, 20)
        sl.setSpacing(8)
        hl = QHBoxLayout()
        hl.addWidget(_label("Library", "H1", theme.base_font(26, QFont.Weight.DemiBold, display=True)), 1)
        self.b_new = QToolButton()
        self.b_new.setObjectName("Ghost")
        self.b_new.setToolTip("New folder")
        self.b_new.setIconSize(QSize(18, 18))
        self.b_new.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_new.clicked.connect(self._new_folder)
        hl.addWidget(self.b_new)
        sl.addLayout(hl)
        sl.addSpacing(8)
        self.sources = QListWidget()
        self.src_delegate = SourceDelegate(self.sources)
        self.sources.setItemDelegate(self.src_delegate)
        self.sources.setMouseTracking(True)
        self.sources.setStyleSheet("QListWidget::item { border: none; padding: 0; margin: 0; }"
                                   "QListWidget::item:selected, QListWidget::item:hover { background: transparent; }")
        self.sources.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.sources.customContextMenuRequested.connect(self._source_menu)
        self.sources.currentItemChanged.connect(self._source_changed)
        self.sources.itemDoubleClicked.connect(self._source_double)
        sl.addWidget(self.sources, 1)
        self.signin_card = QFrame()
        self.signin_card.setObjectName("Card")
        sc = QVBoxLayout(self.signin_card)
        sc.setContentsMargins(14, 12, 14, 14)
        sc.setSpacing(8)
        sc.addWidget(_label("See your YouTube playlists, liked videos and Watch later here.", "Muted", wrap=True))
        b = QPushButton("Sign in")
        b.setObjectName("Primary")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(win.open_account)
        sc.addWidget(b)
        sl.addWidget(self.signin_card)
        root.addWidget(side)
        div = QFrame()
        div.setObjectName("Divider")
        div.setFixedWidth(1)
        div.setStyleSheet("")
        self.vdiv = div
        root.addWidget(div)

        # --------------------------------------------- right: contents
        main = QWidget()
        ml = QVBoxLayout(main)
        ml.setContentsMargins(30, 30, 32, 22)
        ml.setSpacing(12)
        top = QHBoxLayout()
        tcol = QVBoxLayout()
        tcol.setSpacing(2)
        self.h = _label("", "H1", theme.base_font(22, QFont.Weight.DemiBold, display=True))
        self.hsub = _label("", "Muted")
        tcol.addWidget(self.h)
        tcol.addWidget(self.hsub)
        top.addLayout(tcol, 1)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filter")
        self.filter.setClearButtonEnabled(True)
        self.filter.setFixedWidth(200)
        self.filter.textChanged.connect(self._apply_filter)
        top.addWidget(self.filter)
        self.b_play = QPushButton("  Play all")
        self.b_play.setObjectName("Primary")
        self.b_more = QToolButton()
        self.b_more.setObjectName("Ghost")
        self.b_more.setIconSize(QSize(18, 18))
        self.b_more.setToolTip("More")
        self.b_refresh = QPushButton("  Refresh")
        for w in (self.b_play, self.b_refresh, self.b_more):
            w.setCursor(Qt.CursorShape.PointingHandCursor)
            top.addWidget(w)
        self.b_play.clicked.connect(lambda: self._play(0))
        self.b_refresh.clicked.connect(lambda: self._load(force=True))
        self.b_more.clicked.connect(self._folder_more)
        ml.addLayout(top)

        sel = QHBoxLayout()
        from PySide6.QtWidgets import QCheckBox
        self.select_all = QCheckBox("Select all")
        self.select_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.b_offline_sel = QPushButton("Keep offline")
        self.b_remove_sel = QPushButton("Remove")
        self.b_dl_sel = QPushButton("Download")
        for w in (self.b_offline_sel, self.b_remove_sel, self.b_dl_sel):
            w.setCursor(Qt.CursorShape.PointingHandCursor)
        sel.addWidget(self.select_all)
        sel.addStretch(1)
        sel.addWidget(self.b_offline_sel)
        sel.addWidget(self.b_remove_sel)
        sel.addWidget(self.b_dl_sel)
        ml.addLayout(sel)
        self.select_all.toggled.connect(lambda v: self.model.set_all(v))
        self.b_offline_sel.clicked.connect(self._offline_selected)
        self.b_remove_sel.clicked.connect(self._remove_selected)
        self.b_dl_sel.clicked.connect(lambda: win.open_batch_dialog(self._selected()))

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
        self.view.customContextMenuRequested.connect(self._item_menu)
        self.view.clicked.connect(lambda i: self._activate(i.row()))
        self.model.dataChanged.connect(self._sel_changed)
        self.model.modelReset.connect(self._sel_changed)
        self.empty = _label("", "Faint", theme.base_font(14), wrap=True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.view)
        ml.addWidget(self.stack, 1)
        root.addWidget(main, 1)

        self._all = []
        self.lib.changed.connect(self._lib_changed)
        self.rebuild_sources()

    # ------------------------------------------------------------ sources
    def rebuild_sources(self):
        cur = self.source
        self.sources.blockSignals(True)
        self.sources.clear()

        def header(text):
            it = QListWidgetItem(text)
            it.setData(ROLE_KIND, "header")
            it.setFlags(Qt.ItemFlag.NoItemFlags)
            self.sources.addItem(it)

        def item(text, kind, key, icon, count=None):
            it = QListWidgetItem(text)
            it.setData(ROLE_KIND, kind)
            it.setData(ROLE_KEY, key)
            it.setData(ROLE_ICON, icon)
            it.setData(ROLE_COUNT, count)
            self.sources.addItem(it)
            if (kind, key) == cur:
                self.sources.setCurrentItem(it)
            return it

        header("Folders")
        for f in self.lib.folders():
            item(f["name"], "folder", f["id"], "bookmark" if f["id"] == SAVED else "folder", f["count"])
        signed = self.win.is_signed_in()
        if signed:
            header("YouTube")
            icons = {"liked": "heart", "later": "clock", "history": "history", "subs": "subs"}
            for title, url, key in account.FEEDS:
                item(title, "feed", key, icons[key])
            item("Your playlists", "playlists", "playlists", "playlist")
        self.signin_card.setVisible(not signed)
        if self.sources.currentItem() is None:
            for i in range(self.sources.count()):
                if self.sources.item(i).data(ROLE_KIND) == "folder":
                    self.sources.setCurrentRow(i)
                    break
        self.sources.blockSignals(False)
        it = self.sources.currentItem()
        if it and (it.data(ROLE_KIND), it.data(ROLE_KEY)) != cur:
            self._source_changed(it, None)

    def _source_changed(self, it, _prev):
        if it is None or it.data(ROLE_KIND) == "header":
            return
        self.source = (it.data(ROLE_KIND), it.data(ROLE_KEY))
        self.filter.clear()
        self._load()

    def _source_double(self, it):
        if it.data(ROLE_KIND) == "folder" and it.data(ROLE_KEY) != SAVED:
            self._rename(it.data(ROLE_KEY))

    def _source_menu(self, pos):
        it = self.sources.itemAt(pos)
        if not it or it.data(ROLE_KIND) != "folder":
            menu = QMenu(self)
            menu.addAction("New folder…", self._new_folder)
            menu.exec(self.sources.mapToGlobal(pos))
            return
        fid = it.data(ROLE_KEY)
        menu = QMenu(self)
        menu.addAction("Play all", lambda: (self.sources.setCurrentItem(it), self._play(0)))
        menu.addAction("Keep all offline", lambda: self._offline_folder(fid))
        menu.addSeparator()
        a = menu.addAction("Rename…", lambda: self._rename(fid))
        b = menu.addAction("Delete folder…", lambda: self._delete(fid))
        a.setEnabled(fid != SAVED)
        b.setEnabled(fid != SAVED)
        menu.addSeparator()
        menu.addAction("New folder…", self._new_folder)
        menu.exec(self.sources.mapToGlobal(pos))

    def _new_folder(self):
        fid = new_folder(self, self.lib, self.win.toast)
        if fid:
            self.source = ("folder", fid)
            self.rebuild_sources()

    def _rename(self, fid):
        name = ask_text(self, "Rename folder", "Folder name:", self.lib.folder_name(fid))
        if name is None:
            return
        try:
            self.lib.rename_folder(fid, name)
        except ValueError as e:
            self.win.toast(str(e))

    def _delete(self, fid):
        name = self.lib.folder_name(fid)
        box = QMessageBox(self)
        box.setWindowTitle("Delete folder?")
        box.setText(f"Delete “{name}”?")
        box.setInformativeText("Videos that aren't saved in another folder are removed from the Library, "
                               "including their offline copies.")
        box.setStandardButtons(QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Ok)
        box.button(QMessageBox.StandardButton.Ok).setText("Delete")
        if box.exec() == QMessageBox.StandardButton.Ok:
            if self.source == ("folder", fid):
                self.source = ("folder", SAVED)
            self.lib.delete_folder(fid)

    def _folder_more(self):
        kind, key = self.source
        menu = QMenu(self)
        if kind == "folder":
            menu.addAction("Keep all offline", lambda: self._offline_folder(key))
            if key != SAVED:
                menu.addAction("Rename folder…", lambda: self._rename(key))
                menu.addAction("Delete folder…", lambda: self._delete(key))
            menu.addSeparator()
            menu.addAction("New folder…", self._new_folder)
            menu.addAction("Show offline copies in Finder", lambda: self.win.reveal(self.lib.offline_dir()))
        else:
            menu.addAction("Open on YouTube", lambda: QDesktopServices.openUrl(QUrl(self._feed_url())))
            menu.addAction("Save all to a folder…", self._save_all_to_folder)
        menu.exec(self.b_more.mapToGlobal(QPoint(0, self.b_more.height() + 4)))

    def _feed_url(self):
        kind, key = self.source
        if kind == "playlists":
            return "https://www.youtube.com/feed/playlists"
        return next((u for _t, u, k in account.FEEDS if k == key), "https://www.youtube.com/")

    def _lib_changed(self):
        # update counts / names, and the list if a folder is shown
        self.rebuild_sources()
        if self.source[0] == "folder":
            self._load()

    # ------------------------------------------------------------ contents
    def _load(self, force=False):
        kind, key = self.source
        self._token += 1
        tok = self._token
        self.select_all.blockSignals(True)
        self.select_all.setChecked(False)
        self.select_all.blockSignals(False)
        self.delegate.show_checkbox = kind != "playlists"
        is_folder = kind == "folder"
        self.b_refresh.setVisible(not is_folder)
        self.b_remove_sel.setVisible(is_folder)
        if is_folder:
            name = self.lib.folder_name(key)
            self.h.setText(name)
            entries = self.lib.videos(key)
            self._show(entries, "This folder is empty.\nUse Save under any video to add it here.")
            return
        title = "Your playlists" if kind == "playlists" else next(t for t, _u, k in account.FEEDS if k == key)
        self.h.setText(title)
        cached = self._feed_cache.get(self.source)
        if cached is not None and not force:
            self._show(cached, "Nothing here yet.")
            return
        self.hsub.setText("Loading…")
        self.model.set_entries([])
        self.empty.setText("Loading from YouTube…")
        self.stack.setCurrentWidget(self.empty)
        if kind == "playlists":
            run_async(account.my_playlists, self.win.settings,
                      on_done=lambda r: self._feed_done(tok, [self._playlist_entry(p) for p in r]),
                      on_error=lambda e: self._feed_failed(tok, e))
        else:
            run_async(engine.resolve, self._feed_url(), self.win.settings,
                      on_done=lambda r: self._feed_done(tok, r.get("entries") or []),
                      on_error=lambda e: self._feed_failed(tok, e))

    @staticmethod
    def _playlist_entry(p):
        n = p.get("count")
        return {"id": "", "title": p["title"], "url": p["url"], "thumb": p.get("thumb") or "",
                "meta": f"{n} video{'s' if n != 1 else ''}" if n is not None else "Playlist", "playlist": True}

    def _feed_done(self, tok, entries):
        if tok != self._token:
            return
        self._feed_cache[self.source] = entries
        self._show(entries, "Nothing here yet.")

    def _feed_failed(self, tok, e):
        if tok != self._token:
            return
        msg = str(e) if isinstance(e, account.SignInError) else engine.friendly_error(e)
        self.hsub.setText("")
        self.empty.setText(f"Couldn't load this from YouTube.\n{msg}")
        self.stack.setCurrentWidget(self.empty)

    def _show(self, entries, empty_text):
        # mark offline copies for YouTube lists too
        for e in entries:
            if e.get("id") and not e.get("playlist"):
                v = self.lib.get(e["id"]) if self.source[0] != "folder" else None
                if v:
                    e["offline"] = v["offline"]
                    e["local_file"] = v["local_file"]
        self._all = entries
        self._apply_filter()
        self.empty.setText(empty_text)

    def _apply_filter(self, *_):
        q = self.filter.text().strip().lower()
        rows = [e for e in self._all if not q or q in (e.get("title") or "").lower()
                or q in (e.get("channel") or "").lower()]
        self.model.set_entries(rows)
        n = len(self._all)
        total = sum(e.get("duration") or 0 for e in self._all)
        offline = sum(1 for e in self._all if e.get("offline"))
        if self.source[0] == "playlists":
            sub = f"{n} playlist{'s' if n != 1 else ''}"
        else:
            sub = " · ".join(x for x in (f"{n} video{'s' if n != 1 else ''}",
                                         fmt_duration(total) if total else "",
                                         f"{offline} offline" if offline else "") if x)
        self.hsub.setText(sub)
        self.stack.setCurrentWidget(self.view if rows else self.empty)
        self.b_play.setEnabled(bool(rows) and self.source[0] != "playlists")
        self.select_all.setVisible(self.source[0] != "playlists")
        self._sel_changed()

    def _sel_changed(self, *_):
        n = len(self.model.checked)
        for b, t in ((self.b_offline_sel, "Keep offline"), (self.b_remove_sel, "Remove"),
                     (self.b_dl_sel, "Download")):
            b.setEnabled(n > 0)
            b.setText(f"{t} ({n})" if n else t)
        self.b_offline_sel.setVisible(self.source[0] != "playlists")
        self.b_dl_sel.setVisible(self.source[0] != "playlists")

    def _selected(self):
        return [self.model.entries[r] for r in sorted(self.model.checked)]

    def _activate(self, row):
        e = self.model.entries[row]
        if e.get("playlist"):
            self.win.open_in_watch(e["url"])
        else:
            self._play(row)

    def _play(self, row):
        entries = [e for e in self.model.entries if not e.get("playlist")]
        if entries:
            self.win.play_entries(entries, self.h.text(), row)

    def _remove_selected(self):
        kind, key = self.source
        if kind != "folder":
            return
        for e in self._selected():
            self.lib.remove(e["id"], key)

    def _offline_selected(self):
        sel = self._selected()
        for e in sel:
            self.win.make_offline(e, quiet=True)
        if sel:
            self.win.toast(f"Making {len(sel)} video{'s' if len(sel) != 1 else ''} available offline…")
        self.model.set_all(False)

    def _offline_folder(self, fid):
        vids = [v for v in self.lib.videos(fid) if not v["offline"]]
        for v in vids:
            self.win.make_offline(v, quiet=True)
        self.win.toast(f"Making {len(vids)} video{'s' if len(vids) != 1 else ''} available offline…"
                       if vids else "Everything in this folder is already offline.")

    def _save_all_to_folder(self):
        entries = [e for e in self.model.entries if e.get("id")]
        if not entries:
            return
        menu = QMenu(self)
        for f in self.lib.folders():
            menu.addAction(f["name"], lambda fid=f["id"]: self._save_many(entries, fid))
        menu.addSeparator()
        menu.addAction("New folder…", lambda: self._save_many(entries, new_folder(self, self.lib, self.win.toast)))
        menu.exec(self.b_more.mapToGlobal(QPoint(0, self.b_more.height() + 4)))

    def _save_many(self, entries, fid):
        if not fid:
            return
        for e in entries:
            self.lib.save(e, fid)
        self.win.toast(f"Saved {len(entries)} videos to {self.lib.folder_name(fid)}")

    def _item_menu(self, pos):
        idx = self.view.indexAt(pos)
        if not idx.isValid():
            return
        e = self.model.entries[idx.row()]
        menu = QMenu(self)
        if e.get("playlist"):
            menu.addAction("Open", lambda: self.win.open_in_watch(e["url"]))
            menu.addAction("Open on YouTube", lambda: QDesktopServices.openUrl(QUrl(e["url"])))
            menu.exec(self.view.viewport().mapToGlobal(pos))
            return
        menu.addAction("Play", lambda: self._play(idx.row()))
        sub = build_save_menu(self.win, e, menu)
        sub.setTitle("Save to folder")
        menu.addMenu(sub)
        menu.addAction("Download…", lambda: self.win.open_download_dialog(e, None, "video"))
        if e.get("offline"):
            menu.addAction("Show offline copy in Finder", lambda: self.win.reveal(e.get("local_file")))
        kind, key = self.source
        if kind == "folder":
            menu.addSeparator()
            menu.addAction(f"Remove from {self.lib.folder_name(key)}", lambda: self.lib.remove(e["id"], key))
        menu.addSeparator()
        menu.addAction("Open on YouTube", lambda: QDesktopServices.openUrl(QUrl(e["url"])))
        menu.exec(self.view.viewport().mapToGlobal(pos))

    def video_changed(self, vid):
        """An offline copy finished / was removed: refresh badges without reloading."""
        for e in self._all:
            if e.get("id") == vid:
                v = self.lib.get(vid)
                if v:
                    e["offline"], e["local_file"] = v["offline"], v["local_file"]
        self.view.viewport().update()

    def signed_in_changed(self):
        self._feed_cache.clear()
        if self.source[0] != "folder" and not self.win.is_signed_in():
            self.source = ("folder", SAVED)
        self.rebuild_sources()

    def apply_theme(self, c):
        self.delegate.colors = c
        self.delegate._rounded.clear()
        self.src_delegate.colors = c
        self.b_new.setIcon(theme.icon("plus", c["text"], 18))
        self.b_more.setIcon(theme.icon("more", c["text"], 18))
        self.b_play.setIcon(theme.icon("play", c["inv_text"], 14))
        self.b_refresh.setIcon(theme.icon("retry", c["text"], 14))
        self.vdiv.setStyleSheet(f"background:{c['border']};")
        self.view.viewport().update()
        self.sources.viewport().update()


# ====================================================================== about / what's new
class Brand(QWidget):
    """Logo + MONOTONE wordmark + “by J4zz”."""

    def __init__(self, size=30, word_size=13, by_size=9.5, parent=None):
        super().__init__(parent)
        self.size_ = size
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(max(8, size // 3))
        self.mark = QLabel()
        self.mark.setFixedSize(size, size)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.word = _label("MONOTONE", None, theme.base_font(word_size, QFont.Weight.Light, display=True))
        self.word.setStyleSheet(f"letter-spacing: {max(2, int(word_size * 0.3))}px;")
        self.by = _label(f"by {APP_AUTHOR}", "Muted", theme.base_font(by_size, QFont.Weight.Medium))
        self.by.setStyleSheet("letter-spacing: 1px;")
        col.addStretch(1)
        col.addWidget(self.word)
        col.addWidget(self.by)
        col.addStretch(1)
        lay.addWidget(self.mark)
        lay.addLayout(col)
        lay.addStretch(1)

    def apply_theme(self, c):
        self.mark.setPixmap(theme.logo_pixmap(self.size_, c["text"], plate=False))


class WhatsNewDialog(QDialog):
    def __init__(self, win, first_run=False):
        super().__init__(win)
        c = win.colors
        self.setWindowTitle("Welcome to Monotone" if first_run else "What's new in Monotone")
        self.setModal(True)
        self.setMinimumSize(560, 600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(36, 34, 36, 26)
        lay.setSpacing(8)
        logo = QLabel()
        logo.setPixmap(theme.logo_pixmap(84, c["text"], plate=False))
        logo.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        lay.addWidget(logo)
        lay.addSpacing(8)
        h = _label("Welcome to Monotone" if first_run else f"Monotone {APP_VERSION}", "H1",
                   theme.base_font(24, QFont.Weight.DemiBold, display=True))
        h.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        lay.addWidget(h)
        by = _label(f"Developed by {APP_AUTHOR}", "Muted")
        by.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        lay.addWidget(by)
        lay.addSpacing(14)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 8, 0)
        bl.setSpacing(6)
        for i, (ver, date, items) in enumerate(CHANGELOG):
            if i:
                bl.addSpacing(14)
            bl.addWidget(_label(f"{ver}  ·  {date}" if i else f"New in {ver}",
                                None if i == 0 else "Muted", theme.base_font(13, QFont.Weight.DemiBold)))
            for it in items:
                row = QHBoxLayout()
                row.setSpacing(10)
                dot = _label("—", "Muted")
                dot.setAlignment(Qt.AlignmentFlag.AlignTop)
                row.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
                row.addWidget(_label(it, None if i == 0 else "Muted", wrap=True), 1)
                bl.addLayout(row)
        bl.addStretch(1)
        scroll.setWidget(body)
        lay.addWidget(scroll, 1)
        lay.addSpacing(8)
        note = _label("Monotone keeps itself working: its download engine and components update "
                      "automatically in the background, and new versions of Monotone bring new features. "
                      "You'll see what changed here after each update.", "Faint", wrap=True)
        lay.addWidget(note)
        lay.addSpacing(10)
        foot = QHBoxLayout()
        foot.addStretch(1)
        ok = QPushButton("Get started" if first_run else "Continue")
        ok.setObjectName("Primary")
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        foot.addWidget(ok)
        lay.addLayout(foot)


class AboutCard(QFrame):
    """Settings → About."""
    whats_new = Signal()

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("Card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(20)
        self.logo = QLabel()
        self.logo.setFixedSize(72, 72)
        lay.addWidget(self.logo, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(3)
        col.addWidget(_label("MONOTONE", "Wordmark", theme.base_font(18, QFont.Weight.Light, display=True)))
        col.addWidget(_label(f"Version {APP_VERSION}", font=theme.base_font(13, QFont.Weight.DemiBold)))
        col.addWidget(_label(f"Developed by {APP_AUTHOR}", "Muted"))
        col.addSpacing(6)
        col.addWidget(_label("A black & white YouTube player and downloader. Its components update "
                             "automatically, and new versions arrive with new features.", "Muted", wrap=True))
        col.addSpacing(8)
        r = QHBoxLayout()
        b = QPushButton("What's new")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(self.whats_new)
        r.addWidget(b)
        r.addStretch(1)
        col.addLayout(r)
        lay.addLayout(col, 1)

    def apply_theme(self, c):
        self.logo.setPixmap(theme.logo_pixmap(72, c["text"], plate=False))

