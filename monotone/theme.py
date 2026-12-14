"""Monochrome design system: palettes, stylesheet, fonts and vector icons."""
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

PALETTES = {
    "dark": {
        "bg": "#000000", "panel": "#0a0a0a", "surface": "#111111", "surface2": "#1a1a1a",
        "border": "#222222", "border2": "#333333", "text": "#ffffff", "text2": "#bdbdbd",
        "muted": "#7a7a7a", "faint": "#4a4a4a", "inv_bg": "#ffffff", "inv_text": "#000000",
        "hover": "#161616", "select": "#1f1f1f", "track": "#2a2a2a",
    },
    "light": {
        "bg": "#ffffff", "panel": "#fafafa", "surface": "#f5f5f5", "surface2": "#ececec",
        "border": "#ebebeb", "border2": "#d6d6d6", "text": "#000000", "text2": "#3d3d3d",
        "muted": "#787878", "faint": "#b5b5b5", "inv_bg": "#000000", "inv_text": "#ffffff",
        "hover": "#f2f2f2", "select": "#ececec", "track": "#e3e3e3",
    },
}

FONT_STACK = ["SF Pro Text", ".AppleSystemUIFont", "Helvetica Neue", "Inter", "Segoe UI", "Helvetica", "Arial"]
DISPLAY_STACK = ["SF Pro Display", ".AppleSystemUIFont", "Helvetica Neue", "Inter", "Segoe UI", "Helvetica", "Arial"]


def base_font(size=13, weight=QFont.Weight.Normal, display=False):
    f = QFont()
    f.setFamilies(DISPLAY_STACK if display else FONT_STACK)
    f.setPointSizeF(size)
    f.setWeight(weight)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


def stylesheet(p: dict) -> str:
    return f"""
* {{ outline: none; }}
QWidget {{ background: transparent; color: {p['text']}; }}
QMainWindow, #Root {{ background: {p['bg']}; }}
#Sidebar {{ background: {p['panel']}; border-right: 1px solid {p['border']}; }}
#Wordmark {{ color: {p['text']}; letter-spacing: 6px; }}
#Page {{ background: {p['bg']}; }}
QToolTip {{ background: {p['inv_bg']}; color: {p['inv_text']}; border: none; padding: 5px 8px; border-radius: 6px; }}

QPushButton#Nav {{ text-align: left; padding: 9px 14px; border-radius: 9px; border: none;
    color: {p['muted']}; font-weight: 500; }}
QPushButton#Nav:hover {{ background: {p['hover']}; color: {p['text']}; }}
QPushButton#Nav:checked {{ background: {p['select']}; color: {p['text']}; }}

QPushButton {{ border: 1px solid {p['border2']}; border-radius: 9px; padding: 7px 14px;
    color: {p['text']}; background: transparent; font-weight: 500; }}
QPushButton:hover {{ background: {p['hover']}; border-color: {p['faint']}; }}
QPushButton:pressed {{ background: {p['select']}; }}
QPushButton:disabled {{ color: {p['faint']}; border-color: {p['border']}; }}
QPushButton#Primary {{ background: {p['inv_bg']}; color: {p['inv_text']}; border: 1px solid {p['inv_bg']}; }}
QPushButton#Primary:hover {{ background: {p['text2']}; border-color: {p['text2']}; }}
QPushButton#Primary:disabled {{ background: {p['surface2']}; color: {p['faint']}; border-color: {p['surface2']}; }}
QPushButton#Ghost, QToolButton#Ghost {{ border: none; background: transparent; padding: 6px; border-radius: 8px; }}
QPushButton#Ghost:hover, QToolButton#Ghost:hover {{ background: {p['hover']}; }}
QPushButton#Choice {{ text-align: left; padding: 8px 14px; color: {p['text2']}; }}
QPushButton#Choice:checked {{ background: {p['inv_bg']}; color: {p['inv_text']}; border-color: {p['inv_bg']}; }}
QPushButton#Link {{ border: none; padding: 0; color: {p['text']}; text-decoration: underline; background: transparent; }}
QPushButton#Seg {{ border: 1px solid {p['border2']}; border-radius: 0; padding: 7px 18px; color: {p['muted']}; }}
QPushButton#Seg:checked {{ background: {p['inv_bg']}; color: {p['inv_text']}; border-color: {p['inv_bg']}; }}
QPushButton#SegL {{ border-top-left-radius: 9px; border-bottom-left-radius: 9px; }}
QPushButton#SegR {{ border-top-right-radius: 9px; border-bottom-right-radius: 9px; }}

QLineEdit {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 12px;
    padding: 10px 14px; selection-background-color: {p['inv_bg']}; selection-color: {p['inv_text']}; }}
QLineEdit:focus {{ border: 1px solid {p['text']}; background: {p['bg']}; }}
QLineEdit#Search {{ border-radius: 20px; padding: 10px 16px 10px 40px; font-size: 14px; }}

QComboBox {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 8px;
    padding: 6px 30px 6px 12px; min-height: 18px; }}
QComboBox:hover {{ border-color: {p['border2']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url(__CHEVRON__); width: 12px; height: 12px; margin-right: 10px; }}
QComboBox QAbstractItemView {{ background: {p['surface']}; border: 1px solid {p['border2']}; border-radius: 8px;
    selection-background-color: {p['inv_bg']}; selection-color: {p['inv_text']}; padding: 4px; outline: none; }}

QSpinBox {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 8px; padding: 6px 10px; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

QCheckBox {{ spacing: 10px; color: {p['text']}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1.5px solid {p['faint']}; background: transparent; }}
QCheckBox::indicator:hover {{ border-color: {p['text']}; }}
QCheckBox::indicator:checked {{ background: {p['inv_bg']}; border-color: {p['inv_bg']}; image: url(__CHECK__); }}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p['border2']}; border-radius: 3px; min-height: 30px; margin: 0 2px; }}
QScrollBar::handle:vertical:hover {{ background: {p['faint']}; }}
QScrollBar:horizontal {{ height: 0; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; height: 0; width: 0; }}

QListView, QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ border: 1px solid {p['border']}; border-radius: 10px; padding: 10px 12px; margin: 3px 0; }}
QListWidget::item:hover {{ background: {p['hover']}; }}
QListWidget::item:selected {{ background: {p['inv_bg']}; color: {p['inv_text']}; border-color: {p['inv_bg']}; }}

QSlider::groove:horizontal {{ height: 3px; background: {p['track']}; border-radius: 1px; }}
QSlider::sub-page:horizontal {{ background: {p['text']}; border-radius: 1px; }}
QSlider::handle:horizontal {{ background: {p['text']}; width: 12px; height: 12px; margin: -5px 0; border-radius: 6px; }}

QProgressBar {{ background: {p['track']}; border: none; border-radius: 1px; max-height: 3px; min-height: 3px; }}
QProgressBar::chunk {{ background: {p['text']}; border-radius: 1px; }}

QSplitter::handle {{ background: transparent; width: 1px; }}
QMenu {{ background: {p['surface']}; border: 1px solid {p['border2']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {p['inv_bg']}; color: {p['inv_text']}; }}
QDialog {{ background: {p['bg']}; }}
#Card {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 14px; }}
#Row {{ background: {p['panel']}; border: 1px solid {p['border']}; border-radius: 12px; }}
#Muted {{ color: {p['muted']}; }}
#Faint {{ color: {p['faint']}; }}
#H1 {{ color: {p['text']}; }}
#Toast {{ background: {p['inv_bg']}; border-radius: 12px; }}
#Toast QLabel {{ color: {p['inv_text']}; }}
#Badge {{ background: {p['inv_bg']}; color: {p['inv_text']}; border-radius: 9px; padding: 0 6px; font-size: 11px; font-weight: 600; }}
#Divider {{ background: {p['border']}; max-height: 1px; min-height: 1px; }}
"""


# ------------------------------------------------------------------ icons
def _pen(color, w):
    pen = QPen(QColor(color), w)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _draw(name, p: QPainter, s: float, color: str):
    c = QColor(color)
    w = s / 12
    p.setPen(_pen(color, w))
    p.setBrush(Qt.BrushStyle.NoBrush)
    if name == "play":
        path = QPainterPath()
        path.moveTo(s * 0.32, s * 0.2)
        path.lineTo(s * 0.8, s * 0.5)
        path.lineTo(s * 0.32, s * 0.8)
        path.closeSubpath()
        p.setBrush(c)
        p.setPen(_pen(color, w * 0.8))
        p.drawPath(path)
    elif name == "pause":
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.2, s * 0.16, s * 0.6), s * 0.04, s * 0.04)
        p.drawRoundedRect(QRectF(s * 0.58, s * 0.2, s * 0.16, s * 0.6), s * 0.04, s * 0.04)
    elif name in ("next", "prev"):
        p.save()
        if name == "prev":
            p.translate(s, 0)
            p.scale(-1, 1)
        path = QPainterPath()
        path.moveTo(s * 0.24, s * 0.24)
        path.lineTo(s * 0.62, s * 0.5)
        path.lineTo(s * 0.24, s * 0.76)
        path.closeSubpath()
        p.setBrush(c)
        p.drawPath(path)
        p.drawLine(QPointF(s * 0.74, s * 0.24), QPointF(s * 0.74, s * 0.76))
        p.restore()
    elif name in ("volume", "mute"):
        path = QPainterPath()
        path.moveTo(s * 0.16, s * 0.4)
        path.lineTo(s * 0.3, s * 0.4)
        path.lineTo(s * 0.48, s * 0.24)
        path.lineTo(s * 0.48, s * 0.76)
        path.lineTo(s * 0.3, s * 0.6)
        path.lineTo(s * 0.16, s * 0.6)
        path.closeSubpath()
        p.setBrush(c)
        p.drawPath(path)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if name == "volume":
            p.drawArc(QRectF(s * 0.42, s * 0.34, s * 0.24, s * 0.32), -60 * 16, 120 * 16)
            p.drawArc(QRectF(s * 0.44, s * 0.22, s * 0.38, s * 0.56), -60 * 16, 120 * 16)
        else:
            p.drawLine(QPointF(s * 0.62, s * 0.38), QPointF(s * 0.82, s * 0.62))
            p.drawLine(QPointF(s * 0.82, s * 0.38), QPointF(s * 0.62, s * 0.62))
    elif name == "fullscreen":
        a, b = s * 0.2, s * 0.8
        k = s * 0.2
        for (x, y, dx, dy) in ((a, a, 1, 1), (b, a, -1, 1), (a, b, 1, -1), (b, b, -1, -1)):
            p.drawLine(QPointF(x, y), QPointF(x + dx * k, y))
            p.drawLine(QPointF(x, y), QPointF(x, y + dy * k))
    elif name == "download":
        p.drawLine(QPointF(s / 2, s * 0.16), QPointF(s / 2, s * 0.62))
        p.drawLine(QPointF(s * 0.32, s * 0.45), QPointF(s / 2, s * 0.63))
        p.drawLine(QPointF(s * 0.68, s * 0.45), QPointF(s / 2, s * 0.63))
        p.drawLine(QPointF(s * 0.2, s * 0.82), QPointF(s * 0.8, s * 0.82))
    elif name == "search":
        p.drawEllipse(QRectF(s * 0.18, s * 0.18, s * 0.46, s * 0.46))
        p.drawLine(QPointF(s * 0.57, s * 0.57), QPointF(s * 0.8, s * 0.8))
    elif name == "close":
        p.drawLine(QPointF(s * 0.28, s * 0.28), QPointF(s * 0.72, s * 0.72))
        p.drawLine(QPointF(s * 0.72, s * 0.28), QPointF(s * 0.28, s * 0.72))
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(s * 0.14, s * 0.28)
        path.lineTo(s * 0.4, s * 0.28)
        path.lineTo(s * 0.48, s * 0.36)
        path.lineTo(s * 0.86, s * 0.36)
        path.lineTo(s * 0.86, s * 0.76)
        path.lineTo(s * 0.14, s * 0.76)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "retry":
        p.drawArc(QRectF(s * 0.2, s * 0.2, s * 0.6, s * 0.6), 30 * 16, 290 * 16)
        p.drawLine(QPointF(s * 0.76, s * 0.22), QPointF(s * 0.76, s * 0.38))
        p.drawLine(QPointF(s * 0.76, s * 0.38), QPointF(s * 0.6, s * 0.38))
    elif name == "sun":
        p.drawEllipse(QRectF(s * 0.34, s * 0.34, s * 0.32, s * 0.32))
        import math
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(s / 2 + math.cos(a) * s * 0.26, s / 2 + math.sin(a) * s * 0.26),
                       QPointF(s / 2 + math.cos(a) * s * 0.36, s / 2 + math.sin(a) * s * 0.36))
    elif name == "moon":
        outer = QPainterPath()
        outer.addEllipse(QRectF(s * 0.2, s * 0.2, s * 0.6, s * 0.6))
        cut = QPainterPath()
        cut.addEllipse(QRectF(s * 0.38, s * 0.1, s * 0.56, s * 0.56))
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(outer.subtracted(cut))
    elif name == "watch":
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.24, s * 0.72, s * 0.52), s * 0.1, s * 0.1)
        path = QPainterPath()
        path.moveTo(s * 0.44, s * 0.4)
        path.lineTo(s * 0.6, s * 0.5)
        path.lineTo(s * 0.44, s * 0.6)
        path.closeSubpath()
        p.setBrush(c)
        p.drawPath(path)
    elif name == "downloads":
        p.drawLine(QPointF(s / 2, s * 0.18), QPointF(s / 2, s * 0.58))
        p.drawLine(QPointF(s * 0.34, s * 0.43), QPointF(s / 2, s * 0.59))
        p.drawLine(QPointF(s * 0.66, s * 0.43), QPointF(s / 2, s * 0.59))
        path = QPainterPath()
        path.moveTo(s * 0.18, s * 0.6)
        path.lineTo(s * 0.18, s * 0.8)
        path.lineTo(s * 0.82, s * 0.8)
        path.lineTo(s * 0.82, s * 0.6)
        p.drawPath(path)
    elif name == "settings":
        import math
        p.drawEllipse(QRectF(s * 0.38, s * 0.38, s * 0.24, s * 0.24))
        for i in range(6):
            a = i * math.pi / 3
            p.drawLine(QPointF(s / 2 + math.cos(a) * s * 0.22, s / 2 + math.sin(a) * s * 0.22),
                       QPointF(s / 2 + math.cos(a) * s * 0.34, s / 2 + math.sin(a) * s * 0.34))
        p.drawEllipse(QRectF(s * 0.26, s * 0.26, s * 0.48, s * 0.48))
    elif name == "chevron":
        p.drawLine(QPointF(s * 0.28, s * 0.4), QPointF(s * 0.5, s * 0.62))
        p.drawLine(QPointF(s * 0.5, s * 0.62), QPointF(s * 0.72, s * 0.4))
    elif name == "check":
        p.drawLine(QPointF(s * 0.24, s * 0.52), QPointF(s * 0.42, s * 0.7))
        p.drawLine(QPointF(s * 0.42, s * 0.7), QPointF(s * 0.78, s * 0.32))
    elif name == "image":
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.22, s * 0.68, s * 0.56), s * 0.08, s * 0.08)
        p.drawEllipse(QRectF(s * 0.6, s * 0.32, s * 0.1, s * 0.1))
        path = QPainterPath()
        path.moveTo(s * 0.18, s * 0.7)
        path.lineTo(s * 0.4, s * 0.48)
        path.lineTo(s * 0.62, s * 0.7)
        p.drawPath(path)
    elif name == "music":
        p.drawLine(QPointF(s * 0.38, s * 0.7), QPointF(s * 0.38, s * 0.22))
        p.drawLine(QPointF(s * 0.38, s * 0.22), QPointF(s * 0.76, s * 0.16))
        p.drawLine(QPointF(s * 0.76, s * 0.16), QPointF(s * 0.76, s * 0.64))
        p.setBrush(c)
        p.drawEllipse(QRectF(s * 0.2, s * 0.62, s * 0.18, s * 0.14))
        p.drawEllipse(QRectF(s * 0.58, s * 0.56, s * 0.18, s * 0.14))

    elif name == "exit_fullscreen":
        a, b = s * 0.2, s * 0.8
        k = s * 0.18
        for (x, y, dx, dy) in ((a + k, a + k, -1, -1), (b - k, a + k, 1, -1),
                               (a + k, b - k, -1, 1), (b - k, b - k, 1, 1)):
            p.drawLine(QPointF(x, y), QPointF(x + dx * k, y))
            p.drawLine(QPointF(x, y), QPointF(x, y + dy * k))
    elif name in ("back10", "fwd10"):
        p.save()
        if name == "fwd10":
            p.translate(s, 0)
            p.scale(-1, 1)
        p.drawArc(QRectF(s * 0.18, s * 0.18, s * 0.64, s * 0.64), 100 * 16, 260 * 16)
        p.drawLine(QPointF(s * 0.44, s * 0.18), QPointF(s * 0.3, s * 0.1))
        p.drawLine(QPointF(s * 0.44, s * 0.18), QPointF(s * 0.32, s * 0.3))
        p.restore()
        f = QFont()
        f.setFamilies(FONT_STACK)
        f.setPixelSize(max(6, int(s * 0.3)))
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.drawText(QRectF(0, s * 0.02, s, s), Qt.AlignmentFlag.AlignCenter, "10")
    elif name == "library":
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.18, s * 0.14, s * 0.64), s * 0.03, s * 0.03)
        p.drawRoundedRect(QRectF(s * 0.38, s * 0.18, s * 0.14, s * 0.64), s * 0.03, s * 0.03)
        p.save()
        p.translate(s * 0.64, s * 0.22)
        p.rotate(-14)
        p.drawRoundedRect(QRectF(0, 0, s * 0.14, s * 0.62), s * 0.03, s * 0.03)
        p.restore()
    elif name in ("bookmark", "bookmark_on"):
        path = QPainterPath()
        path.moveTo(s * 0.28, s * 0.16)
        path.lineTo(s * 0.72, s * 0.16)
        path.lineTo(s * 0.72, s * 0.84)
        path.lineTo(s * 0.5, s * 0.66)
        path.lineTo(s * 0.28, s * 0.84)
        path.closeSubpath()
        if name == "bookmark_on":
            p.setBrush(c)
        p.drawPath(path)
    elif name == "user":
        p.drawEllipse(QRectF(s * 0.35, s * 0.16, s * 0.3, s * 0.3))
        path = QPainterPath()
        path.moveTo(s * 0.18, s * 0.84)
        path.cubicTo(s * 0.2, s * 0.56, s * 0.8, s * 0.56, s * 0.82, s * 0.84)
        p.drawPath(path)
    elif name == "plus":
        p.drawLine(QPointF(s / 2, s * 0.22), QPointF(s / 2, s * 0.78))
        p.drawLine(QPointF(s * 0.22, s / 2), QPointF(s * 0.78, s / 2))
    elif name == "more":
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        for x in (0.25, 0.5, 0.75):
            p.drawEllipse(QPointF(s * x, s / 2), s * 0.065, s * 0.065)
    elif name == "trash":
        p.drawLine(QPointF(s * 0.18, s * 0.28), QPointF(s * 0.82, s * 0.28))
        p.drawLine(QPointF(s * 0.4, s * 0.28), QPointF(s * 0.42, s * 0.16))
        p.drawLine(QPointF(s * 0.42, s * 0.16), QPointF(s * 0.58, s * 0.16))
        p.drawLine(QPointF(s * 0.58, s * 0.16), QPointF(s * 0.6, s * 0.28))
        path = QPainterPath()
        path.moveTo(s * 0.26, s * 0.28)
        path.lineTo(s * 0.3, s * 0.84)
        path.lineTo(s * 0.7, s * 0.84)
        path.lineTo(s * 0.74, s * 0.28)
        p.drawPath(path)
    elif name == "edit":
        path = QPainterPath()
        path.moveTo(s * 0.2, s * 0.8)
        path.lineTo(s * 0.24, s * 0.62)
        path.lineTo(s * 0.64, s * 0.22)
        path.lineTo(s * 0.78, s * 0.36)
        path.lineTo(s * 0.38, s * 0.76)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "offline":
        p.drawEllipse(QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72))
        p.drawLine(QPointF(s / 2, s * 0.3), QPointF(s / 2, s * 0.64))
        p.drawLine(QPointF(s * 0.37, s * 0.52), QPointF(s / 2, s * 0.65))
        p.drawLine(QPointF(s * 0.63, s * 0.52), QPointF(s / 2, s * 0.65))
    elif name == "heart":
        path = QPainterPath()
        path.moveTo(s / 2, s * 0.8)
        path.cubicTo(s * 0.1, s * 0.52, s * 0.14, s * 0.18, s / 2, s * 0.32)
        path.cubicTo(s * 0.86, s * 0.18, s * 0.9, s * 0.52, s / 2, s * 0.8)
        p.drawPath(path)
    elif name == "clock":
        p.drawEllipse(QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68))
        p.drawLine(QPointF(s / 2, s * 0.32), QPointF(s / 2, s / 2))
        p.drawLine(QPointF(s / 2, s / 2), QPointF(s * 0.63, s * 0.6))
    elif name == "history":
        p.drawArc(QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68), 200 * 16, -310 * 16)
        p.drawLine(QPointF(s * 0.17, s * 0.62), QPointF(s * 0.16, s * 0.46))
        p.drawLine(QPointF(s * 0.17, s * 0.62), QPointF(s * 0.32, s * 0.56))
        p.drawLine(QPointF(s / 2, s * 0.34), QPointF(s / 2, s / 2))
        p.drawLine(QPointF(s / 2, s / 2), QPointF(s * 0.62, s * 0.58))
    elif name == "subs":
        p.drawRoundedRect(QRectF(s * 0.14, s * 0.32, s * 0.72, s * 0.5), s * 0.08, s * 0.08)
        p.drawLine(QPointF(s * 0.24, s * 0.22), QPointF(s * 0.76, s * 0.22))
        path = QPainterPath()
        path.moveTo(s * 0.44, s * 0.46)
        path.lineTo(s * 0.6, s * 0.57)
        path.lineTo(s * 0.44, s * 0.68)
        path.closeSubpath()
        p.setBrush(c)
        p.drawPath(path)
    elif name == "playlist":
        for y in (0.28, 0.46, 0.64):
            p.drawLine(QPointF(s * 0.16, s * y), QPointF(s * 0.56 if y > 0.5 else s * 0.8, s * y))
        path = QPainterPath()
        path.moveTo(s * 0.66, s * 0.56)
        path.lineTo(s * 0.86, s * 0.7)
        path.lineTo(s * 0.66, s * 0.84)
        path.closeSubpath()
        p.setBrush(c)
        p.drawPath(path)
    elif name == "logo":
        draw_logo(p, s, "#000000" if QColor(color).lightness() < 128 else "#ffffff", plate=False)


def icon(name: str, color: str, size: int = 18) -> QIcon:
    dpr = 3
    pm = QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    _draw(name, p, size * dpr, color)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return QIcon(pm)


def icon_pixmap(name, color, size=18):
    return icon(name, color, size).pixmap(size, size)


def draw_logo(p: QPainter, s: float, ink="#ffffff", plate=True, signature=False):
    """The Monotone mark: one circle, half white and half black, with a play
    triangle that inverts across the split. One tone, two sides.

    ink   colour of the outline and the filled half ("#ffffff" on dark).
    plate draw the black rounded-square app-icon plate behind it.
    signature engrave "J4ZZ" under the mark (large sizes only)."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    paper = "#000000" if QColor(ink).lightness() > 128 else "#ffffff"
    if plate:
        m = s * 0.1
        r = QRectF(m, m, s - 2 * m, s - 2 * m)
        g = QLinearGradient(0, m, 0, s - m)
        g.setColorAt(0, QColor("#1c1c1c"))
        g.setColorAt(1, QColor("#000000"))
        p.setBrush(g)
        p.setPen(QPen(QColor(255, 255, 255, 46), max(1.0, s * 0.004)))
        p.drawRoundedRect(r, s * 0.18, s * 0.18)
        cs, cy = s * 0.5, s * (0.47 if signature else 0.5)
    else:
        cs, cy = s * 0.84, s * 0.5
    cx = s * 0.5
    rad = cs / 2
    circle = QRectF(cx - rad, cy - rad, 2 * rad, 2 * rad)
    disc = QPainterPath()
    disc.addEllipse(circle)
    left = QPainterPath()
    left.addRect(QRectF(cx - rad - 2, cy - rad - 2, rad + 2, 2 * rad + 4))
    tri = QPainterPath()
    tw = rad * 0.78
    tx = cx - tw * 0.36
    tri.moveTo(tx, cy - tw * 0.5)
    tri.lineTo(tx + tw * 0.9, cy)
    tri.lineTo(tx, cy + tw * 0.5)
    tri.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    # dark side
    p.setBrush(QColor(paper))
    p.drawPath(disc)
    # light half
    p.setBrush(QColor(ink))
    p.drawPath(disc.intersected(left))
    # triangle inverts across the split
    p.setBrush(QColor(paper))
    p.drawPath(tri.intersected(left))
    p.setBrush(QColor(ink))
    p.drawPath(tri.subtracted(left))
    # outline ring
    pen = QPen(QColor(ink), max(1.0, s * (0.014 if plate else 0.05)))
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(circle)
    if signature:
        f = QFont()
        f.setFamilies(DISPLAY_STACK)
        f.setPixelSize(max(6, int(s * 0.05)))
        f.setWeight(QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, s * 0.012)
        p.setFont(f)
        p.setPen(QColor(255, 255, 255, 120))
        p.drawText(QRectF(0, cy + rad + s * 0.045, s, s * 0.08),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "J4ZZ")
    p.restore()


def logo_pixmap(size: int, ink="#ffffff", plate=True, signature=False, dpr=2.0) -> QPixmap:
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    draw_logo(p, size * dpr, ink, plate, signature)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def app_icon() -> QIcon:
    """macOS-style app icon: the Monotone mark on a black plate."""
    ic = QIcon()
    for sz in (16, 32, 64, 128, 256, 512, 1024):
        ic.addPixmap(logo_pixmap(sz, plate=True, signature=sz >= 256, dpr=1.0))
    return ic


IS_MAC = sys.platform == "darwin"
