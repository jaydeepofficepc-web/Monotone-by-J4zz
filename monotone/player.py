"""Video player: HD playback by pairing a video-only stream with an audio stream."""
from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QKeySequence, QLinearGradient, QPainter, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QSizePolicy, QSlider,
                               QStackedLayout, QStyle, QToolButton, QVBoxLayout, QWidget)

from . import theme


def fmt_time(ms):
    s = max(0, int(ms // 1000))
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class SeekSlider(QSlider):
    """Click anywhere to jump there."""

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            v = QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), int(e.position().x()), self.width())
            self.setValue(v)
            self.sliderMoved.emit(v)
        super().mousePressEvent(e)


class AspectBox(QWidget):
    """Keeps its child at 16:9."""

    def __init__(self, child):
        super().__init__()
        self.child = child
        child.setParent(self)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(200)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return int(w * 9 / 16)

    def sizeHint(self):
        return QSize(960, 540)

    def resizeEvent(self, e):
        w, h = self.width(), self.height()
        if w * 9 / 16 <= h:
            cw, ch = w, int(w * 9 / 16)
        else:
            cw, ch = int(h * 16 / 9), h
        self.child.setGeometry((w - cw) // 2, (h - ch) // 2, cw, ch)


class _Video(QVideoWidget):
    double_clicked = Signal()
    clicked = Signal()

    def mouseDoubleClickEvent(self, e):
        self.double_clicked.emit()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()



FS_KEYS = {
    Qt.Key.Key_Space: "toggle", Qt.Key.Key_K: "toggle",
    Qt.Key.Key_Left: -5000, Qt.Key.Key_Right: 5000,
    Qt.Key.Key_J: -10000, Qt.Key.Key_L: 10000,
    Qt.Key.Key_F: "exit", Qt.Key.Key_Escape: "exit",
    Qt.Key.Key_M: "mute", Qt.Key.Key_Up: "vol+", Qt.Key.Key_Down: "vol-",
    Qt.Key.Key_N: "next", Qt.Key.Key_P: "prev",
}


class FullscreenWindow(QWidget):
    """Black full-screen window that hosts the video while in full screen."""

    def __init__(self, player):
        super().__init__(None, Qt.WindowType.Window)
        self.player = player
        self.setWindowTitle("Monotone")
        self.setStyleSheet("background:#000;")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.setMouseTracking(True)

    def keyPressEvent(self, e):
        if not self.player._fs_key(e.key()):
            super().keyPressEvent(e)

    def mouseMoveEvent(self, e):
        self.player.fs_controls.poke()

    def closeEvent(self, e):
        e.ignore()
        self.player.exit_fullscreen()

    def changeEvent(self, e):
        super().changeEvent(e)
        # macOS green button / Ctrl-Cmd-F leaving full screen on its own
        if e.type() == e.Type.WindowStateChange and self.isVisible() \
                and not (self.windowState() & Qt.WindowState.WindowFullScreen) and self.player._fs_active:
            QTimer.singleShot(0, self.player.exit_fullscreen)
        elif e.type() == e.Type.ActivationChange and self.isActiveWindow() and self.player._fs_active:
            self.player.fs_controls.place()


class FullscreenControls(QWidget):
    """Floating controls over the full-screen video: title and exit at the top;
    seek bar, time / duration, previous / play / next, volume and exit at the
    bottom. They fade out after a moment without mouse movement (the cursor
    hides too) and come back as soon as the mouse moves.

    This is a separate see-through window because the native video surface
    draws over any widget placed on top of it inside the same window."""

    IDLE_MS = 2600

    def __init__(self, player, host):
        super().__init__(host, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)
        self.player = player
        self.host = host
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._shade = 1.0
        self._visible = True

        self.title = QLabel("")
        self.title.setStyleSheet("color:#fff; font-size:20px; font-weight:600; background:transparent;")
        self.sub = QLabel("")
        self.sub.setStyleSheet("color:rgba(255,255,255,0.65); font-size:13px; background:transparent;")
        self.b_exit_top = self._btn("exit_fullscreen", "Exit full screen  (Esc)", 22)

        self.slider = SeekSlider(Qt.Orientation.Horizontal)
        self.slider.setObjectName("FsSeek")
        self.time = QLabel("0:00")
        self.dur = QLabel("0:00")
        for lab in (self.time, self.dur):
            lab.setStyleSheet("color:#fff; font-size:13px; background:transparent;")
            lab.setMinimumWidth(56)
        self.dur.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.b_back = self._btn("back10", "Back 10 seconds  (J)", 24)
        self.b_prev = self._btn("prev", "Previous  (P)", 24)
        self.b_play = self._btn("pause", "Play / Pause  (Space)", 34)
        self.b_next = self._btn("next", "Next  (N)", 24)
        self.b_fwd = self._btn("fwd10", "Forward 10 seconds  (L)", 24)
        self.b_vol = self._btn("volume", "Mute  (M)", 22)
        self.vol = QSlider(Qt.Orientation.Horizontal)
        self.vol.setObjectName("FsVol")
        self.vol.setRange(0, 100)
        self.vol.setFixedWidth(110)
        self.b_exit = self._btn("exit_fullscreen", "Exit full screen  (Esc)", 22)
        self.status = QLabel("")
        self.status.setStyleSheet("color:rgba(255,255,255,0.65); font-size:13px; background:transparent;")
        self.setStyleSheet("""
            QSlider#FsSeek::groove:horizontal { height: 4px; background: rgba(255,255,255,0.28); border-radius: 2px; }
            QSlider#FsSeek::sub-page:horizontal { background: #fff; border-radius: 2px; }
            QSlider#FsSeek::handle:horizontal { background: #fff; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; }
            QSlider#FsVol::groove:horizontal { height: 3px; background: rgba(255,255,255,0.28); border-radius: 1px; }
            QSlider#FsVol::sub-page:horizontal { background: #fff; border-radius: 1px; }
            QSlider#FsVol::handle:horizontal { background: #fff; width: 12px; height: 12px; margin: -5px 0; border-radius: 6px; }
            QToolButton { background: transparent; border: none; border-radius: 20px; padding: 6px; }
            QToolButton:hover { background: rgba(255,255,255,0.14); }
            QToolButton:pressed { background: rgba(255,255,255,0.24); }
        """)

        self.panel = QWidget(self)
        self.panel.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        top = QHBoxLayout()
        top.setContentsMargins(40, 30, 32, 0)
        tl = QVBoxLayout()
        tl.setSpacing(2)
        tl.addWidget(self.title)
        tl.addWidget(self.sub)
        top.addLayout(tl, 1)
        top.addWidget(self.b_exit_top, 0, Qt.AlignmentFlag.AlignTop)

        seek = QHBoxLayout()
        seek.setSpacing(14)
        seek.addWidget(self.time)
        seek.addWidget(self.slider, 1)
        seek.addWidget(self.dur)

        row = QHBoxLayout()
        row.setSpacing(6)
        left = QHBoxLayout()
        left.addWidget(self.b_vol)
        left.addWidget(self.vol)
        left.addSpacing(10)
        left.addWidget(self.status)
        left.addStretch(1)
        mid = QHBoxLayout()
        mid.setSpacing(14)
        for b in (self.b_back, self.b_prev, self.b_play, self.b_next, self.b_fwd):
            mid.addWidget(b)
        right = QHBoxLayout()
        right.addStretch(1)
        right.addWidget(self.b_exit)
        lw, rw = QWidget(), QWidget()
        lw.setLayout(left)
        rw.setLayout(right)
        for w in (lw, rw):
            w.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            w.setMinimumWidth(260)
        row.addWidget(lw, 1)
        row.addLayout(mid)
        row.addWidget(rw, 1)

        bottom = QVBoxLayout()
        bottom.setContentsMargins(40, 0, 40, 30)
        bottom.setSpacing(10)
        bottom.addLayout(seek)
        bottom.addLayout(row)

        pl = QVBoxLayout(self.panel)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.addLayout(top)
        pl.addStretch(1)
        pl.addLayout(bottom)

        self.effect = QGraphicsOpacityEffect(self.panel)
        self.effect.setOpacity(1.0)
        self.panel.setGraphicsEffect(self.effect)
        self.anim = QPropertyAnimation(self.effect, b"opacity", self)
        self.anim.setDuration(260)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._shade_changed)
        self.anim.finished.connect(self._anim_done)
        self.idle = QTimer(self, singleShot=True, interval=self.IDLE_MS, timeout=self.fade_out)

        for b in (self.b_exit, self.b_exit_top):
            b.clicked.connect(player.exit_fullscreen)
        self.b_play.clicked.connect(player.toggle)
        self.b_prev.clicked.connect(player.prev_requested)
        self.b_next.clicked.connect(player.next_requested)
        self.b_back.clicked.connect(lambda: player.skip(-10000))
        self.b_fwd.clicked.connect(lambda: player.skip(10000))
        self.b_vol.clicked.connect(player._toggle_mute)
        self.vol.valueChanged.connect(player.vol.setValue)
        self.slider.sliderPressed.connect(lambda: setattr(self, "_dragging", True))
        self.slider.sliderMoved.connect(lambda v: self.time.setText(fmt_time(v)))
        self.slider.sliderReleased.connect(self._release)
        self.slider.sliderMoved.connect(self._click_seek)
        self._dragging = False

    def _btn(self, name, tip, size):
        b = QToolButton()
        b.setIcon(theme.icon(name, "#ffffff", size))
        b.setIconSize(QSize(size, size))
        b.setToolTip(tip)
        b.setProperty("icon_name", name)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return b

    def set_icon(self, b, name):
        if b.property("icon_name") != name:
            b.setProperty("icon_name", name)
            b.setIcon(theme.icon(name, "#ffffff", b.iconSize().width()))

    # ------------------------------------------------------------ state from the player
    def sync(self):
        p = self.player
        if not self._dragging:
            dur = p.vplayer.duration()
            pos = p.vplayer.position()
            self.slider.blockSignals(True)
            self.slider.setRange(0, max(0, dur))
            self.slider.setValue(pos)
            self.slider.blockSignals(False)
            self.time.setText(fmt_time(pos))
            self.dur.setText(fmt_time(dur))
        self.set_icon(self.b_play, "pause" if p.is_playing() else "play")
        self.vol.blockSignals(True)
        self.vol.setValue(p.vol.value())
        self.vol.blockSignals(False)
        self.set_icon(self.b_vol, "mute" if p.vol.value() == 0 else "volume")
        self.status.setText(p.status.text() if p.status.text() == "Buffering…" else "")
        self.b_prev.setEnabled(p.has_prev)
        self.b_next.setEnabled(p.has_next)
        self.b_prev.setVisible(p.has_prev or p.has_next)
        self.b_next.setVisible(p.has_prev or p.has_next)

    def _click_seek(self, v):
        if not self.slider.isSliderDown():   # a click on the bar, not a drag
            self.player._seek(v)
            self.poke()

    def _release(self):
        self._dragging = False
        self.player._seek(self.slider.value())
        self.poke()

    # ------------------------------------------------------------ show / hide
    def place(self):
        scr = self.host.screen() or self.screen()
        geo = self.host.geometry() if self.host.isVisible() else scr.geometry()
        self.setGeometry(geo)
        self.panel.setGeometry(self.rect())
        self.raise_()

    def resizeEvent(self, e):
        self.panel.setGeometry(self.rect())

    def poke(self):
        """Mouse moved / key pressed: show controls and restart the idle timer."""
        if not self._visible:
            self._visible = True
            self.panel.show()
            self.unsetCursor()
            self.host.unsetCursor()
            self.anim.stop()
            self.anim.setStartValue(self.effect.opacity())
            self.anim.setEndValue(1.0)
            self.anim.start()
        self.idle.start()

    def fade_out(self):
        over_controls = self.panel.childAt(self.mapFromGlobal(QCursor.pos())) not in (None, self.panel)
        if self._dragging or over_controls or not self.player.is_playing():
            self.idle.start()
            return
        self._visible = False
        self.setCursor(Qt.CursorShape.BlankCursor)
        self.host.setCursor(Qt.CursorShape.BlankCursor)
        self.anim.stop()
        self.anim.setStartValue(self.effect.opacity())
        self.anim.setEndValue(0.0)
        self.anim.start()

    def _shade_changed(self, v):
        self._shade = float(v)
        self.update()

    def _anim_done(self):
        # Hidden controls must not catch clicks: a click on the bare video
        # then plays / pauses, like everywhere else.
        if not self._visible:
            self.panel.hide()

    def paintEvent(self, e):
        p = QPainter(self)
        # Almost-invisible fill so the whole window keeps receiving the mouse
        # (fully transparent areas would let clicks fall through on macOS).
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        a = self._shade
        if a > 0.01:
            h = self.height()
            g = QLinearGradient(0, 0, 0, 170)
            g.setColorAt(0, QColor(0, 0, 0, int(170 * a)))
            g.setColorAt(1, QColor(0, 0, 0, 0))
            p.fillRect(0, 0, self.width(), 170, g)
            g = QLinearGradient(0, h - 210, 0, h)
            g.setColorAt(0, QColor(0, 0, 0, 0))
            g.setColorAt(1, QColor(0, 0, 0, int(200 * a)))
            p.fillRect(0, h - 210, self.width(), 210, g)

    # ------------------------------------------------------------ input
    def mouseMoveEvent(self, e):
        self.poke()

    def mousePressEvent(self, e):
        self.poke()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.childAt(e.position().toPoint()) in (None, self.panel):
            if not getattr(self, "_dbl", False):
                QTimer.singleShot(220, self._single_click)
            self._dbl = False

    def _single_click(self):
        if not getattr(self, "_dbl_pending", False):
            self.player.toggle()
        self._dbl_pending = False

    def mouseDoubleClickEvent(self, e):
        if self.childAt(e.position().toPoint()) in (None, self.panel):
            self._dbl_pending = True
            self._dbl = True
            self.player.exit_fullscreen()

    def wheelEvent(self, e):
        self.poke()

    def keyPressEvent(self, e):
        if not self.player._fs_key(e.key()):
            super().keyPressEvent(e)


class Player(QWidget):
    ended = Signal()
    error = Signal(str)
    next_requested = Signal()
    prev_requested = Signal()

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.colors = theme.PALETTES["dark"]

        self.vplayer = QMediaPlayer(self)
        self.aplayer = QMediaPlayer(self)
        self.vout = QAudioOutput(self)   # used when the video stream carries audio
        self.aout = QAudioOutput(self)
        self.aplayer.setAudioOutput(self.aout)
        self._split = False
        self._want_play = False
        self._seeking = False
        self._hold = None
        self._label = ""
        self._fs_active = False
        self.has_prev = self.has_next = False
        self.title_text = self.subtitle_text = ""

        self.video = _Video()
        self.video.setStyleSheet("background: #000;")
        self.vplayer.setVideoOutput(self.video)
        self.video.double_clicked.connect(self.toggle_fullscreen)
        self.video.clicked.connect(self.toggle)

        self.placeholder = QLabel("")
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder.setStyleSheet("background:#000; color:#8a8a8a; font-size:15px; letter-spacing: 0.5px; border-radius: 11px;")
        self.placeholder.setText("Nothing playing")

        # QStackedLayout ignores margins, so the 1px themed frame comes from
        # an outer QFrame with an ordinary layout around the stack.
        screen = QFrame()
        screen.setObjectName("Screen")
        self.screen_frame = screen
        inner = QWidget()
        inner.setStyleSheet("background:#000; border-radius: 11px;")
        fl = QVBoxLayout(screen)
        fl.setContentsMargins(1, 1, 1, 1)
        fl.addWidget(inner)
        self.stack = QStackedLayout(inner)
        self.stack.addWidget(self.placeholder)
        self.stack.addWidget(self.video)
        box = AspectBox(screen)
        self.box = box

        # controls
        self.btn_prev = self._btn("prev", "Previous")
        self.btn_play = self._btn("play", "Play / Pause  (Space)")
        self.btn_next = self._btn("next", "Next")
        self.btn_vol = self._btn("volume", "Mute")
        self.btn_full = self._btn("fullscreen", "Full screen  (F)")
        self.btn_play.setIconSize(QSize(22, 22))
        self.slider = SeekSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        self.vol = QSlider(Qt.Orientation.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setFixedWidth(84)
        self.vol.setValue(settings.volume)
        self.time = QLabel("0:00 / 0:00")
        self.time.setObjectName("Muted")
        self.time.setMinimumWidth(96)
        self.status = QLabel("")
        self.status.setObjectName("Muted")

        bar = QHBoxLayout()
        self.bar = bar
        bar.setContentsMargins(4, 0, 4, 0)
        bar.setSpacing(4)
        for w in (self.btn_prev, self.btn_play, self.btn_next):
            bar.addWidget(w)
        bar.addSpacing(8)
        bar.addWidget(self.time)
        bar.addStretch(1)
        bar.addWidget(self.status)
        bar.addSpacing(8)
        bar.addWidget(self.btn_vol)
        bar.addWidget(self.vol)
        bar.addWidget(self.btn_full)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(box)
        lay.addWidget(self.slider)
        lay.addLayout(bar)

        self.btn_play.clicked.connect(self.toggle)
        self.btn_next.clicked.connect(self.next_requested)
        self.btn_prev.clicked.connect(self.prev_requested)
        self.btn_full.clicked.connect(self.toggle_fullscreen)
        self.btn_vol.clicked.connect(self._toggle_mute)
        self.vol.valueChanged.connect(self._set_volume)
        self.slider.sliderMoved.connect(self._seek)
        self.slider.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.slider.sliderReleased.connect(self._release)
        self.vplayer.positionChanged.connect(self._pos)
        self.vplayer.durationChanged.connect(self._dur)
        self.vplayer.playbackStateChanged.connect(self._state)
        self.vplayer.mediaStatusChanged.connect(self._media_status)
        self.vplayer.errorOccurred.connect(self._err)
        self.aplayer.errorOccurred.connect(self._err)

        self._sync = QTimer(self, interval=250, timeout=self._resync)
        self.fs_window = FullscreenWindow(self)
        self.fs_controls = FullscreenControls(self, self.fs_window)
        self._fs_tick = QTimer(self, interval=200, timeout=self.fs_controls.sync)
        self._set_volume(self.vol.value())

        for key, fn in ((Qt.Key.Key_Space, self.toggle), (Qt.Key.Key_F, self.toggle_fullscreen),
                        (Qt.Key.Key_Left, lambda: self.skip(-5000)), (Qt.Key.Key_Right, lambda: self.skip(5000)),
                        (Qt.Key.Key_J, lambda: self.skip(-10000)), (Qt.Key.Key_L, lambda: self.skip(10000)),
                        (Qt.Key.Key_K, self.toggle), (Qt.Key.Key_M, self._toggle_mute)):
            sc = QShortcut(QKeySequence(key), self.window() or self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(lambda fn=fn: self._shortcut(fn))

    def _shortcut(self, fn):
        from PySide6.QtWidgets import QApplication, QLineEdit, QAbstractSpinBox
        fw = QApplication.focusWidget()
        if isinstance(fw, (QLineEdit, QAbstractSpinBox)):
            return
        fn()

    def _btn(self, name, tip):
        b = QToolButton()
        b.setObjectName("Ghost")
        b.setProperty("icon_name", name)
        b.setToolTip(tip)
        b.setIconSize(QSize(18, 18))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        return b

    def apply_theme(self, colors):
        self.colors = colors
        self.screen_frame.setStyleSheet(f"#Screen {{ background:#000; border: 1px solid {colors['border2']}; border-radius: 12px; }}")
        for b in (self.btn_prev, self.btn_play, self.btn_next, self.btn_vol, self.btn_full):
            b.setIcon(theme.icon(b.property("icon_name"), colors["text"], 18))

    def _set_icon(self, b, name):
        b.setProperty("icon_name", name)
        b.setIcon(theme.icon(name, self.colors["text"], 18))

    # ------------------------------------------------------------ loading
    def load(self, video_url, audio_url=None, label="", start_ms=0):
        self.stop()
        self._pending_seek = start_ms or 0
        self._split = bool(audio_url)
        if self._split:
            self.vplayer.setAudioOutput(None)
            self.aplayer.setSource(QUrl(audio_url))
        else:
            self.vplayer.setAudioOutput(self.vout)
            self.aplayer.setSource(QUrl())
        self.vplayer.setPlaybackRate(1.0)
        self.vplayer.setSource(QUrl(video_url))
        self.stack.setCurrentWidget(self.video)
        self.status.setText(label)
        self._label = label
        self._hold = None
        self._want_play = True
        self.vplayer.play()
        if self._split:
            self.aplayer.play()
            self._sync.start()

    def show_message(self, text):
        self.exit_fullscreen()
        self.stop()
        self.placeholder.setText(text)
        self.stack.setCurrentWidget(self.placeholder)

    def stop(self):
        self._want_play = False
        self._sync.stop()
        self.vplayer.stop()
        self.aplayer.stop()

    def is_active(self):
        return self._fs_active or self.stack.currentWidget() is self.video

    # ------------------------------------------------------------ transport
    def toggle(self):
        if not self.is_active():
            return
        if self.vplayer.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._want_play = False
            self._set_icon(self.btn_play, "play")
            self.vplayer.pause()
            if self._split:
                self.aplayer.pause()
        else:
            self._want_play = True
            self._set_icon(self.btn_play, "pause")
            if self._split:
                self.aplayer.play()
            self.vplayer.play()

    def skip(self, delta):
        if self.is_active():
            self._seek(max(0, self.vplayer.position() + delta))

    def _seek(self, ms):
        self._hold = None
        self.vplayer.setPosition(ms)
        if self._split:
            self.aplayer.setPosition(ms)
        self.time.setText(f"{fmt_time(ms)} / {fmt_time(self.vplayer.duration())}")

    def _release(self):
        self._seeking = False
        self._seek(self.slider.value())

    def _resync(self):
        """Keep picture and sound together without ever interrupting the sound.

        The audio stream is the clock. The video follows it by playing up to 8%
        faster or slower (invisible), and only jumps if it is more than a second
        out. Only a real stall (no data left) pauses the other stream; Qt's
        ordinary "buffering" state, which is reported for most of a network
        stream's playback, is ignored."""
        if not self._split or not self._want_play:
            return
        v, a = self.vplayer, self.aplayer
        PLAYING = QMediaPlayer.PlaybackState.PlayingState
        STALLED = QMediaPlayer.MediaStatus.StalledMedia
        v_stalled, a_stalled = v.mediaStatus() == STALLED, a.mediaStatus() == STALLED
        if v_stalled or a_stalled:
            # One side ran dry: hold the other one until it has data again.
            if v_stalled and a.playbackState() == PLAYING:
                a.pause()
            if a_stalled and v.playbackState() == PLAYING:
                v.pause()
            return
        a_pos, v_pos = a.position(), v.position()
        drift = v_pos - a_pos                       # > 0: video is ahead
        # Network too slow for this quality: one side falls clearly behind.
        # Let the leader wait (like a YouTube buffering pause) until the other
        # catches up, instead of letting them drift apart. Hysteresis keeps
        # this from toggling.
        if self._hold is None and a_pos > 0 and abs(drift) > 900:
            self._hold = "audio" if drift < 0 else "video"
        elif self._hold == "audio" and drift > -100:
            self._hold = None
        elif self._hold == "video" and drift < 100:
            self._hold = None
        if self._hold == "audio":
            if a.playbackState() == PLAYING:
                a.pause()
            if v.playbackState() != PLAYING:
                v.play()
            self.status.setText("Buffering…")
            return
        if self._hold == "video":
            if v.playbackState() == PLAYING:
                v.pause()
            if a.playbackState() != PLAYING:
                a.play()
            self.status.setText("Buffering…")
            return
        if self.status.text() == "Buffering…":
            self.status.setText(self._label)
        if a.playbackState() != PLAYING:
            a.play()
        if v.playbackState() != PLAYING:
            v.play()
        if a_pos <= 0:
            return                                  # audio hasn't started yet
        if abs(drift) > 40:
            v.setPlaybackRate(1.0 - max(-0.08, min(0.08, drift / 2500)))
        elif v.playbackRate() != 1.0:
            v.setPlaybackRate(1.0)

    def _pos(self, ms):
        if not self._seeking:
            self.slider.blockSignals(True)
            self.slider.setValue(ms)
            self.slider.blockSignals(False)
        self.time.setText(f"{fmt_time(ms)} / {fmt_time(self.vplayer.duration())}")

    def _dur(self, ms):
        self.slider.setRange(0, ms)

    def _state(self, st):
        playing = st == QMediaPlayer.PlaybackState.PlayingState or (self._split and self._want_play)
        self._set_icon(self.btn_play, "pause" if playing else "play")

    def _media_status(self, st):
        if st in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia) \
                and getattr(self, "_pending_seek", 0):
            ms, self._pending_seek = self._pending_seek, 0
            self._seek(ms)
        if st == QMediaPlayer.MediaStatus.EndOfMedia:
            self._want_play = False
            self.aplayer.stop()
            self.ended.emit()

    def _err(self, err, msg):
        if err != QMediaPlayer.Error.NoError and self._want_play:
            self.error.emit(msg or "Playback error")

    def _set_volume(self, v):
        self.settings.set("volume", v)
        vol = v / 100
        self.aout.setVolume(vol)
        self.vout.setVolume(vol)
        muted = v == 0
        self._set_icon(self.btn_vol, "mute" if muted else "volume")

    def _toggle_mute(self):
        if self.vol.value() > 0:
            self._last_vol = self.vol.value()
            self.vol.setValue(0)
        else:
            self.vol.setValue(getattr(self, "_last_vol", 80) or 80)

    # ------------------------------------------------------------ full screen
    def is_playing(self):
        if self._split:
            return self._want_play
        return self.vplayer.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def set_title(self, title, subtitle=""):
        self.title_text, self.subtitle_text = title or "", subtitle or ""
        self.fs_controls.title.setText(self._elide(self.title_text))
        self.fs_controls.sub.setText(self.subtitle_text)

    def _elide(self, text):
        fm = self.fs_controls.title.fontMetrics()
        return fm.elidedText(text, Qt.TextElideMode.ElideRight, 1100)

    def set_neighbours(self, has_prev, has_next):
        self.has_prev, self.has_next = bool(has_prev), bool(has_next)

    def toggle_fullscreen(self):
        if self._fs_active:
            self.exit_fullscreen()
        else:
            self.enter_fullscreen()

    def enter_fullscreen(self):
        if self._fs_active or not self.is_active():
            return
        self._fs_active = True
        # Move the video surface into the full-screen window; the player keeps
        # running without a hiccup.
        self.stack.removeWidget(self.video)
        self.fs_window.lay.addWidget(self.video)
        self.video.show()
        host = self.window()
        if host is not None and host.screen() is not None:
            self.fs_window.setScreen(host.screen())
            self.fs_window.setGeometry(host.screen().geometry())
        self.fs_window.showFullScreen()
        self.fs_window.raise_()
        self.fs_window.activateWindow()
        self.fs_controls.sync()
        self.fs_controls.place()
        self.fs_controls.show()
        self.fs_controls.raise_()
        self.fs_controls.activateWindow()
        self.fs_controls.setFocus()
        self.fs_controls._visible = False
        self.fs_controls.poke()
        self._fs_tick.start()
        # macOS animates into its own Space; re-place once it has settled.
        for ms in (350, 900):
            QTimer.singleShot(ms, lambda: self._fs_active and self.fs_controls.place())

    def exit_fullscreen(self):
        if not self._fs_active:
            return
        self._fs_active = False
        self._fs_tick.stop()
        self.fs_controls.idle.stop()
        self.fs_controls.hide()
        self.fs_controls.unsetCursor()
        self.fs_window.unsetCursor()
        self.fs_window.lay.removeWidget(self.video)
        self.stack.addWidget(self.video)
        self.stack.setCurrentWidget(self.video)
        self.fs_window.showNormal()
        self.fs_window.hide()
        host = self.window()
        if host is not None:
            host.raise_()
            host.activateWindow()

    def _fs_key(self, key):
        act = FS_KEYS.get(Qt.Key(key))
        if act is None:
            return False
        self.fs_controls.poke()
        if act == "toggle":
            self.toggle()
        elif act == "exit":
            self.exit_fullscreen()
        elif act == "mute":
            self._toggle_mute()
        elif act == "vol+":
            self.vol.setValue(min(100, self.vol.value() + 5))
        elif act == "vol-":
            self.vol.setValue(max(0, self.vol.value() - 5))
        elif act == "next":
            self.next_requested.emit()
        elif act == "prev":
            self.prev_requested.emit()
        else:
            self.skip(act)
        self.fs_controls.sync()
        return True
