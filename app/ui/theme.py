"""The design system: colour tokens in, application-wide stylesheet out.

The 0.x UI hard-coded hex values in fourteen separate places and rebuilt
whole stylesheet strings at runtime, which is why the light theme still had
a dark toolbar, why the Save button was permanently red regardless of
theme, and why dialogs always appeared in the OS default style while the
editor was dark.

Here a theme is a flat set of tokens. One function turns tokens into QSS,
one call applies it to the whole ``QApplication``, and every widget -
including dialogs and message boxes - inherits it.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class Theme:
    """A complete visual palette."""

    key: str
    name: str
    description: str
    dark: bool

    canvas: str          # window background
    surface: str         # chrome: header, status bar, dialogs
    surface_raised: str  # controls sitting on the surface
    border: str

    text: str            # writing surface text
    text_muted: str      # secondary chrome text
    text_faint: str      # placeholder / disabled

    accent: str          # primary interactive colour
    accent_text: str     # text on top of the accent
    safe: str            # countdown: plenty of time
    warn: str            # countdown: running out
    danger: str          # decay in progress
    success: str         # goal met, work saved

    selection: str

    @property
    def editor_background(self) -> str:
        """Background behind the writing surface."""
        return self.canvas


THEMES: Dict[str, Theme] = {
    "midnight": Theme(
        key="midnight",
        name="Midnight",
        description="Deep blue-black. The default for late-night drafting.",
        dark=True,
        canvas="#16161a",
        surface="#1d1d22",
        surface_raised="#26262d",
        border="#33333c",
        text="#e6e4e1",
        text_muted="#9b9aa5",
        text_faint="#63626d",
        accent="#7c8cf8",
        accent_text="#0f0f14",
        safe="#4fbf8b",
        warn="#e8a33d",
        danger="#f0616a",
        success="#4fbf8b",
        selection="#33406e",
    ),
    "paper": Theme(
        key="paper",
        name="Paper",
        description="Warm white with ink-black type. Daylight writing.",
        dark=False,
        canvas="#fbfaf7",
        surface="#f1efe9",
        surface_raised="#e6e3db",
        border="#d5d1c7",
        text="#22201c",
        text_muted="#6b6559",
        text_faint="#9a9488",
        accent="#3a5ccc",
        accent_text="#ffffff",
        safe="#2f8a5b",
        warn="#b8730f",
        danger="#c53030",
        success="#2f8a5b",
        selection="#c9d6f5",
    ),
    "focus": Theme(
        key="focus",
        name="Focus",
        description="Near-black with dimmed chrome. Nothing but the words.",
        dark=True,
        canvas="#0c0c0e",
        surface="#121215",
        surface_raised="#1a1a1f",
        border="#232329",
        text="#c9c7c3",
        text_muted="#6a6871",
        text_faint="#45444c",
        accent="#5f6f9e",
        accent_text="#0c0c0e",
        safe="#3f8f6d",
        warn="#a8792f",
        danger="#b8484f",
        success="#3f8f6d",
        selection="#232a44",
    ),
    "sepia": Theme(
        key="sepia",
        name="Sepia",
        description="Aged paper and brown ink. Easy on tired eyes.",
        dark=False,
        canvas="#f4ecd8",
        surface="#eae0c8",
        surface_raised="#ded2b6",
        border="#cbbc9b",
        text="#3b3227",
        text_muted="#77684f",
        text_faint="#a3947a",
        accent="#8a5a2b",
        accent_text="#fdf8ec",
        safe="#5c7a3f",
        warn="#a9691a",
        danger="#a83232",
        success="#5c7a3f",
        selection="#dcc9a0",
    ),
    "contrast": Theme(
        key="contrast",
        name="High Contrast",
        description="Maximum legibility for low vision and bright rooms.",
        dark=True,
        canvas="#000000",
        surface="#0d0d0d",
        surface_raised="#1a1a1a",
        border="#5a5a5a",
        text="#ffffff",
        text_muted="#d4d4d4",
        text_faint="#a0a0a0",
        accent="#4da3ff",
        accent_text="#000000",
        safe="#3ddc84",
        warn="#ffd400",
        danger="#ff5c5c",
        success="#3ddc84",
        selection="#0a4a8a",
    ),
}

DEFAULT_THEME = "midnight"


def get_theme(key: str) -> Theme:
    """Return a theme by key, falling back to the default."""
    return THEMES.get(str(key).lower(), THEMES[DEFAULT_THEME])


def theme_keys() -> List[str]:
    """Return theme keys in display order."""
    return list(THEMES.keys())


def build_stylesheet(theme: Theme) -> str:
    """Render a theme as an application-wide Qt stylesheet.

    Applied once to the ``QApplication`` so dialogs, menus, tooltips and
    scrollbars all follow the theme instead of falling back to the OS look.
    """
    return f"""
/* ---- base ----------------------------------------------------------
   Deliberately no `font-size` here. A blanket QWidget font rule also
   matches the writing surface, and a stylesheet font beats one set with
   setFont() - so every re-theme silently shrank the writer's 18pt prose
   back to 13px chrome type. Sizes are set per control instead.          */
QWidget {{
    background-color: {theme.canvas};
    color: {theme.text};
}}
QMainWindow, QDialog {{
    background-color: {theme.canvas};
}}
QLabel, QCheckBox, QRadioButton, QGroupBox, QTabBar::tab {{
    font-size: 13px;
}}
QToolTip {{
    background-color: {theme.surface_raised};
    color: {theme.text};
    border: 1px solid {theme.border};
    padding: 5px 8px;
    border-radius: 4px;
}}

/* ---- chrome --------------------------------------------------------
   Children are painted transparent so the frame's own colour runs edge
   to edge; otherwise each label paints the canvas colour over the bar
   and leaves a visible seam wherever a widget sits.                     */
QFrame#Header, QFrame#StatusBar {{
    background-color: {theme.surface};
    border: none;
}}
QFrame#Header {{
    border-bottom: 1px solid {theme.border};
}}
QFrame#StatusBar {{
    border-top: 1px solid {theme.border};
}}
QFrame#Header > QLabel, QFrame#StatusBar > QLabel,
QFrame#Header > QWidget, QFrame#StatusBar > QWidget {{
    background-color: transparent;
}}
QFrame#Header > QComboBox, QFrame#Header > QPushButton {{
    background-color: {theme.surface_raised};
}}
QFrame#Header > QPushButton[variant="quiet"] {{
    background-color: transparent;
}}
QFrame#Header > QPushButton[variant="primary"] {{
    background-color: {theme.accent};
}}
QLabel#BrandMark {{
    color: {theme.text};
    font-size: 14px;
    font-weight: 600;
    letter-spacing: 0.4px;
}}
QLabel#StatusMessage {{
    color: {theme.text_muted};
    font-size: 12px;
}}
QLabel#StatChip {{
    color: {theme.text_muted};
    font-size: 12px;
    padding: 0 10px;
}}
QLabel#StatChipStrong {{
    color: {theme.text};
    font-size: 12px;
    font-weight: 600;
    padding: 0 10px;
}}
QLabel#GoalChip {{
    color: {theme.text_muted};
    background-color: {theme.surface_raised};
    border: 1px solid {theme.border};
    border-radius: 11px;
    padding: 3px 12px;
    font-size: 12px;
}}
QLabel#SectionTitle {{
    color: {theme.text};
    font-size: 15px;
    font-weight: 600;
}}
QLabel#SectionHint, QLabel#FieldHint {{
    color: {theme.text_faint};
    font-size: 11px;
}}
QLabel#MetricValue {{
    color: {theme.text};
    font-size: 24px;
    font-weight: 600;
}}
QLabel#MetricLabel {{
    color: {theme.text_muted};
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
}}

/* ---- buttons ------------------------------------------------------ */
QPushButton {{
    background-color: {theme.surface_raised};
    color: {theme.text};
    border: 1px solid {theme.border};
    border-radius: 6px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 500;
    min-height: 18px;
}}
QPushButton:hover {{
    background-color: {theme.border};
}}
QPushButton:pressed {{
    background-color: {theme.surface};
}}
QPushButton:disabled {{
    color: {theme.text_faint};
    background-color: {theme.surface};
    border-color: {theme.surface_raised};
}}
QPushButton[variant="primary"] {{
    background-color: {theme.accent};
    color: {theme.accent_text};
    border: 1px solid {theme.accent};
    font-weight: 600;
}}
QPushButton[variant="primary"]:hover {{
    background-color: {theme.accent};
    border-color: {theme.text};
}}
QPushButton[variant="quiet"] {{
    background-color: transparent;
    border-color: transparent;
    color: {theme.text_muted};
}}
QPushButton[variant="quiet"]:hover {{
    background-color: {theme.surface_raised};
    color: {theme.text};
}}
QPushButton[variant="danger"] {{
    background-color: transparent;
    color: {theme.danger};
    border: 1px solid {theme.danger};
}}
QPushButton[variant="danger"]:hover {{
    background-color: {theme.danger};
    color: {theme.accent_text};
}}

/* ---- inputs ------------------------------------------------------- */
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QFontComboBox {{
    background-color: {theme.surface_raised};
    color: {theme.text};
    border: 1px solid {theme.border};
    border-radius: 6px;
    padding: 5px 10px;
    min-height: 18px;
    selection-background-color: {theme.selection};
}}
QComboBox:focus, QSpinBox:focus, QLineEdit:focus, QFontComboBox:focus {{
    border-color: {theme.accent};
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox::down-arrow {{
    image: none;
    width: 0;
    height: 0;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {theme.text_muted};
    margin-right: 8px;
}}
QComboBox::down-arrow:hover {{
    border-top-color: {theme.text};
}}
QComboBox QAbstractItemView {{
    background-color: {theme.surface_raised};
    color: {theme.text};
    border: 1px solid {theme.border};
    selection-background-color: {theme.accent};
    selection-color: {theme.accent_text};
    outline: none;
    padding: 4px;
}}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    background-color: {theme.surface_raised};
    border: none;
    width: 18px;
    margin: 1px;
}}
QSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {{
    background-color: {theme.border};
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: none;
    width: 0;
    height: 0;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-bottom: 5px solid {theme.text_muted};
}}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: none;
    width: 0;
    height: 0;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {theme.text_muted};
}}
QCheckBox, QRadioButton {{
    color: {theme.text};
    spacing: 9px;
    padding: 3px 0;
}}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid {theme.border};
    background-color: {theme.surface_raised};
}}
QCheckBox::indicator {{
    border-radius: 4px;
}}
QRadioButton::indicator {{
    border-radius: 8px;
}}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    background-color: {theme.accent};
    border-color: {theme.accent};
}}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{
    border-color: {theme.accent};
}}

/* ---- sliders ------------------------------------------------------ */
QSlider::groove:horizontal {{
    background: {theme.border};
    height: 4px;
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: {theme.accent};
    height: 4px;
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {theme.accent};
    border: 2px solid {theme.canvas};
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 9px;
}}
QSlider::handle:horizontal:hover {{
    background: {theme.text};
}}

/* ---- containers --------------------------------------------------- */
QGroupBox {{
    border: 1px solid {theme.border};
    border-radius: 8px;
    margin-top: 18px;
    padding: 14px 12px 10px 12px;
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: {theme.text_muted};
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.8px;
}}
QTabWidget::pane {{
    border: 1px solid {theme.border};
    border-radius: 8px;
    top: -1px;
    padding: 6px;
}}
QTabBar::tab {{
    background: transparent;
    color: {theme.text_muted};
    padding: 8px 16px;
    margin-right: 2px;
    border: 1px solid transparent;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
}}
QTabBar::tab:selected {{
    color: {theme.text};
    background: {theme.surface_raised};
    border-color: {theme.border};
    border-bottom-color: {theme.surface_raised};
}}
QTabBar::tab:hover:!selected {{
    color: {theme.text};
}}
QScrollArea {{
    border: none;
}}

/* ---- scrollbars --------------------------------------------------- */
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: {theme.border};
    min-height: 32px;
    border-radius: 5px;
}}
QScrollBar::handle:vertical:hover {{
    background: {theme.text_faint};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {theme.border};
    min-width: 32px;
    border-radius: 5px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: none;
    width: 0;
}}

/* ---- writing surface ---------------------------------------------- */
QTextEdit#WritingSurface {{
    background-color: {theme.editor_background};
    color: {theme.text};
    border: none;
    selection-background-color: {theme.selection};
    selection-color: {theme.text};
}}

/* ---- lists & dialogs ---------------------------------------------- */
QListWidget {{
    background-color: {theme.surface};
    border: 1px solid {theme.border};
    border-radius: 8px;
    padding: 4px;
    outline: none;
}}
QListWidget::item {{
    padding: 8px 10px;
    border-radius: 6px;
    color: {theme.text_muted};
}}
QListWidget::item:selected {{
    background-color: {theme.surface_raised};
    color: {theme.text};
}}
QMessageBox {{
    background-color: {theme.surface};
}}
QMessageBox QLabel {{
    color: {theme.text};
}}
"""
