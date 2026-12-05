"""Renk paleti, QSS teması ve çizgi ikonlar (Higgsfield mockup'larına göre)."""

from PyQt6.QtCore import QByteArray, QRectF, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

BG = "#0f1115"
SIDEBAR = "#12151b"
PANEL = "#171a21"
PANEL_2 = "#1d212a"
INPUT = "#12151b"
BORDER = "#262b35"
BORDER_2 = "#323845"
TEXT = "#e6e8eb"
MUTED = "#8b919c"
DIM = "#5d6370"
ACCENT = "#2dd4bf"
ACCENT_DIM = "#155e57"
ACCENT_TEXT = "#04211e"
WARN = "#f5b544"
DANGER = "#f0605d"
OK = "#34d399"

import os as _os

_ASSETS = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "assets", "ui")
CHEVRON = _os.path.join(_ASSETS, "chevron.svg").replace("\\", "/")


def rgba(hex_color: str, alpha: float) -> str:
    """'#rrggbb' + saydamlık -> Qt stil sayfası için rgba()."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{int(alpha * 255)})"


FONT_STACK = "'Inter', 'SF Pro Text', 'Segoe UI', 'Noto Sans', 'Ubuntu', sans-serif"

QSS = f"""
* {{ font-family: {FONT_STACK}; font-size: 13px; color: {TEXT}; }}
QMainWindow, QWidget#root {{ background: {BG}; }}
QWidget#content, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {BG}; border: none; }}
QWidget#sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
QWidget#topbar {{ background: {BG}; border-bottom: 1px solid {BORDER}; }}
QWidget#bottombar {{ background: {SIDEBAR}; border-top: 1px solid {BORDER}; }}
QLabel {{ background: transparent; }}
QLabel#brand {{ font-size: 19px; font-weight: 700; }}
QLabel#pageTitle {{ font-size: 24px; font-weight: 700; }}
QLabel#pageSubtitle {{ color: {MUTED}; }}
QLabel#cardTitle {{ font-size: 15px; font-weight: 600; }}
QLabel#cardSubtitle {{ color: {MUTED}; font-size: 12px; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#dim {{ color: {DIM}; font-size: 12px; }}
QLabel#unit {{ color: {MUTED}; }}
QLabel#metricValue {{ font-size: 30px; font-weight: 600; }}
QLabel#metricLabel {{ color: {MUTED}; font-size: 13px; }}
QLabel#dirtyText {{ color: {WARN}; }}

QFrame#card {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 14px; }}
QFrame#card QLabel {{ background: transparent; }}

QPushButton {{
    background: {PANEL}; border: 1px solid {BORDER_2}; border-radius: 9px;
    padding: 8px 14px; color: {TEXT}; font-weight: 500;
}}
QPushButton:hover {{ background: {PANEL_2}; border-color: #3d4452; }}
QPushButton:pressed {{ background: {BORDER}; }}
QPushButton:checked {{ background: {ACCENT_DIM}; border-color: {ACCENT}; }}
QPushButton:disabled {{ color: {DIM}; border-color: {BORDER}; background: {PANEL}; }}
QPushButton#primary {{ background: {ACCENT}; color: {ACCENT_TEXT}; border: 1px solid {ACCENT}; font-weight: 600; }}
QPushButton#primary:hover {{ background: #45e0cd; }}
QPushButton#primary:disabled {{ background: {ACCENT_DIM}; color: #6aa59e; border-color: {ACCENT_DIM}; }}
QPushButton#danger {{ color: {DANGER}; border-color: #5a2a2a; }}
QPushButton#danger:hover {{ background: #2a1717; }}
QPushButton#ghost {{ background: transparent; border: none; color: {MUTED}; padding: 6px 8px; }}
QPushButton#ghost:hover {{ color: {TEXT}; }}
QPushButton#nav {{
    background: transparent; border: none; border-radius: 10px; text-align: left;
    padding: 10px 14px; color: {MUTED}; font-size: 14px; font-weight: 500;
}}
QPushButton#nav:hover {{ background: {PANEL}; color: {TEXT}; }}
QPushButton#nav:checked {{ background: {PANEL_2}; color: {TEXT}; }}
QPushButton#smallBtn {{ padding: 2px 10px; font-size: 12px; min-height: 0px; border-radius: 7px; }}
QLineEdit#search {{ margin: 4px 0px 2px 0px; padding: 7px 10px; }}
QLabel#navBadge {{ background: {WARN}; color: #1a1300; border-radius: 8px; padding: 0px 6px;
                  font-size: 11px; font-weight: 700; min-width: 8px; max-height: 18px; }}
QPushButton#chip {{
    background: {INPUT}; border: 1px solid {BORDER_2}; border-radius: 8px; padding: 6px 0px;
    min-width: 44px; font-weight: 600; color: {MUTED};
}}
QPushButton#chip:checked {{ background: {ACCENT}; color: {ACCENT_TEXT}; border-color: {ACCENT}; }}
QPushButton#chipSm {{
    background: {INPUT}; border: 1px solid {BORDER_2}; border-radius: 7px; padding: 4px 0px;
    min-width: 36px; font-weight: 600; font-size: 12px; color: {MUTED};
}}
QPushButton#chipSm:checked {{ background: {ACCENT}; color: {ACCENT_TEXT}; border-color: {ACCENT}; }}
QPushButton#seg {{
    background: {INPUT}; border: 1px solid {BORDER_2}; border-radius: 0px; padding: 5px 9px; color: {MUTED};
}}
QPushButton#seg:checked {{ background: {ACCENT_DIM}; color: {TEXT}; border-color: {ACCENT}; }}
QPushButton#segFirst {{
    background: {INPUT}; border: 1px solid {BORDER_2}; border-top-left-radius: 8px;
    border-bottom-left-radius: 8px; border-top-right-radius: 0; border-bottom-right-radius: 0;
    padding: 6px 10px; color: {MUTED};
}}
QPushButton#segFirst:checked {{ background: {ACCENT_DIM}; color: {TEXT}; border-color: {ACCENT}; }}
QPushButton#segLast {{
    background: {INPUT}; border: 1px solid {BORDER_2}; border-top-right-radius: 8px;
    border-bottom-right-radius: 8px; border-top-left-radius: 0; border-bottom-left-radius: 0;
    padding: 6px 10px; color: {MUTED};
}}
QPushButton#segLast:checked {{ background: {ACCENT_DIM}; color: {TEXT}; border-color: {ACCENT}; }}

QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QPlainTextEdit {{
    background: {INPUT}; border: 1px solid {BORDER_2}; border-radius: 8px; padding: 6px 10px;
    selection-background-color: {ACCENT_DIM};
}}
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover {{ border-color: #3d4452; }}
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{ border-color: {ACCENT}; }}
QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: {DIM}; }}
QSpinBox[readOnly="true"], QDoubleSpinBox[readOnly="true"] {{ color: {MUTED}; border-style: dashed; }}
QSpinBox[outOfRange="true"], QDoubleSpinBox[outOfRange="true"] {{ color: {WARN}; border-color: {WARN}; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    width: 0px; height: 0px; border: none; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url("{CHEVRON}"); width: 12px; height: 12px; margin-right: 8px; }}
QComboBox QAbstractItemView {{ background: {PANEL_2}; border: 1px solid {BORDER_2}; border-radius: 8px;
    selection-background-color: {ACCENT_DIM}; outline: none; padding: 4px; }}

QCheckBox {{ spacing: 8px; background: transparent; }}

QSlider::groove:horizontal {{ height: 4px; background: {BORDER_2}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: #c9ced6; width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px; }}
QScrollBar::handle:vertical {{ background: {BORDER_2}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 4px; }}
QScrollBar::handle:horizontal {{ background: {BORDER_2}; border-radius: 4px; min-width: 30px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QTableWidget {{ background: {PANEL}; border: none; gridline-color: {BORDER}; alternate-background-color: #1a1e26; }}
QHeaderView::section {{ background: {PANEL_2}; color: {MUTED}; border: none; border-bottom: 1px solid {BORDER};
    padding: 6px; font-weight: 600; }}
QTableWidget::item {{ padding: 4px; }}
QToolTip {{ background: {PANEL_2}; color: {TEXT}; border: 1px solid {BORDER_2}; border-radius: 8px; padding: 8px; }}
QMessageBox, QDialog {{ background: {PANEL}; }}
QMenu {{ background: {PANEL_2}; border: 1px solid {BORDER_2}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {ACCENT_DIM}; }}
"""

# --------------------------------------------------------------------- ikonlar (24x24 çizgi)
_ICONS = {
    "gauge": '<path d="M12 14l3.5-3.5"/><path d="M3.3 17a10 10 0 1 1 17.4 0"/><circle cx="12" cy="14" r="1.2"/>',
    "battery": '<rect x="2.5" y="7" width="17" height="10" rx="2"/><path d="M22 11v2"/><path d="M10.5 9.5l-2 3h4l-2 3"/>',
    "current": '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
    "motor": '<rect x="5" y="7" width="12" height="10" rx="2"/><path d="M17 10h2.5v4H17"/><path d="M2 10v4"/><path d="M5 12H2"/><path d="M9 7V4.5h4V7"/>',
    "ports": '<path d="M7 4v5"/><path d="M17 4v5"/><rect x="4" y="9" width="16" height="5" rx="1.5"/><path d="M12 14v6"/>',
    "advanced": '<path d="M4 6h10"/><path d="M18 6h2"/><circle cx="16" cy="6" r="2"/><path d="M4 12h3"/><path d="M11 12h9"/><circle cx="9" cy="12" r="2"/><path d="M4 18h12"/><path d="M20 18h0"/><circle cx="18" cy="18" r="2"/>',
    "download": '<path d="M12 4v11"/><path d="M7 10l5 5 5-5"/><path d="M5 20h14"/>',
    "upload": '<path d="M12 20V9"/><path d="M7 14l5-5 5 5"/><path d="M5 4h14"/>',
    "open": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "save": '<path d="M5 4h11l3 3v13H5z"/><path d="M8 4v5h7V4"/><rect x="8" y="13" width="8" height="5"/>',
    "refresh": '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 5v6h-6"/>',
    "plug": '<path d="M9 2v6"/><path d="M15 2v6"/><path d="M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><circle cx="12" cy="7.5" r=".6"/>',
    "undo": '<path d="M9 14L4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/>',
}
LOGO_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="%s" '
            'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">'
            '<path d="M3 4l6 15 4-9"/><path d="M14.5 4l-2 5"/><path d="M21 4l-5 12"/></svg>')


def _svg(name: str, color: str) -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
            f'stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
            f'{_ICONS[name]}</svg>')


def _render(svg: str, size: int) -> QPixmap:
    r = QSvgRenderer(QByteArray(svg.encode()))
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p, QRectF(0, 0, size * 2, size * 2))
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


def icon(name: str, color: str = MUTED, size: int = 18) -> QIcon:
    return QIcon(_render(_svg(name, color), size))


def nav_icon(name: str) -> QIcon:
    ic = QIcon()
    ic.addPixmap(_render(_svg(name, MUTED), 20), QIcon.Mode.Normal, QIcon.State.Off)
    ic.addPixmap(_render(_svg(name, ACCENT), 20), QIcon.Mode.Normal, QIcon.State.On)
    return ic


def logo_pixmap(size: int = 26) -> QPixmap:
    return _render(LOGO_SVG % ACCENT, size)


def app_icon() -> QIcon:
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
           f'<rect width="64" height="64" rx="14" fill="{PANEL}"/>'
           f'<g transform="translate(12 12) scale(1.666)" fill="none" stroke="{ACCENT}" stroke-width="2.6" '
           'stroke-linecap="round" stroke-linejoin="round"><path d="M3 4l6 15 4-9"/><path d="M14.5 4l-2 5"/>'
           '<path d="M21 4l-5 12"/></g></svg>')
    return QIcon(_render(svg, 128))
