"""fitskit's look: quiet greys and one star colour, in a dark and a light theme.

Everything is neutral except the star: it marks the one thing to do next, what you are
measuring, and the logo. The data stays the brightest thing on screen.

Pick a theme with FITSKIT_THEME=dark|light, or toggle() it (the choice is saved in
FITSKIT_HOME, else ~/.fitskit). Nothing else in fitskit should hard-code a colour.
"""

from __future__ import annotations

import os
from pathlib import Path

THEMES = ("dark", "light")
DEFAULT = "dark"

# name -> {theme: hex}. docs/brand/README.md says what each one is for.
TOKENS: dict[str, dict[str, str]] = {
    "bg":      {"dark": "#0e0f13", "light": "#fafaf7"},   # window
    "surface": {"dark": "#16181e", "light": "#ffffff"},   # panels, inputs, tables
    "raised":  {"dark": "#1e2129", "light": "#f1f1ec"},   # buttons, hover
    "line":    {"dark": "#2a2e38", "light": "#e3e3dc"},   # hairline dividers
    "control": {"dark": "#666c7c", "light": "#8d8f88"},   # edges of things you type in (3:1)
    "ink":     {"dark": "#ececf0", "light": "#16171c"},   # text
    "muted":   {"dark": "#9a9eab", "light": "#5d606a"},   # labels, help, axes
    "star":    {"dark": "#f4c45a", "light": "#915c00"},   # the one colour: next step, focus, apertures, logo
    "on-star": {"dark": "#16120a", "light": "#ffffff"},   # text on a star fill
    "blue":    {"dark": "#7ea3ff", "light": "#2448b8"},   # image B and the second series (image A is star)
    "ok":      {"dark": "#6fd296", "light": "#1d6e3c"},
    "warn":    {"dark": "#f0b45a", "light": "#8a5300"},
    "danger":  {"dark": "#ff8077", "light": "#b3261e"},
}

FONT_UI = '"Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif'
FONT_MONO = '"JetBrains Mono", "Cascadia Mono", Consolas, "DejaVu Sans Mono", monospace'
SPACE = {"1": 4, "2": 8, "3": 12, "4": 16, "6": 24, "8": 32}
RADIUS = {"sm": 4, "md": 6}


def icon_path(kind: str = "png") -> Path:
    """The app icon shipped with the package: "png" (256 px, for Qt windows) or "ico" (Windows)."""
    return Path(__file__).with_name(f"fitskit.{kind}")


def _settings_file() -> Path:
    return Path(os.environ.get("FITSKIT_HOME") or Path.home() / ".fitskit") / "theme.txt"


def current() -> str:
    """FITSKIT_THEME if set, else the saved choice, else dark."""
    name = os.environ.get("FITSKIT_THEME", "")
    if not name:
        try:
            name = _settings_file().read_text()
        except OSError:
            name = ""
    name = name.strip().lower()
    return name if name in THEMES else DEFAULT


def save(theme: str) -> None:
    if theme not in THEMES:
        raise ValueError(f"theme must be one of {THEMES}")
    f = _settings_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(theme)


def other(theme: str | None = None) -> str:
    return "light" if (theme or current()) == "dark" else "dark"


def colors(theme: str | None = None) -> dict[str, str]:
    """All colour tokens for one theme, as {name: '#rrggbb'}."""
    theme = theme or current()
    return {k: v[theme] for k, v in TOKENS.items()}


def qss(theme: str | None = None) -> str:
    """The Qt stylesheet for a theme."""
    c = colors(theme)
    s, r = SPACE, RADIUS
    return f"""
* {{ font-family: {FONT_UI}; font-size: 10pt; }}
QWidget {{ background: {c['bg']}; color: {c['ink']}; selection-background-color: {c['star']};
          selection-color: {c['on-star']}; }}
QMainWindow::separator {{ background: {c['line']}; width: 1px; height: 1px; }}
QToolBar {{ background: {c['bg']}; border: none; border-bottom: 1px solid {c['line']};
           padding: {s['1']}px {s['2']}px; spacing: {s['2']}px; }}
QToolBar QLabel {{ background: transparent; color: {c['muted']}; }}
QMenuBar {{ background: {c['bg']}; border-bottom: 1px solid {c['line']}; }}
QMenuBar::item {{ background: transparent; padding: {s['1']}px {s['3']}px; }}
QMenuBar::item:selected, QMenu::item:selected {{ background: {c['raised']}; color: {c['ink']}; }}
QMenu {{ background: {c['surface']}; border: 1px solid {c['line']}; padding: {s['1']}px; }}
QMenu::item {{ padding: {s['1'] + 2}px {s['6']}px {s['1'] + 2}px {s['3']}px; border-radius: {r['sm']}px; }}
QMenu::separator {{ height: 1px; background: {c['line']}; margin: {s['1']}px {s['2']}px; }}
QDockWidget {{ color: {c['muted']}; }}
QDockWidget::title {{ background: {c['bg']}; padding: {s['2']}px {s['3']}px; text-align: left; }}
QStatusBar {{ background: {c['bg']}; color: {c['muted']}; border-top: 1px solid {c['line']}; }}
QPushButton, QToolButton {{ background: {c['raised']}; color: {c['ink']}; border: 1px solid {c['line']};
    border-radius: {r['md']}px; padding: {s['1'] + 1}px {s['3']}px; }}
QToolBar QToolButton {{ background: transparent; border-color: transparent; padding: 2px {s['2']}px; }}
QPushButton:hover, QToolButton:hover {{ border-color: {c['control']}; }}
QPushButton:pressed, QToolButton:pressed, QToolButton:checked {{ background: {c['line']}; }}
QPushButton:default {{ background: {c['star']}; color: {c['on-star']}; border-color: {c['star']}; font-weight: 600; }}
QPushButton:disabled, QToolButton:disabled {{ color: {c['muted']}; background: {c['bg']}; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{ background: {c['surface']}; border: 1px solid {c['control']};
    border-radius: {r['sm']}px; padding: {s['1']}px {s['2']}px; min-height: 18px; }}
QPushButton:focus, QToolButton:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border: 1px solid {c['star']}; }}
QComboBox QAbstractItemView {{ background: {c['surface']}; border: 1px solid {c['line']};
    selection-background-color: {c['raised']}; selection-color: {c['ink']}; }}
QPlainTextEdit, QTextEdit, QTextBrowser, QTableWidget, QTableView, QListWidget, QTreeWidget {{
    background: {c['surface']}; border: 1px solid {c['line']}; border-radius: {r['sm']}px;
    gridline-color: {c['line']}; alternate-background-color: {c['raised']}; }}
QHeaderView::section {{ background: {c['surface']}; color: {c['muted']}; border: none;
    border-bottom: 1px solid {c['line']}; padding: {s['1']}px {s['2']}px; font-weight: 600; }}
QTableCornerButton::section {{ background: {c['surface']}; border: none; }}
QTabWidget::pane {{ border: 1px solid {c['line']}; border-radius: {r['sm']}px; top: -1px; }}
QTabBar::tab {{ background: transparent; color: {c['muted']}; padding: {s['2']}px {s['4']}px;
    border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {c['ink']}; border-bottom: 2px solid {c['star']}; }}
QGroupBox {{ border: 1px solid {c['line']}; border-radius: {r['md']}px; margin-top: {s['3']}px; padding-top: {s['2']}px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: {s['3']}px; padding: 0 {s['1']}px; color: {c['muted']}; }}
QCheckBox, QRadioButton, QLabel {{ background: transparent; }}
QProgressBar {{ background: {c['surface']}; border: 1px solid {c['line']}; border-radius: {r['sm']}px;
    text-align: center; color: {c['ink']}; }}
QProgressBar::chunk {{ background: {c['star']}; border-radius: {r['sm']}px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle {{ background: {c['line']}; border-radius: 5px; min-height: 24px; min-width: 24px; }}
QScrollBar::handle:hover {{ background: {c['control']}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none;
    border: none; width: 0; height: 0; }}
QSlider::groove:horizontal {{ height: 4px; background: {c['line']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c['star']}; width: 14px; margin: -5px 0; border-radius: 7px; }}
QToolTip {{ background: {c['raised']}; color: {c['ink']}; border: 1px solid {c['line']}; padding: {s['1']}px; }}
QWizard, QDialog {{ background: {c['bg']}; }}
/* roles: widget.setProperty("role", "...") */
QLabel[role="muted"] {{ color: {c['muted']}; }}
QLabel[role="ok"] {{ color: {c['ok']}; font-weight: 600; }}
QLabel[role="warn"] {{ color: {c['warn']}; }}
QLabel[role="danger"] {{ color: {c['danger']}; }}
QLabel[role="title"] {{ font-size: 13pt; font-weight: 600; }}
QLabel[role="code"], QPlainTextEdit[role="code"] {{ font-family: {FONT_MONO}; background: {c['surface']};
    color: {c['ink']}; border: 1px solid {c['line']}; border-radius: {r['sm']}px; padding: {s['2']}px; }}
QLabel[role="mono"] {{ font-family: {FONT_MONO}; color: {c['muted']}; }}
"""


def qt_palette(theme: str | None = None):
    """A QPalette to go with the stylesheet (covers widgets QSS does not reach)."""
    from PySide6.QtGui import QColor, QPalette

    c = colors(theme)
    p = QPalette()
    roles = {
        QPalette.Window: "bg", QPalette.WindowText: "ink", QPalette.Base: "surface",
        QPalette.AlternateBase: "raised", QPalette.Text: "ink", QPalette.Button: "raised",
        QPalette.ButtonText: "ink", QPalette.Highlight: "star", QPalette.HighlightedText: "on-star",
        QPalette.ToolTipBase: "raised", QPalette.ToolTipText: "ink", QPalette.PlaceholderText: "muted",
        QPalette.Link: "star", QPalette.Mid: "line", QPalette.Dark: "line", QPalette.Light: "raised",
    }
    for role, tok in roles.items():
        p.setColor(role, QColor(c[tok]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(c["muted"]))
    return p


def apply_qt(app, theme: str | None = None, extra_qss: str = "") -> str:
    """Style a QApplication. Returns the theme name used. extra_qss (formatted with the theme's colours)
    is appended, so the stylesheet is set only once: setting it twice in a row crashed Qt when a
    QWizard with pages was alive."""
    theme = theme or current()
    # Set Fusion once only: setStyle() deletes the old style object, and widgets that are hidden but
    # still alive (e.g. a closed calibration wizard) keep pointing at it -> crash on the next switch.
    # (Once a stylesheet is set, app.style() is a QStyleSheetStyle with an empty name, so remember it.)
    if not app.property("fitskit_fusion"):
        app.setStyle("Fusion")
        app.setProperty("fitskit_fusion", True)
    app.setPalette(qt_palette(theme))
    app.setStyleSheet(qss(theme) + (extra_qss.format(**colors(theme)) if extra_qss else ""))
    apply_mpl(theme)
    return theme


def toggle(app=None) -> str:
    """Switch dark <-> light, remember the choice, and restyle the app if given. Returns the new theme.
    Plots take the new colours when they are next drawn."""
    new = other()
    save(new)
    if app is not None:
        apply_qt(app, new)
    else:
        apply_mpl(new)
    return new


def mpl_rc(theme: str | None = None) -> dict:
    """matplotlib rcParams so plot frames match the window (image pixels keep their own colormap)."""
    from cycler import cycler

    c = colors(theme)
    return {
        "figure.facecolor": c["bg"], "axes.facecolor": c["bg"], "savefig.facecolor": c["bg"],
        "axes.edgecolor": c["line"], "axes.labelcolor": c["muted"], "axes.titlecolor": c["ink"],
        "xtick.color": c["muted"], "ytick.color": c["muted"], "text.color": c["ink"],
        "grid.color": c["line"], "legend.facecolor": c["surface"], "legend.edgecolor": c["line"],
        "axes.prop_cycle": cycler(color=[c["star"], c["blue"], c["ink"], c["ok"], c["danger"], c["muted"]]),
        "font.family": _mpl_fonts(),
    }


def _mpl_fonts() -> list[str]:
    """Inter or Segoe UI when installed, else matplotlib's own DejaVu Sans (no findfont warnings)."""
    from matplotlib import font_manager

    have = {f.name for f in font_manager.fontManager.ttflist}
    return [f for f in ("Inter", "Segoe UI") if f in have] + ["DejaVu Sans"]


def image_cmap(theme: str | None = None) -> str:
    """Images stay grey in both themes: the data is never themed."""
    return "gray"


def apply_mpl(theme: str | None = None) -> None:
    import matplotlib as mpl

    mpl.rcParams.update(mpl_rc(theme))


def rich_theme(theme: str | None = None):
    """A rich.theme.Theme: [key] [value] [muted] [star] [ok] [warn] [err] [cmd] [ai].
    Terminals keep their own background, so the dark colours are used unless the theme is light."""
    from rich.theme import Theme

    c = colors("light" if (theme or current()) == "light" else "dark")
    return Theme({
        "key": "bold", "value": "", "muted": "dim", "star": f"bold {c['star']}", "brand": f"bold {c['star']}",
        "ok": f"bold {c['ok']}", "warn": c["warn"], "err": f"bold {c['danger']}", "cmd": c["star"],
        "ai": "italic", "progress.bar": c["star"], "bar.complete": c["star"], "bar.finished": c["ok"],
        "table.header": f"bold {c['muted']}",
    })


__all__ = ["icon_path", "THEMES", "DEFAULT", "TOKENS", "FONT_UI", "FONT_MONO", "SPACE", "RADIUS", "current", "save", "other",
           "toggle", "colors", "qss", "qt_palette", "apply_qt", "mpl_rc", "image_cmap", "apply_mpl", "rich_theme"]
