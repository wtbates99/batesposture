from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication

from ..services.settings_service import get_resource_path


@dataclass(frozen=True)
class ThemeColors:
    canvas: str
    surface: str
    surface_alt: str
    text: str
    muted: str
    border: str
    accent: str
    accent_hover: str
    accent_soft: str
    highlight: str
    danger: str
    sidebar: str
    sidebar_text: str


LIGHT = ThemeColors(
    canvas="#f4f6f3",
    surface="#ffffff",
    surface_alt="#eef2ec",
    text="#1d2520",
    muted="#657069",
    border="#d9e1da",
    accent="#2f7d4a",
    accent_hover="#25683d",
    accent_soft="#e6f2e9",
    highlight="#a8751f",
    danger="#b4232c",
    sidebar="#202923",
    sidebar_text="#dce5de",
)

DARK = ThemeColors(
    canvas="#151a17",
    surface="#1d2420",
    surface_alt="#252e28",
    text="#f1f5f2",
    muted="#a8b2ab",
    border="#39443c",
    accent="#65bd7d",
    accent_hover="#78cc8e",
    accent_soft="#243d2b",
    highlight="#d2a64f",
    danger="#ff858b",
    sidebar="#101612",
    sidebar_text="#dce5de",
)


def is_dark_theme(preference: str) -> bool:
    if preference == "dark":
        return True
    if preference == "light":
        return False
    app = QApplication.instance()
    palette = app.palette() if app else QPalette()
    color = palette.color(QPalette.ColorRole.Window)
    luminance = 0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()
    return luminance < 128


def use_color_scheme(preference: str) -> None:
    """Give native parts such as check boxes and title bars the chosen theme."""
    scheme = {"dark": Qt.ColorScheme.Dark, "light": Qt.ColorScheme.Light}
    QApplication.styleHints().setColorScheme(
        scheme.get(preference, Qt.ColorScheme.Unknown)
    )


def _image(name: str) -> str:
    # Stylesheet URLs need forward slashes on Windows too.
    path = get_resource_path(f"batesposture/static/{name}.png")
    return path.replace("\\", "/")


def theme_colors(preference: str) -> ThemeColors:
    return DARK if is_dark_theme(preference) else LIGHT


def score_grade(score: float) -> str:
    """Return the user-facing score band used across every surface."""
    if score >= 85:
        return "Excellent"
    if score >= 70:
        return "Good"
    if score >= 55:
        return "Fair"
    return "Poor"


def score_color_hex(score: float, preference: str = "light") -> str:
    """Return an accessible semantic color for a posture score."""
    dark = is_dark_theme(preference)
    if score >= 85:
        return "#46b96b" if dark else "#238442"
    if score >= 70:
        return "#78bd67" if dark else "#4f8f3d"
    if score >= 55:
        return "#e0ad52" if dark else "#a66b12"
    return "#ff858b" if dark else "#c43d45"


def settings_stylesheet(preference: str) -> str:
    c = theme_colors(preference)
    return f"""
QDialog {{ background: {c.canvas}; color: {c.text}; }}
QWidget#sidebar {{ background: {c.sidebar}; }}
QLabel#brandName {{ color: #ffffff; font-size: 16px; font-weight: 700; }}
QLabel#brandDetail {{ color: {c.sidebar_text}; font-size: 11px; }}
QListWidget#navList {{ background: transparent; border: none; outline: none; padding: 8px 0; }}
QListWidget#navList::item {{ color: {c.sidebar_text}; padding: 9px 12px; border-radius: 6px; margin: 2px 8px; }}
QListWidget#navList::item:hover {{ background: {c.surface_alt}; color: {c.text}; }}
QListWidget#navList::item:selected {{ background: {c.accent}; color: #ffffff; }}
QCheckBox#advancedToggle {{ color: {c.sidebar_text}; font-size: 11px; padding: 10px 16px 14px 16px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ border: none; background: transparent; }}
QFrame#card {{ background: {c.surface}; border: 1px solid {c.border}; border-radius: 8px; }}
QLabel#cardHeader {{ color: {c.text}; font-size: 12px; font-weight: 700; background: transparent; }}
QFrame#cardSep {{ background: {c.border}; border: none; min-height: 1px; max-height: 1px; }}
QWidget#cardBody {{ background: transparent; }}
QLabel {{ color: {c.text}; font-size: 13px; background: transparent; }}
QLabel#pageTitle {{ color: {c.text}; font-size: 20px; font-weight: 700; }}
QLabel#pageSubtitle, QLabel#statusLabel {{ color: {c.muted}; font-size: 12px; }}
QLabel#helpText {{ color: {c.muted}; font-size: 11px; }}
QLabel#errorText {{ color: {c.danger}; font-size: 11px; }}
QSpinBox, QDoubleSpinBox, QComboBox, QLineEdit {{
    background: {c.surface}; color: {c.text}; border: 1px solid {c.border};
    border-radius: 6px; padding: 5px 9px; min-height: 30px; selection-background-color: {c.accent};
}}
QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover, QLineEdit:hover {{ border-color: {c.muted}; }}
QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QLineEdit:focus {{ border: 2px solid {c.accent}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow, QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{_image("chevron-down")}"); width: 10px; height: 10px; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{_image("chevron-up")}"); width: 10px; height: 10px; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ border: none; background: transparent; width: 22px; }}
QComboBox QAbstractItemView {{ background: {c.surface}; color: {c.text}; border: 1px solid {c.border}; selection-background-color: {c.accent_soft}; selection-color: {c.text}; outline: none; }}
QCheckBox {{ color: {c.text}; spacing: 8px; background: transparent; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {c.muted}; border-radius: 4px; background: {c.surface}; }}
QCheckBox::indicator:checked {{ background: #2f7d4a; border-color: #2f7d4a; image: url("{_image("check")}"); }}
QCheckBox::indicator:focus {{ border: 2px solid {c.accent}; }}
QFrame[frameShape="4"] {{ background: {c.border}; border: none; max-height: 1px; }}
QFrame[frameShape="5"] {{ background: {c.border}; border: none; max-width: 1px; }}
QPushButton {{ background: {c.surface}; color: {c.text}; border: 1px solid {c.border}; border-radius: 6px; padding: 6px 14px; min-height: 32px; font-weight: 600; }}
QPushButton:hover {{ background: {c.surface_alt}; border-color: {c.muted}; }}
QPushButton:pressed {{ background: {c.accent_soft}; }}
QPushButton:disabled {{ color: {c.muted}; background: {c.surface_alt}; }}
QPushButton#primaryButton, QPushButton#addBtn {{ background: {c.accent}; color: #ffffff; border-color: {c.accent}; }}
QPushButton#primaryButton:hover, QPushButton#addBtn:hover {{ background: {c.accent_hover}; border-color: {c.accent_hover}; }}
QPushButton#removeBtn {{ color: {c.danger}; }}
QTableWidget {{ background: {c.surface}; color: {c.text}; border: 1px solid {c.border}; border-radius: 6px; gridline-color: {c.border}; alternate-background-color: {c.canvas}; selection-background-color: {c.accent_soft}; selection-color: {c.text}; outline: none; }}
QTableWidget::item {{ padding: 6px 10px; border: none; }}
QHeaderView::section {{ background: {c.surface_alt}; color: {c.muted}; font-weight: 700; padding: 7px 10px; border: none; border-bottom: 1px solid {c.border}; }}
QFrame#bottomBar {{ background: {c.surface}; border-top: 1px solid {c.border}; }}
QToolTip {{ background: {c.surface}; color: {c.text}; border: 1px solid {c.border}; padding: 5px; }}
"""


def dashboard_stylesheet(preference: str) -> str:
    c = theme_colors(preference)
    return f"""
QDialog {{ background: {c.canvas}; color: {c.text}; }}
QLabel {{ color: {c.text}; background: transparent; }}
QLabel#dashboardTitle {{ font-size: 18px; font-weight: 700; }}
QLabel#dashboardSubtitle {{ color: {c.muted}; font-size: 11px; }}
QLabel#liveScore {{ font-size: 34px; font-weight: 700; color: {c.accent}; }}
QLabel#liveGrade {{ color: {c.muted}; font-size: 12px; font-weight: 600; }}
QLabel#videoOverlay {{ background: rgba(10, 14, 11, 190); border: 1px solid {c.border}; border-radius: 8px; color: #ffffff; padding: 16px; font-size: 15px; font-weight: 700; }}
QWidget#breakdownPanel {{ background: {c.surface}; border: 1px solid {c.border}; border-radius: 8px; }}
QLabel#sessionSummary {{ color: {c.muted}; font-size: 12px; font-weight: 600; }}
QLabel#chartLabel {{ color: {c.muted}; font-size: 11px; font-weight: 600; }}
QLabel#feedback {{ background: {c.accent_soft}; border: 1px solid {c.border}; border-radius: 8px; color: {c.text}; padding: 10px 12px; font-weight: 600; }}
QLabel#feedback[warn="true"] {{ background: {c.surface}; border: 1px solid {c.highlight}; }}
"""


def wizard_stylesheet(preference: str) -> str:
    c = theme_colors(preference)
    return f"""
QWizard {{ background: {c.canvas}; color: {c.text}; }}
QWizardPage {{ background: {c.canvas}; }}
QLabel {{ color: {c.text}; background: transparent; font-size: 13px; }}
QLabel#brandName {{ color: {c.text}; font-size: 24px; font-weight: 700; }}
QLabel#pageTitle {{ color: {c.text}; font-size: 20px; font-weight: 700; }}
QLabel#heroText {{ color: {c.text}; font-size: 15px; font-weight: 600; }}
QLabel#supportText {{ color: {c.muted}; }}
QLabel#framingStatus {{ color: {c.accent}; font-weight: 600; }}
QLabel#framingStatus[warn="true"] {{ color: {c.highlight}; }}
QLabel#resultPanel {{ background: {c.accent_soft}; border: 1px solid {c.border}; border-radius: 8px; padding: 10px; }}
QProgressBar {{ background: {c.surface_alt}; border: 1px solid {c.border}; border-radius: 6px; min-height: 12px; text-align: center; color: {c.text}; }}
QProgressBar::chunk {{ background: {c.accent}; border-radius: 5px; }}
QPushButton {{ background: {c.surface}; color: {c.text}; border: 1px solid {c.border}; border-radius: 6px; padding: 7px 15px; min-height: 32px; font-weight: 600; }}
QPushButton:hover {{ background: {c.surface_alt}; }}
QPushButton#primaryButton {{ background: {c.accent}; color: #ffffff; border-color: {c.accent}; }}
QPushButton#primaryButton:hover {{ background: {c.accent_hover}; }}
QPushButton:disabled, QPushButton#primaryButton:disabled {{ background: {c.surface_alt}; color: {c.muted}; border-color: {c.border}; }}
"""
