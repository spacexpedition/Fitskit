"""The fitskit window app (Qt). `fitskit gui` opens it.

A quiet layout: one toolbar, a left sidebar (Header, Histogram, Project), and a status bar
that shows the open file, the pixel under the mouse, background jobs and the last terminal
command (click it for all of them). Everything else opens when needed: View > Display
settings, View > Panels (Photometry, Results, Commands), Tools (calibration wizard, clean,
plate solve, align, photometry, real magnitudes), Edit > AI helper settings, Help > Tutorial.
"""

from __future__ import annotations

import html
import logging
import os
import warnings
from pathlib import Path

logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)  # the theme lists fonts not every PC has

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtGui import QAction, QActionGroup, QColor, QGuiApplication, QIcon, QKeySequence  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QComboBox, QDialog, QDialogButtonBox, QDockWidget, QFileDialog, QFormLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QSizePolicy, QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem, QToolBar, QToolButton,
    QVBoxLayout, QWidget,
)

from .. import __version__, auth, core, theme  # noqa: E402
from ..commands import command  # noqa: E402
from ..explain import explain_keyword  # noqa: E402
from ..gui.render import Display, Loaded, cursor_text, draw_histogram, draw_images, status_text  # noqa: E402
from ..project import Project  # noqa: E402

# a few roles on top of the theme's stylesheet
EXTRA_QSS = """
QLabel[role="card"] {{ background: {surface}; border: 1px solid {line}; border-radius: 4px; padding: 8px; }}
QToolButton[role="primary"] {{ background: {star}; color: {on-star}; border-color: {star}; font-weight: 600; }}
QToolButton[role="command"], QToolButton[role="flat"] {{ background: transparent; border: none;
    color: {muted}; padding: 0 6px; }}
QToolButton[role="command"] {{ font-family: "JetBrains Mono", "Cascadia Mono", Consolas, monospace; }}
QToolButton[role="command"]:hover, QToolButton[role="flat"]:hover {{ color: {ink}; }}
QStatusBar::item {{ border: none; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}
QListWidget {{ border: none; background: transparent; }}
QListWidget::item {{ padding: 4px 2px; }}
QListWidget::item:hover {{ color: {star}; }}
"""

FITS_FILTER = "FITS files (*.fits *.fit *.fts *.fits.gz *.fz);;All files (*)"
MODES = {"single": "Single", "compare": "Side by side", "blink": "Blink"}


class CommandPanel(QWidget):
    """Shows the fitskit command for each action, ready to copy."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.commands: list[str] = []
        self._last_kind = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 8)
        self.text = QPlainTextEdit(readOnly=True)
        self.text.setProperty("role", "code")
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.text.setPlaceholderText("Each thing you do here has a terminal command. They appear here.")
        lay.addWidget(self.text, 1)
        col = QVBoxLayout()
        copy = QPushButton("Copy last")
        copy.clicked.connect(self.copy_last)
        col.addWidget(copy)
        more = QToolButton(text="More ▾", popupMode=QToolButton.InstantPopup)
        menu = QMenu(more)
        menu.addAction("Copy all", self.copy_all)
        menu.addAction("Clear", self.clear)
        more.setMenu(menu)
        col.addWidget(more)
        col.addStretch(1)
        lay.addLayout(col)

    def log(self, cmd: str, kind: str | None = None):
        """Add a command; repeated tweaks of the same kind replace the previous line."""
        if kind is not None and kind == self._last_kind and self.commands:
            self.commands[-1] = cmd
        else:
            self.commands.append(cmd)
        self._last_kind = kind
        self.text.setPlainText("\n".join(f"> {c}" for c in self.commands))
        self.text.verticalScrollBar().setValue(self.text.verticalScrollBar().maximum())

    def copy_last(self):
        if self.commands:
            QGuiApplication.clipboard().setText(self.commands[-1])

    def copy_all(self):
        if self.commands:
            QGuiApplication.clipboard().setText("\n".join(self.commands))

    def clear(self):
        self.commands.clear()
        self._last_kind = None
        self.text.clear()


class HeaderPanel(QWidget):
    """Header keywords with plain-language meanings and a search box."""

    def __init__(self, on_search, on_keyword, on_ai=None, parent=None):
        super().__init__(parent)
        self.header = None
        self.current = None
        self._on_keyword = on_keyword
        self._on_ai = on_ai
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        self.search = QLineEdit(placeholderText="Search keywords, e.g. EXP or NAXIS?")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: (self.refresh(), on_search()))
        lay.addWidget(self.search)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Keyword", "Value", "Meaning"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.Interactive)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setColumnWidth(1, 110)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.itemSelectionChanged.connect(self._selected)
        lay.addWidget(self.table, 1)
        self.meaning = QLabel("Click a keyword to see what it means.")
        self.meaning.setWordWrap(True)
        self.meaning.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.meaning.setProperty("role", "card")
        self.meaning.setMinimumHeight(64)
        self.meaning.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        lay.addWidget(self.meaning)
        self.ai_button = QPushButton("Explain this keyword with AI")
        self.ai_button.setToolTip("Uses the optional AI helper (Edit > AI helper settings). Sends only this "
                                  "keyword, its value and comment.")
        self.ai_button.setEnabled(False)
        self.ai_button.clicked.connect(self.ask_ai)
        lay.addWidget(self.ai_button)
        self.update_ai()

    def update_ai(self):
        """The AI button only shows when the optional AI helper is on (Edit > AI helper settings)."""
        from ..explain import ai
        try:
            on = ai.enabled()
        except Exception:
            on = False
        self.ai_button.setVisible(on)

    def ask_ai(self):
        if self.current and self._on_ai:
            return self._on_ai(*self.current)

    def set_header(self, header):
        self.header = header
        self.refresh()

    def refresh(self):
        self.table.setRowCount(0)
        if self.header is None:
            return
        q = self.search.text().strip()
        cards = core.find_keywords(self.header, q) if q else [(c.keyword, c.value, c.comment) for c in self.header.cards]
        self.table.setRowCount(len(cards))
        for r, (key, value, comment) in enumerate(cards):
            if key in ("COMMENT", "HISTORY", ""):
                meaning, value = str(value), ""
                known = True
            else:
                meaning = explain_keyword(key, comment) or ""
                known = bool(meaning) and not meaning.startswith("(from the file)")
            for c, text in enumerate((key, str(value).strip(), meaning)):
                item = QTableWidgetItem(text)
                item.setToolTip(meaning if c == 2 else text)
                if not known:
                    item.setForeground(QColor(theme.colors()["muted"]))
                self.table.setItem(r, c, item)

    def _selected(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        r = rows[0].row()
        key, value, meaning = (self.table.item(r, c).text() for c in range(3))
        if key in ("COMMENT", "HISTORY", ""):
            self.meaning.setText(html.escape(f"{key or 'Blank card'}: a free-text note."))
            return
        # header text comes from the file, so escape it (a crafted header must not inject HTML)
        self.meaning.setText(f"<b>{html.escape(key)}</b> = {html.escape(value)}<br><br>"
                             f"{html.escape(meaning or 'No explanation for this keyword yet.')}")
        try:
            comment = self.header.comments[key] if self.header is not None else ""
        except (KeyError, IndexError):
            comment = ""
        self.current = (key, value, comment)
        self.ai_button.setEnabled(True)
        self._on_keyword(key)

    def select_keyword(self, key: str):
        for r in range(self.table.rowCount()):
            if self.table.item(r, 0).text() == key:
                self.table.selectRow(r)
                return True
        return False


class ProjectPanel(QWidget):
    """The steps recorded in the open project's log.json."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        self.label = QLabel("No project open. File > Open project folder, or run the calibration wizard.")
        self.label.setTextFormat(Qt.PlainText)  # shows folder names
        self.label.setWordWrap(True)
        lay.addWidget(self.label)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Step", "Output", "When (UTC)", "From"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        lay.addWidget(self.table, 1)
        self.project: Project | None = None

    def set_project(self, project: Project | None):
        self.project = project
        self.refresh()

    def refresh(self):
        self.table.setRowCount(0)
        if self.project is None:
            return
        self.label.setText(f"Project: {self.project.folder}")
        steps = self.project.steps
        self.table.setRowCount(len(steps))
        for r, s in enumerate(steps):
            for c, text in enumerate((s.get("step", ""), s.get("output", ""), s.get("time", ""), s.get("source", ""))):
                item = QTableWidgetItem(str(text))
                item.setToolTip(s.get("command", ""))
                self.table.setItem(r, c, item)

    def selected_output(self) -> Path | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows or self.project is None:
            return None
        return self.project.resolve(self.project.steps[rows[0].row()]["output"])


def app_icon() -> QIcon:
    """The four-point star mark."""
    p = theme.icon_path("png")
    return QIcon(str(p)) if p.exists() else QIcon()


class WelcomePage(QWidget):
    """What you see before a file is open: the next steps, and recent files."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        outer = QVBoxLayout(self)
        outer.addStretch(2)
        box = QWidget(maximumWidth=460)
        lay = QVBoxLayout(box)
        lay.setSpacing(10)
        self.logo = QLabel()
        self.logo.setPixmap(app_icon().pixmap(56, 56))
        lay.addWidget(self.logo, 0, Qt.AlignLeft)
        title = QLabel("Open a FITS image to begin")
        title.setProperty("role", "title")
        lay.addWidget(title)
        hint = QLabel("Drop a file onto this window, or choose one. Pick two files to compare them.")
        hint.setProperty("role", "muted")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        row = QHBoxLayout()
        self.open_button = QPushButton("Open a file…")
        self.open_button.setDefault(True)
        self.open_button.clicked.connect(window.open_dialog)
        row.addWidget(self.open_button)
        for text, fn in (("Calibration wizard…", window.open_wizard), ("Tutorial", window.open_tutorial)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.recent_title = QLabel("Recent")
        self.recent_title.setProperty("role", "muted")
        lay.addSpacing(12)
        lay.addWidget(self.recent_title)
        self.recent = QListWidget(maximumHeight=170)
        self.recent.itemActivated.connect(lambda it: window.open_file(it.toolTip()))
        self.recent.itemDoubleClicked.connect(lambda it: window.open_file(it.toolTip()))
        lay.addWidget(self.recent)
        h = QHBoxLayout()
        h.addStretch(1)
        h.addWidget(box)
        h.addStretch(1)
        outer.addLayout(h)
        outer.addStretch(3)

    def refresh(self):
        self.recent.clear()
        files = self.window.recent_files() if hasattr(self.window, "recent_files") else []
        for p in files:
            self.recent.addItem(Path(p).name)
            self.recent.item(self.recent.count() - 1).setToolTip(p)
        self.recent.setVisible(bool(files))
        self.recent_title.setVisible(bool(files))


class DisplayDialog(QDialog):
    """View > Display settings: how the pixels are turned into grey levels. Changes apply at once."""

    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle("Display settings")
        self.setModal(False)
        form = QFormLayout(self)
        form.setLabelAlignment(Qt.AlignRight)
        self.hdu_box = QComboBox(minimumContentsLength=18)
        self.plane_spin = QSpinBox()
        self.scale_box = QComboBox()
        self.scale_box.addItems(core.SCALES)
        self.scale_box.setToolTip("Which pixel values map to black and white. zscale suits most sky images.")
        self.stretch_box = QComboBox()
        self.stretch_box.addItems(list(core.STRETCHES))
        self.stretch_box.setToolTip("How values in between are spread: asinh or log bring out faint things.")
        self.cmap_box = QComboBox()
        self.cmap_box.addItems(core.COLORMAPS)
        self.min_edit = QLineEdit(maximumWidth=110)
        self.max_edit = QLineEdit(maximumWidth=110)
        self.apply_button = QPushButton("Apply")
        mm = QHBoxLayout()
        mm.addWidget(self.min_edit)
        mm.addWidget(QLabel("to"))
        mm.addWidget(self.max_edit)
        mm.addWidget(self.apply_button)
        mm.addStretch(1)
        self.blink_ms = QSpinBox(minimum=150, maximum=5000, singleStep=50, value=700, suffix=" ms")
        self.blink_ms.setToolTip("How long each image stays up when blinking")
        form.addRow("Extension", self.hdu_box)
        form.addRow("Plane", self.plane_spin)
        form.addRow("Scale", self.scale_box)
        form.addRow("Stretch", self.stretch_box)
        form.addRow("Colours", self.cmap_box)
        form.addRow("Range", mm)
        form.addRow("Blink every", self.blink_ms)
        note = QLabel("Typing a range switches the scale to manual.")
        note.setProperty("role", "muted")
        form.addRow("", note)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.hide)
        for b in buttons.buttons():
            b.setIcon(QIcon())
        form.addRow(buttons)
        self.form = form
        self.show_rows(1, 1)

    def show_rows(self, hdus: int, planes: int):
        """Only show Extension and Plane when the file has more than one."""
        self.form.setRowVisible(self.hdu_box, hdus > 1)
        self.form.setRowVisible(self.plane_spin, planes > 1)


class MainWindow(QMainWindow):
    def __init__(self, paths=(), mode: str = "single"):
        super().__init__()
        self.setWindowTitle("fitskit")
        self.resize(1450, 920)
        screen = QApplication.primaryScreen()
        if screen is not None:  # never open taller/wider than the screen (e.g. 125% scaling on a laptop)
            g = screen.availableGeometry()
            self.resize(min(1450, g.width() - 40), min(920, g.height() - 60))
        self.setAcceptDrops(True)
        self.a: Loaded | None = None
        self.b: Loaded | None = None
        self.mode = "single"
        self.display = Display()
        self.project: Project | None = Project.find()
        self._artists, self._axes = {}, {}
        self._blink_b = False
        self._wizard = None
        self._overlay = []
        self._dialogs = []
        self._sidebar_shown = False
        self._sized = set()
        self.tutorial_dir = Path(os.environ.get("FITSKIT_SAMPLE_DIR") or Path.home() / "fitskit_sample")
        self.tutorial = None
        self.blink_timer = QTimer(self)
        self.blink_timer.timeout.connect(self.blink_step)
        self.search_timer = QTimer(self, singleShot=True, interval=700)
        self.search_timer.timeout.connect(self._log_search)

        from .tools import Jobs
        self.jobs = Jobs(self)
        self._build()
        self.project_panel.set_project(self.project)
        paths = list(paths)
        if paths:
            QTimer.singleShot(0, lambda: self._open_initial(paths, mode))

    # ------------------------------------------------------------ layout --
    def _build(self):
        # the image in the middle, or a welcome page while nothing is open
        self.fig = Figure(figsize=(7, 7), dpi=100)
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.mpl_connect("motion_notify_event", self._on_motion)
        self.canvas.mpl_connect("button_press_event", self._on_click)
        self.nav = NavigationToolbar2QT(self.canvas, self)  # its zoom/pan/home are driven from our toolbar
        self.nav.hide()
        self.welcome = WelcomePage(self)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(self.canvas)
        self.setCentralWidget(self.stack)

        # display settings live in a popup (View > Display settings…), not in the toolbar
        self.display_dialog = DisplayDialog(self)
        dd = self.display_dialog
        self.hdu_box, self.plane_spin = dd.hdu_box, dd.plane_spin
        self.scale_box, self.stretch_box, self.cmap_box = dd.scale_box, dd.stretch_box, dd.cmap_box
        self.min_edit, self.max_edit, self.blink_ms = dd.min_edit, dd.max_edit, dd.blink_ms
        self.hdu_box.activated.connect(self.select_hdu)
        self.plane_spin.valueChanged.connect(self._on_plane)
        for box in (self.scale_box, self.stretch_box, self.cmap_box):
            box.activated.connect(self._on_display_change)
        for e in (self.min_edit, self.max_edit):
            e.returnPressed.connect(self.apply_manual)
        dd.apply_button.clicked.connect(self.apply_manual)
        self.blink_ms.valueChanged.connect(lambda v: self.blink_timer.setInterval(v))

        # actions (shared by the menus and the one toolbar)
        A = self._action
        self.act_open = A("&Open…", self.open_dialog, QKeySequence.Open, "Open a FITS file (pick two to compare)")
        self.act_compare = A("&Compare with…", self.compare_dialog, "Ctrl+Shift+O", "Open a second file next to this one")
        self.act_project = A("Open &project folder…", self.open_project_dialog)
        self.act_export = A("&Export image as PNG…", self.export_dialog, "Ctrl+E")
        self.act_export_yaml = A("Export session as pipeline.&yaml…", self.export_pipeline_dialog)
        self.act_quit = A("&Quit", self.close, QKeySequence.Quit)
        self.act_copy_cmd = A("Copy last &command", lambda: self.cmd_panel.copy_last(), "Ctrl+Shift+C",
                              "The terminal command for what you just did")
        self.act_copy_all = A("Copy &all commands", lambda: self.cmd_panel.copy_all())
        self.act_find = A("&Find keyword…", self.find_keyword, QKeySequence.Find)
        self.act_display = A("&Display settings…", self.show_display_dialog, "Ctrl+D",
                             "Scale, stretch, colours, min/max, extension and blink speed")
        self.act_fit = A("Zoom to &fit", self.zoom_fit, "Ctrl+0", "Show the whole image")
        self.act_zoom = A("&Zoom tool", self.toggle_zoom, "Z", "Drag a box to zoom in", checkable=True)
        self.act_pan = A("&Pan tool", self.toggle_pan, "P", "Drag to move around", checkable=True)
        self.act_light = A("&Light theme", self.toggle_theme, "Ctrl+Shift+L", checkable=True)
        self.act_light.blockSignals(True)
        self.act_light.setChecked(theme.current() == "light")
        self.act_light.blockSignals(False)
        self.act_reset = A("&Reset layout", self.reset_layout)
        self.act_wizard = A("Calibration &wizard…", self.open_wizard, "Ctrl+K", "Bias → Flat → Calibrate, step by step")
        self.act_clean = A("&Clean cosmic rays", self.clean_current, tip="Remove cosmic rays and hot pixels")
        self.act_solve = A("Plate &solve (astrometry.net)…", self.solve_current, tip="Find where the frame points")
        self.act_align = A("&Align frames…", self.align_dialog, tip="Line several frames up on the same stars")
        self.act_phot = A("&Photometry", lambda: self.raise_dock("Photometry"), "Ctrl+M", "Click stars and measure them")
        self.act_calmag = A("&Real magnitudes…", lambda: (self.raise_dock("Photometry"),
                                                          self.phot_panel.real_magnitudes_dialog()))
        self.act_ai = A("AI &helper settings…", self.open_ai_settings)
        self.act_tutorial = A("&Tutorial (step by step)…", self.open_tutorial, "F1")
        self.act_manual = A("&User manual", self.open_manual, "", "The full manual for the window app and the terminal app")
        self.act_keys = A("&Keyboard shortcuts", self.show_shortcuts)
        self.act_about = A("&About fitskit", self.show_about)
        self.act_account = A("&Account…", self.show_account, "", "Who is signed in; sign out")
        self.job_actions = [self.act_wizard, self.act_clean, self.act_solve, self.act_align, self.act_calmag]

        group = QActionGroup(self)
        self.mode_actions = {}
        for key, label in MODES.items():
            act = QAction(label, self, checkable=True)
            act.triggered.connect(lambda checked, k=key: self._on_mode(k))
            group.addAction(act)
            self.mode_actions[key] = act
        self.mode_actions["single"].setChecked(True)
        self.mode_actions["compare"].setShortcut("Ctrl+2")
        self.mode_actions["blink"].setShortcut("Ctrl+B")
        self.mode_actions["single"].setShortcut("Ctrl+1")

        # one quiet toolbar: open, look, compare, and the next step
        tb = QToolBar("Toolbar")
        tb.setObjectName("toolbar")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tb)
        self.toolbar = tb
        tb.addAction(self.act_open)
        tb.addAction(self.act_display)
        tb.addSeparator()
        for a in (self.act_fit, self.act_zoom, self.act_pan):
            tb.addAction(a)
        self._mode_sep = tb.addSeparator()
        # the toolbar gets its own copies of the mode switches, shown only while comparing
        tb_group = QActionGroup(self)
        self.tb_mode_actions = {}
        for k, label in MODES.items():
            act = QAction(label, self, checkable=True)
            act.triggered.connect(lambda checked, k=k: self._on_mode(k))
            tb_group.addAction(act)
            tb.addAction(act)
            self.tb_mode_actions[k] = act
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        tb.addWidget(spacer)
        tb.addAction(self.act_wizard)
        btn = tb.widgetForAction(self.act_wizard)
        if btn is not None:
            btn.setProperty("role", "primary")

        # side panels: one tabbed sidebar on the left; the rest open when needed
        self.header_panel = HeaderPanel(self._on_search, self._on_keyword, self.explain_keyword_ai)
        self.hist_fig = Figure(figsize=(4, 3), dpi=100)
        self.hist_ax = self.hist_fig.add_subplot(111)
        self.hist_canvas = FigureCanvasQTAgg(self.hist_fig)
        hist = QWidget()
        hl = QVBoxLayout(hist)
        hl.setContentsMargins(8, 8, 8, 8)
        cap = QLabel("Pixels per value. The band is what the screen shows: below it is black, above it white. "
                     "The tall peak is the sky; stars are the tail on the right.")
        cap.setWordWrap(True)
        cap.setProperty("role", "muted")
        hl.addWidget(self.hist_canvas, 1)
        hl.addWidget(cap)
        self.cmd_panel = CommandPanel()
        self.project_panel = ProjectPanel()
        self.project_panel.table.doubleClicked.connect(self._open_project_output)
        from .tools import PhotometryPanel, ResultsPanel
        self.phot_panel = PhotometryPanel(self)
        self.results_panel = ResultsPanel(self)

        self.docks = {}
        for name, widget, area in (("Header", self.header_panel, Qt.LeftDockWidgetArea),
                                   ("Histogram", hist, Qt.LeftDockWidgetArea),
                                   ("Project", self.project_panel, Qt.LeftDockWidgetArea),
                                   ("Photometry", self.phot_panel, Qt.RightDockWidgetArea),
                                   ("Results", self.results_panel, Qt.RightDockWidgetArea),
                                   ("Show command", self.cmd_panel, Qt.BottomDockWidgetArea)):
            d = QDockWidget(name, self)
            d.setObjectName(name)
            d.setWidget(widget)
            d.setFeatures(QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetMovable)
            self.addDockWidget(area, d)
            self.docks[name] = d
        self.docks["Show command"].setWindowTitle("Commands")
        self._default_layout()

        # menus, grouped by what you want to do
        m = self.menuBar().addMenu("&File")
        m.addAction(self.act_open)
        self.recent_menu = m.addMenu("Open &recent")
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        m.addAction(self.act_compare)
        m.addSeparator()
        m.addAction(self.act_project)
        m.addSeparator()
        m.addAction(self.act_export)
        m.addAction(self.act_export_yaml)
        m.addSeparator()
        m.addAction(self.act_quit)
        e = self.menuBar().addMenu("&Edit")
        e.addAction(self.act_copy_cmd)
        e.addAction(self.act_copy_all)
        e.addSeparator()
        e.addAction(self.act_find)
        e.addSeparator()
        e.addAction(self.act_ai)
        v = self.menuBar().addMenu("&View")
        v.addAction(self.act_display)
        v.addSeparator()
        for a in (self.act_fit, self.act_zoom, self.act_pan):
            v.addAction(a)
        cm = v.addMenu("C&ompare")
        for act in self.mode_actions.values():
            cm.addAction(act)
        cm.addSeparator()
        cm.addAction(self.act_compare)
        v.addSeparator()
        pm = v.addMenu("Pa&nels")
        self.panels_menu = pm
        for d in self.docks.values():
            pm.addAction(d.toggleViewAction())
        v.addAction(self.act_reset)
        v.addSeparator()
        v.addAction(self.act_light)
        v.addAction(tb.toggleViewAction())
        t = self.menuBar().addMenu("&Tools")
        t.addAction(self.act_wizard)
        t.addSeparator()
        for a in (self.act_clean, self.act_solve, self.act_align):
            t.addAction(a)
        t.addSeparator()
        t.addAction(self.act_phot)
        t.addAction(self.act_calmag)
        h = self.menuBar().addMenu("&Help")
        h.addAction(self.act_tutorial)
        h.addAction(self.act_manual)
        h.addAction(self.act_keys)
        h.addSeparator()
        h.addAction(self.act_account)
        h.addAction(self.act_about)

        # status bar: what is open, where the mouse is, what is running, the last command
        sb = self.statusBar()
        self.file_label = QLabel()
        self.file_label.setTextFormat(Qt.PlainText)  # shows file names
        self.file_label.setProperty("role", "muted")
        self.sat_label = QLabel()
        self.sat_label.setProperty("role", "warn")
        self.sat_label.hide()
        self.cursor_label = QLabel()
        self.cursor_label.setProperty("role", "mono")
        self.job_label = QLabel()
        self.job_label.setProperty("role", "muted")
        self.job_bar = QProgressBar(maximumWidth=140, maximumHeight=12, textVisible=False)
        self.job_label.hide()
        self.job_bar.hide()
        self.cmd_button = QToolButton(autoRaise=True)
        self.cmd_button.setProperty("role", "command")
        self.cmd_button.setToolTip("The terminal command for what you just did. Click to see them all.")
        self.cmd_button.clicked.connect(self.toggle_commands)
        self.cmd_button.hide()
        self.theme_button = QToolButton(autoRaise=True)
        self.theme_button.setProperty("role", "flat")
        self.theme_button.clicked.connect(self.act_light.trigger)
        sb.addWidget(self.file_label)
        sb.addWidget(self.sat_label)
        sb.addPermanentWidget(self.cursor_label)
        sb.addPermanentWidget(self.job_label)
        sb.addPermanentWidget(self.job_bar)
        sb.addPermanentWidget(self.cmd_button)
        sb.addPermanentWidget(self.theme_button)
        self._update_theme_button()
        self._update_mode_actions()
        self._placeholder()
        self.show_message("Open a FITS file (Ctrl+O) or drop one onto this window.")

    def _action(self, text, slot, shortcut=None, tip=None, checkable=False) -> QAction:
        act = QAction(text, self, checkable=checkable)
        if shortcut:
            act.setShortcut(QKeySequence(shortcut))
        if tip:
            act.setStatusTip(tip)
            act.setToolTip(f"{tip} ({QKeySequence(shortcut).toString()})" if shortcut else tip)
        if checkable:
            act.toggled.connect(slot)
        else:
            act.triggered.connect(lambda *_: slot())
        self.addAction(act)  # shortcuts work even when the toolbar is hidden
        return act

    def _default_layout(self):
        d = self.docks
        for name in ("Header", "Histogram", "Project"):
            self.addDockWidget(Qt.LeftDockWidgetArea, d[name])
            d[name].setVisible(self.a is not None)  # the welcome page needs no sidebar
        self.tabifyDockWidget(d["Header"], d["Histogram"])
        self.tabifyDockWidget(d["Histogram"], d["Project"])
        self.addDockWidget(Qt.RightDockWidgetArea, d["Photometry"])
        self.addDockWidget(Qt.RightDockWidgetArea, d["Results"])
        self.tabifyDockWidget(d["Photometry"], d["Results"])
        self.addDockWidget(Qt.BottomDockWidgetArea, d["Show command"])
        for name in ("Photometry", "Results", "Show command"):
            d[name].hide()
        d["Header"].raise_()
        self.resizeDocks([d["Header"]], [380], Qt.Horizontal)
        self.resizeDocks([d["Show command"]], [120], Qt.Vertical)

    def reset_layout(self):
        self._default_layout()
        if self.tutorial is not None:
            self.docks["Tutorial"].hide()
        self.toolbar.show()
        self.show_message("Panels back where they started.")

    # ---------------------------------------------------- toolbar helpers --
    def show_message(self, text, ms=0):
        self.statusBar().showMessage(text, ms)

    def show_display_dialog(self):
        self.display_dialog.show()
        self.display_dialog.raise_()
        self.display_dialog.activateWindow()
        return self.display_dialog

    def zoom_fit(self):
        self.nav.home()

    def _nav_mode(self) -> str:
        mode = str(getattr(self.nav.mode, "name", self.nav.mode) or "").lower()
        return "" if mode == "none" else mode

    def toggle_zoom(self, on):
        if on != ("zoom" in self._nav_mode()):
            self.nav.zoom()
        if on:
            self.act_pan.setChecked(False)

    def toggle_pan(self, on):
        if on != ("pan" in self._nav_mode()):
            self.nav.pan()
        if on:
            self.act_zoom.setChecked(False)

    def find_keyword(self):
        self.raise_dock("Header")
        self.header_panel.search.setFocus()
        self.header_panel.search.selectAll()

    def toggle_commands(self):
        d = self.docks["Show command"]
        d.setVisible(d.isHidden())
        if not d.isHidden():
            d.raise_()

    def toggle_theme(self, light: bool):
        want = "light" if light else "dark"
        if theme.current() != want:
            theme.save(want)
            if os.environ.get("FITSKIT_THEME"):
                os.environ["FITSKIT_THEME"] = want
            style_app(QApplication.instance(), want)
        self._update_theme_button()
        self.welcome.refresh()
        if self.a is not None:
            self.redraw()
            self.phot_panel._draw_light_curve()
        else:
            self._placeholder()
        self.show_message(f"{want.capitalize()} theme (remembered for next time).", 4000)

    def _update_theme_button(self):
        light = theme.current() == "light"
        self.theme_button.setText("Dark theme" if light else "Light theme")
        self.theme_button.setToolTip("Switch theme (Ctrl+Shift+L)")

    def _update_mode_actions(self):
        comparing = self.b is not None
        self._mode_sep.setVisible(comparing)
        for key, act in self.tb_mode_actions.items():
            act.setVisible(comparing)
            act.setChecked(key == self.mode)

    @staticmethod
    def _recent_file() -> Path:
        return Path(os.environ.get("FITSKIT_HOME") or Path.home() / ".fitskit") / "recent.json"

    def _remember(self, path):
        import json
        p = str(Path(path).resolve())
        recent = [r for r in self.recent_files() if r != p]
        try:
            f = self._recent_file()
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps([p] + recent[:7]), encoding="utf-8")
        except OSError:
            pass

    def recent_files(self) -> list[str]:
        import json
        try:
            items = json.loads(self._recent_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [p for p in items if isinstance(p, str) and os.path.exists(p)]

    def _fill_recent(self):
        self.recent_menu.clear()
        recent = self.recent_files()
        if not recent:
            a = self.recent_menu.addAction("(nothing yet)")
            a.setEnabled(False)
        for p in recent:
            self.recent_menu.addAction(Path(p).name, lambda p=p: self.open_file(p)).setToolTip(p)

    def show_shortcuts(self):
        rows = []
        for act in (self.act_open, self.act_compare, self.act_export, self.act_display, self.act_fit,
                    self.act_zoom, self.act_pan, self.mode_actions["single"], self.mode_actions["compare"],
                    self.mode_actions["blink"], self.act_find, self.act_copy_cmd, self.act_wizard, self.act_phot,
                    self.act_light, self.act_tutorial):
            rows.append(f"<tr><td style='padding:2px 16px 2px 0'><code>{act.shortcut().toString()}</code></td>"
                        f"<td>{act.text().replace('&', '').rstrip('…')}</td></tr>")
        box = QMessageBox(QMessageBox.NoIcon, "Keyboard shortcuts", "<table>" + "".join(rows) + "</table>",
                          QMessageBox.Close, self)
        box.open()
        self._dialogs.append(box)
        box.finished.connect(lambda *_: self._dialogs.remove(box) if box in self._dialogs else None)
        return box

    def open_manual(self):
        from .. import manual
        try:
            manual.open_manual()
        except FileNotFoundError as e:
            self.show_error("User manual", str(e))

    def show_account(self):
        user = auth.current_user()
        text = (f"Signed in as <b>{html.escape(user.name)}</b><br>{html.escape(user.email)}" if user
                else "Not signed in.")
        box = QMessageBox(QMessageBox.NoIcon, "Account", text, QMessageBox.Close, self)
        out = box.addButton("Sign out", QMessageBox.DestructiveRole)
        out.clicked.connect(self.sign_out)
        box.open()
        self._dialogs.append(box)
        box.finished.connect(lambda *_: self._dialogs.remove(box) if box in self._dialogs else None)
        return box

    def sign_out(self):
        """Forget the sign-in; the window closes unless someone signs in again."""
        from .signin import ensure_signed_in
        auth.logout()
        if not ensure_signed_in(self):
            self.close()

    def show_about(self):
        box = QMessageBox(QMessageBox.NoIcon, "About fitskit",
                          f"<b>fitskit {__version__}</b><br>Look at, calibrate and measure FITS images.<br><br>"
                          "Every action has a matching terminal command: click the command in the status bar, "
                          "or Edit &gt; Copy last command.", QMessageBox.Close, self)
        box.setIconPixmap(app_icon().pixmap(64, 64))
        box.open()
        self._dialogs.append(box)
        box.finished.connect(lambda *_: self._dialogs.remove(box) if box in self._dialogs else None)
        return box

    # ------------------------------------------------------- background jobs --
    def job_started(self, label):
        self.job_label.setText(label)
        self.job_label.show()
        self.job_bar.setRange(0, 0)
        self.job_bar.show()
        for a in self.job_actions:
            a.setEnabled(False)

    def job_progress(self, done, total, msg):
        self.job_bar.setRange(0, max(total, 1))
        self.job_bar.setValue(done)
        if msg:
            self.job_label.setText(msg)

    def job_finished(self):
        if self.jobs.running:
            return
        self.job_label.hide()
        self.job_bar.hide()
        for a in self.job_actions:
            a.setEnabled(True)

    def _placeholder(self, text=None):
        """No file: the welcome page. A file without an image: a note on the canvas."""
        self._artists, self._axes = {}, {}
        self._enable_image_actions(False)
        if self.a is None or text is None:
            self.welcome.refresh()
            self.stack.setCurrentWidget(self.welcome)
            self.file_label.setText("")
            self.sat_label.hide()
            return
        self.stack.setCurrentWidget(self.canvas)
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.set_axis_off()
        ax.text(0.5, 0.5, text, ha="center", va="center", fontsize=13, color=theme.colors()["muted"],
                transform=ax.transAxes)
        self.canvas.draw_idle()

    # ----------------------------------------------------------- commands --
    @property
    def commands(self):
        return self.cmd_panel.commands

    def log(self, cmd, kind=None):
        self.cmd_panel.log(cmd, kind)
        short = cmd if len(cmd) <= 64 else cmd[:61] + "…"
        self.cmd_button.setText(f"› {short}")
        self.cmd_button.show()

    def _display_options(self, f: Loaded):
        d = self.display
        manual = d.scale == "manual"
        return dict(
            hdu=f.hdu if f.hdu != f.default_hdu else None,
            plane=f.plane or None,
            scale=d.scale if d.scale not in ("zscale", "manual") else None,
            stretch=d.stretch if d.stretch != "linear" else None,
            cmap=d.cmap if d.cmap != "gray" else None,
            min=f"{d.vmin:.6g}" if manual else None,
            max=f"{d.vmax:.6g}" if manual else None,
        )

    def preview_command(self, f: Loaded, out) -> str:
        return command("preview", f.path, **self._display_options(f), out=Path(out))

    # -------------------------------------------------------------- files --
    def _open_initial(self, paths, mode="compare"):
        if self.open_file(paths[0]) and len(paths) > 1:
            self.open_comparison(paths[1], mode if mode != "single" else "compare")

    def open_dialog(self):
        start = str(self.a.path.parent) if self.a else os.getcwd()
        paths, _ = QFileDialog.getOpenFileNames(self, "Open FITS file (pick two to compare)", start, FITS_FILTER)
        if paths:
            self._open_initial(paths)

    def compare_dialog(self):
        if self.a is None:
            return self.open_dialog()
        path, _ = QFileDialog.getOpenFileName(self, "Compare with which file?", str(self.a.path.parent), FITS_FILTER)
        if path:
            self.open_comparison(path)

    def open_project_dialog(self):
        folder = QFileDialog.getExistingDirectory(self, "Project folder", os.getcwd())
        if folder:
            self.set_project(Project.create(folder))

    def set_project(self, project: Project | None):
        self.project = project
        self.project_panel.set_project(project)
        if project and self.a is not None:
            self.docks["Project"].raise_()

    def _open_project_output(self, *_):
        p = self.project_panel.selected_output()
        if p and p.exists():
            self.open_file(p)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        self.drop_paths([p for p in paths if os.path.isfile(p)])

    def drop_paths(self, paths):
        if not paths:
            return
        if len(paths) == 1 and self.a is not None and self.mode != "single":
            self.open_comparison(paths[0], self.mode)
        else:
            self._open_initial(paths)

    def _load(self, path):
        try:
            return Loaded(path)
        except Exception as exc:
            QMessageBox.critical(self, "Could not open file", f"{path}\n\n{exc}")
            return None

    def open_file(self, path) -> bool:
        f = self._load(path)
        if f is None:
            return False
        first = self.a is None and not self._sidebar_shown
        self.a, self.b = f, None
        self._remember(f.path)
        if first:  # the sidebar comes in with the first file
            self._sidebar_shown = True
            for name in ("Header", "Histogram", "Project"):
                self.docks[name].show()
            self.docks["Header"].raise_()
        self._set_mode_quiet("single")
        self.setWindowTitle(f"fitskit: {f.name}")
        self.hdu_box.clear()
        self.hdu_box.addItems([f"{h.index}: {h.name} ({h.size_text})" for h in f.hdus])
        self.hdu_box.setCurrentIndex(f.hdu)
        self._update_plane_control()
        self.header_panel.set_header(f.header)
        self.log(command("info", f.path))
        if f.data is not None:
            self.log(command("stats", f.path, hdu=f.hdu if f.hdu != f.default_hdu else None))
        self.cursor_label.setText("")  # don't keep the previous file's pixel value
        self.redraw()
        return True

    def open_comparison(self, path, mode="compare") -> bool:
        if self.a is None:
            return self.open_file(path)
        f = self._load(path)
        if f is None:
            return False
        if f.data is None:
            QMessageBox.warning(self, "Compare", f"{f.name} has no image to compare.")
            return False
        self.b = f
        self.set_mode(mode)
        return True

    def select_hdu(self, k: int):
        if self.a is None:
            return
        self.a.select_hdu(k)
        self._update_plane_control()
        self.header_panel.set_header(self.a.header)
        if self.a.data is not None:
            self.log(command("stats", self.a.path, hdu=k))
        self.redraw()

    def _update_plane_control(self):
        n = core.n_planes(self.a.data) if self.a and self.a.data is not None else 1
        self.plane_spin.blockSignals(True)
        self.plane_spin.setRange(0, max(0, n - 1))
        self.plane_spin.setValue(0)
        self.plane_spin.blockSignals(False)
        self.display_dialog.show_rows(hdus=len(self.a.hdus) if self.a else 1, planes=n)

    def _on_plane(self, p):
        if self.a is None or self.a.data is None:
            return
        self.a.set_plane(p)
        self.redraw()
        self.log(self.preview_command(self.a, self.a.path.with_suffix(".png")), kind="display")

    # ------------------------------------------------------------- header --
    def _on_search(self):
        self.search_timer.start()

    def _log_search(self):
        self.search_timer.stop()
        q = self.header_panel.search.text().strip()
        if self.a is not None and q and core.find_keywords(self.a.header, q):
            self.log(command("header", self.a.path, find=q, hdu=self.a.hdu or None), kind="search")

    def _on_keyword(self, key):
        if explain_keyword(key) is not None:
            self.log(command("explain", key), kind="explain")

    # ------------------------------------------------------------ display --
    def _read_display_widgets(self):
        self.display.scale = self.scale_box.currentText()
        self.display.stretch = self.stretch_box.currentText()
        self.display.cmap = self.cmap_box.currentText()

    def _on_display_change(self, *_):
        self._read_display_widgets()
        if self.display.scale == "manual":
            return self.apply_manual()
        self.redraw()
        self._log_display()

    def _log_display(self):
        if self.a is not None and self.a.data is not None:
            self.log(self.preview_command(self.a, self.a.path.with_suffix(".png")), kind="display")

    def apply_manual(self):
        try:
            lo, hi = float(self.min_edit.text()), float(self.max_edit.text())
        except ValueError:
            QMessageBox.warning(self, "Manual scale", "Enter numbers for Min and Max.")
            return
        if hi <= lo:
            QMessageBox.warning(self, "Manual scale", "Max must be bigger than Min.")
            return
        self.display.vmin, self.display.vmax = lo, hi
        self.display.scale = "manual"
        self.scale_box.setCurrentText("manual")
        self.redraw()
        self._log_display()

    def set_display(self, scale=None, stretch=None, cmap=None):
        """Change the display from code (tests, tutorial mode)."""
        if scale:
            self.scale_box.setCurrentText(scale)
        if stretch:
            self.stretch_box.setCurrentText(stretch)
        if cmap:
            self.cmap_box.setCurrentText(cmap)
        self._on_display_change()

    def redraw(self):
        self.blink_timer.stop()
        if self.a is None:
            return self._placeholder()
        if self.a.data is None:
            self._draw_hist()
            return self._placeholder(f"HDU {self.a.hdu} has no image data")
        mode = self.mode if self.b is not None else "single"
        self._artists, self._axes, (lo, hi) = draw_images(
            self.fig, self.a.img, self.display, self.b.img if self.b else None, mode,
            self.a.name if self.b is not None and mode != "single" else "", self.b.name if self.b else "", colors=(theme.colors()["star"], theme.colors()["blue"]))
        # draw_images ran tight_layout once, which turns the engine off; keep it on so a resize
        # (e.g. 125% scaling on Windows) re-fits the axis labels
        self.fig.set_layout_engine("tight")
        self.fig.set_facecolor(theme.colors()["bg"])
        self.display.vmin, self.display.vmax = lo, hi
        self.min_edit.setText(f"{lo:.6g}")
        self.max_edit.setText(f"{hi:.6g}")
        self._overlay = []
        self.draw_overlays()
        self._draw_hist()
        self.stack.setCurrentWidget(self.canvas)
        self._enable_image_actions(True)
        self._show_file_status()
        if mode == "blink":
            self._blink_b = False
            self.blink_timer.start(self.blink_ms.value())

    def _enable_image_actions(self, on: bool):
        """Image tools are greyed out until there is an image to use them on."""
        for a in (self.act_fit, self.act_zoom, self.act_pan, self.act_export, self.act_compare):
            a.setEnabled(on)

    def _show_file_status(self):
        f = self.a
        shape = "×".join(str(n) for n in reversed(f.img.shape)) if f.img is not None else ""
        bits = {8: "8-bit", 16: "16-bit", 32: "32-bit", -32: "32-bit float", -64: "64-bit float"}.get(
            f.header.get("BITPIX") if f.header is not None else None, "")
        parts = [f.name, shape, bits]
        if self.b is not None and self.mode != "single":
            parts[0] = f"A: {f.name}   B: {self.b.name}"
        self.file_label.setText("   ·   ".join(p for p in parts if p))
        full = status_text(f.name, f.stats)
        self.file_label.setToolTip(full.replace("   ", "\n"))
        warn = full.split("⚠", 1)[1].strip() if "⚠" in full else ""
        self.sat_label.setText(f"⚠ {warn}" if warn else "")
        self.sat_label.setVisible(bool(warn))
        self.statusBar().clearMessage()

    def _draw_hist(self):
        if self.a is None or self.a.data is None:
            self.hist_ax.clear()
            self.hist_canvas.draw_idle()
            return
        c = theme.colors()
        images = [(self.a.img, self.a.name, c["star"])]
        if self.b is not None and self.mode != "single":
            images.append((self.b.img, self.b.name, c["blue"]))
        self.hist_fig.set_facecolor(c["bg"])
        self.hist_ax.set_facecolor(c["bg"])
        draw_histogram(self.hist_ax, images, self.display.vmin, self.display.vmax, self.display.scale,
                       band=(c["ink"], c["muted"]))
        with warnings.catch_warnings():  # a very narrow panel can't fit the labels; that's fine
            warnings.simplefilter("ignore", UserWarning)
            self.hist_fig.tight_layout()
        self.hist_canvas.draw_idle()

    # ------------------------------------------------------ compare/blink --
    def _set_mode_quiet(self, mode):
        self.mode = mode
        self.mode_actions[mode].setChecked(True)
        self._update_mode_actions()

    def _on_mode(self, mode):
        if mode != "single" and self.b is None:
            self._set_mode_quiet("single")
            if self.a is not None:
                self.compare_dialog()
            return
        self.set_mode(mode)

    def set_mode(self, mode):
        if mode not in MODES:
            raise ValueError(mode)
        if mode != "single" and self.b is None:
            raise ValueError("open a second file before comparing")
        self._set_mode_quiet(mode)
        self.redraw()
        if mode == "single":
            self.log(command("gui", self.a.path), kind="mode")
        else:
            self.log(command("gui", self.a.path, self.b.path, **{mode: True}), kind="mode")

    def blink_step(self):
        if self.mode != "blink" or "b" not in self._artists:
            self.blink_timer.stop()
            return
        self._blink_b = not self._blink_b
        self._artists["a"].set_visible(not self._blink_b)
        self._artists["b"].set_visible(self._blink_b)
        c = theme.colors()
        f, color, label = (self.b, c["blue"], "B") if self._blink_b else (self.a, c["star"], "A")
        ax = self._axes["a"]
        ax.set_title(f"{label}: {f.name}", color=color, fontsize=10)
        self.canvas.draw_idle()

    def _on_motion(self, event):
        if self.a is None or self.a.data is None or event.inaxes is None or event.xdata is None:
            self.cursor_label.setText("")
            return
        x, y = int(round(event.xdata)), int(round(event.ydata))
        shown = self.b if (self.mode == "blink" and self._blink_b) else self.a
        if self.mode == "compare" and event.inaxes is self._axes.get("b"):
            shown = self.b
        other = None
        if self.mode == "compare" and self.b is not None:
            other = (self.b if shown is self.a else self.a).img
        self.cursor_label.setText(cursor_text(shown.img, x, y, shown.wcs, other))

    # ------------------------------------------------------------- export --
    def export_dialog(self):
        if self.a is None or self.a.data is None:
            return
        out, _ = QFileDialog.getSaveFileName(self, "Export image as PNG",
                                             str(self.a.path.with_suffix(".png")), "PNG (*.png)")
        if out:
            self.export_png(out)

    def export_png(self, out) -> Path:
        d = self.display
        written = core.save_preview(self.a.path, out, hdu=self.a.hdu, plane=self.a.plane, cmap=d.cmap,
                                    scale=d.scale, stretch=d.stretch,
                                    vmin=d.vmin if d.scale == "manual" else None,
                                    vmax=d.vmax if d.scale == "manual" else None)
        self.log(self.preview_command(self.a, out))
        self.show_message(f"Saved {written}", 8000)
        return written

    # ------------------------------------------------------------- wizard --
    def open_wizard(self):
        from .wizard import CalibrationWizard

        self._wizard = CalibrationWizard(self, project=self.project)
        self._wizard.show()
        return self._wizard

    def on_wizard_step(self, result, cmd, project):
        """Called by the wizard after each step: log the command, refresh the project panel."""
        self.log(cmd)
        self.results_panel.set_result(result)
        if project is not self.project:
            self.set_project(project)
        else:
            self.project_panel.refresh()

    # -------------------------------------------------------- phase 3 tools --
    def raise_dock(self, name):
        d = self.docks[name]
        d.show()
        d.raise_()
        if name not in self._sized and name in ("Photometry", "Results", "Tutorial"):
            self._sized.add(name)  # a sensible width the first time; after that it's the user's
            self.resizeDocks([d], [400], Qt.Horizontal)

    def draw_overlays(self):
        """Star apertures from the photometry panel, on top of the image."""
        for art in self._overlay:
            try:
                art.remove()
            except (ValueError, NotImplementedError, AttributeError):
                pass
        self._overlay = []
        if self.a is not None and self.a.data is not None and "a" in self._axes:
            for ax in {id(v): v for v in self._axes.values()}.values():
                self._overlay += self.phot_panel.draw_on(ax)
        self.canvas.draw_idle()

    def _on_click(self, event):
        if not self.phot_panel.adding or event.inaxes is None or event.xdata is None or event.button != 1:
            return
        if self._nav_mode():  # zoom or pan is on
            return
        self.phot_panel.add_star(event.xdata, event.ydata)

    def ensure_project(self) -> Project | None:
        """The project new files go into; asks for a folder the first time."""
        if self.project is None:
            folder = QFileDialog.getExistingDirectory(
                self, "Choose or make a project folder (results go in its output/ folder)", os.getcwd())
            if not folder:
                return None
            self.set_project(Project.create(folder))
        return self.project

    def show_error(self, title, msg):
        """A non-blocking error box with an Explain button (uses the AI helper when it is on)."""
        from ..explain import ai

        ai.save_last_error(f"fitskit gui: {title}", msg)
        self.last_error = msg
        self.show_message(f"{title}: {msg}", 10000)
        box = QMessageBox(QMessageBox.Warning, title, msg, QMessageBox.Ok, self)
        explain = box.addButton("Explain…", QMessageBox.HelpRole)
        explain.clicked.connect(lambda: self.results_panel.ask(ai.error_prompt(f"fitskit gui: {title}", msg),
                                                               "About this error"))
        box.open()
        self._dialogs.append(box)
        box.finished.connect(lambda *_: self._dialogs.remove(box) if box in self._dialogs else None)
        return box

    def step_finished(self, result, cmd):
        """Every tool step ends here: log the command, refresh the project, show the numbers."""
        self.log(cmd)
        self.project_panel.refresh()
        self.results_panel.set_result(result)
        if self.docks["Photometry"].isHidden() or result.step != "phot":
            self.raise_dock("Results")

    def clean_current(self):
        from ..pipeline import run_clean

        if self.a is None:
            return self.open_dialog()
        project = self.ensure_project()
        if project is None:
            return None
        src = self.a.path

        def done(out):
            result, cmd = out
            self.step_finished(result, cmd)
            if self.open_file(src):
                self.open_comparison(result.output, "compare")

        return self.jobs.run(f"Cleaning cosmic rays in {src.name}",
                             lambda pr: run_clean(src, project=project, progress=pr, source="gui"), done)

    def solve_current(self, solver=None):
        from ..core.solve import KEY_ENV
        from ..pipeline import run_solve
        from .tools import solve_key_help

        if self.a is None:
            return self.open_dialog()
        if solver is None and not os.environ.get(KEY_ENV):
            box = solve_key_help(self)
            self._dialogs.append(box)
            return box
        project = self.ensure_project()
        if project is None:
            return None
        src = self.a.path

        def done(out):
            result, cmd = out
            self.step_finished(result, cmd)
            self.open_file(result.output)

        return self.jobs.run(f"Plate solving {src.name}",
                             lambda pr: run_solve(src, project=project, solver=solver, progress=pr, source="gui"),
                             done)

    def align_dialog(self):
        start = str(self.project.output if self.project else os.getcwd())
        paths, _ = QFileDialog.getOpenFileNames(self, "Frames to align (the first is the reference)", start,
                                                FITS_FILTER)
        if len(paths) >= 2:
            self.align([Path(p) for p in paths])

    def align(self, paths):
        from ..pipeline import run_align

        project = self.ensure_project()
        if project is None:
            return None

        def done(out):
            results, cmd = out
            for r in results:
                self.step_finished(r, cmd)
            if self.open_file(results[0].output) and len(results) > 1:
                self.open_comparison(results[1].output, "blink")

        return self.jobs.run("Aligning frames", lambda pr: run_align(list(paths), project=project, progress=pr,
                                                                     source="gui"), done)

    def export_pipeline_dialog(self):
        if self.project is None or not self.project.steps:
            return self.show_error("Export session", "Nothing to export yet: open a project and run some steps.")
        out, _ = QFileDialog.getSaveFileName(self, "Save the session as a pipeline",
                                             str(self.project.folder / "pipeline.yaml"), "YAML (*.yaml *.yml)")
        if out:
            self.export_pipeline(out)

    def export_pipeline(self, out) -> Path:
        from ..runner import config_from_log, write_config

        out = Path(out)
        cfg = config_from_log(self.project, relative_to=out.parent)
        written = write_config(cfg, out)
        self.log(command("replay", self.project.log_path, save=out))
        self.show_message(f"Saved {written}. Run it with: fitskit run {written.name}", 10000)
        return written

    def open_tutorial(self):
        """Help > Tutorial: lessons in a panel on the right, using the practice data."""
        from .tutorial import TutorialPanel

        if self.tutorial is None:
            self.tutorial = TutorialPanel(self)
            d = QDockWidget("Tutorial", self)
            d.setObjectName("Tutorial")
            d.setWidget(self.tutorial)
            self.addDockWidget(Qt.RightDockWidgetArea, d)
            self.docks["Tutorial"] = d
        else:
            self.tutorial.go(self.tutorial.index)
        self.raise_dock("Tutorial")
        return self.tutorial

    def open_ai_settings(self):
        from .tools import AISettingsDialog

        dlg = AISettingsDialog(self)
        dlg.open()
        self._dialogs.append(dlg)
        dlg.finished.connect(lambda *_: self._dialogs.remove(dlg) if dlg in self._dialogs else None)
        return dlg

    def explain_keyword_ai(self, key, value, comment):
        from ..explain import ai

        glossary = explain_keyword(key)
        self.log(command("explain", key, ai=True), kind="explain")
        return self.results_panel.ask(ai.keyword_prompt(key, value, comment, glossary), f"About {key}",
                                      fallback=f"{key}: {glossary}" if glossary else None)

    def closeEvent(self, e):
        self.blink_timer.stop()
        if self.tutorial is not None:
            self.tutorial.timer.stop()
        super().closeEvent(e)


def make_app():
    first = QApplication.instance() is None
    app = QApplication.instance() or QApplication([])
    app.setApplicationName("fitskit")
    app.setWindowIcon(app_icon())
    if first or not app.property("fitskit_themed"):
        style_app(app)
        app.setProperty("fitskit_themed", True)
    return app


def style_app(app, name: str | None = None) -> str:
    """The theme's stylesheet plus fitskit's few extra roles."""
    return theme.apply_qt(app, name, EXTRA_QSS)


def run(paths=(), mode: str = "single", wizard: bool = False, tutorial: bool = False):
    app = make_app()
    from .signin import ensure_signed_in
    if not ensure_signed_in():  # an account is required to use fitskit
        return
    app.aboutToQuit.connect(auth.end_run_session)
    w = MainWindow(paths, mode)
    w.show()
    if wizard:
        QTimer.singleShot(0, w.open_wizard)
    if tutorial:
        QTimer.singleShot(0, w.open_tutorial)
    app.exec()
