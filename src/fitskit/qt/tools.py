"""Phase 3 parts of the window app: photometry panel, results + AI helper panel, AI settings.

Long jobs (cleaning, solving, photometry, AI questions) run in a worker thread so the
window never freezes. Every finished step logs its fitskit command, like the rest of the app.
"""

from __future__ import annotations

import html
import os
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from matplotlib.patches import Circle
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMessageBox, QProgressDialog, QPushButton, QRadioButton, QTableWidget, QTableWidgetItem,
    QTextBrowser, QToolButton, QVBoxLayout, QWidget, QMenu,
)

from ..explain import ai
from .worker import start

from .. import theme


def _c(name: str) -> str:
    return theme.colors()[name]


class Jobs:
    """Runs fn(progress) off the GUI thread with a progress dialog. sync=True runs it here (tests)."""

    def __init__(self, window):
        self.window = window
        self.sync = False
        self._threads = []

    @property
    def running(self) -> bool:
        return bool(self._threads)

    def run(self, label: str, fn, on_done, on_failed=None, quiet: bool = False):
        """Progress shows in the window's status bar (or a small dialog for windows without one)."""
        on_failed = on_failed or (lambda msg: self.window.show_error(label, msg))
        if self.sync:
            try:
                result = fn(None)
            except (ValueError, FileNotFoundError, ai.AIError) as e:
                return on_failed(str(e))
            return on_done(result)
        w = self.window
        in_bar = not quiet and hasattr(w, "job_started")
        dlg = None
        if in_bar:
            w.job_started(label)
        elif not quiet:
            dlg = QProgressDialog(label, None, 0, 0, w)
            dlg.setWindowTitle("fitskit")
            dlg.setWindowModality(Qt.WindowModal)
            dlg.setMinimumDuration(300)
            dlg.setMinimumWidth(420)

        def progress(done, total, msg):
            if in_bar:
                w.job_progress(done, total, msg)
            elif dlg is not None:
                dlg.setMaximum(max(total, 1))
                dlg.setValue(done)
                dlg.setLabelText(msg)

        def finish(handler, value):
            if dlg is not None:
                dlg.reset()
                dlg.deleteLater()
            handler(value)

        holder = []

        def ended():
            if holder and holder[0] in self._threads:
                self._threads.remove(holder[0])
            if in_bar:
                w.job_finished()

        thread = start(w, fn, progress, lambda r: finish(on_done, r), lambda m: finish(on_failed, m), ended)
        holder.append(thread)
        self._threads.append(thread)
        return thread


# ----------------------------------------------------------- results + AI --

class ResultsPanel(QWidget):
    """The last step's numbers with plain meanings (always offline), plus the optional AI helper."""

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self.last = None  # (step, numbers, warnings)
        self.answers: list[str] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        lay.addWidget(self.view, 1)
        top = QHBoxLayout()
        self.status = QLabel()
        self.status.setProperty("role", "muted")
        top.addWidget(self.status, 1)
        b = QToolButton(text="Settings…", autoRaise=True)
        b.clicked.connect(window.open_ai_settings)
        top.addWidget(b)
        lay.addLayout(top)
        self.ai_box = QWidget()
        ai_lay = QVBoxLayout(self.ai_box)
        ai_lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.explain_button = QPushButton("Explain last step with AI")
        self.explain_button.setEnabled(False)
        self.explain_button.clicked.connect(self.explain_last)
        row.addWidget(self.explain_button)
        row.addStretch(1)
        ai_lay.addLayout(row)
        ask = QHBoxLayout()
        self.question = QLineEdit(placeholderText="Ask about this image, e.g. why is the sky so bright?")
        self.question.returnPressed.connect(self.ask_question)
        ask.addWidget(self.question, 1)
        self.ask_button = QPushButton("Ask")
        self.ask_button.clicked.connect(self.ask_question)
        ask.addWidget(self.ask_button)
        ai_lay.addLayout(ask)
        note = QLabel("Only text is sent (header, numbers, messages), never pixels.")
        note.setProperty("role", "muted")
        note.setWordWrap(True)
        ai_lay.addWidget(note)
        lay.addWidget(self.ai_box)
        self.refresh_status()
        self.view.setHtml(f"<p style='color:{_c('muted')}'>Results of cleaning, solving, aligning and photometry "
                          "appear here, with what each number means.</p>")

    def refresh_status(self):
        s = ai.load_settings()
        text = {"off": "AI helper: off", "ollama": f"AI helper: Ollama ({s['ollama_model']})",
                "gemini": f"AI helper: Gemini ({s['gemini_model']})", "fake": "AI helper: demo"}
        self.status.setText(text.get(s["ai"], s["ai"]))
        self.ai_box.setVisible(s["ai"] != "off")  # nothing about asking an AI unless it is on
        hp = getattr(self.window, "header_panel", None)
        if hp is not None:
            hp.update_ai()

    def set_result(self, result):
        from ..pipeline import EXPLAIN

        self.last = (result.step, dict(result.numbers), list(result.warnings))
        rows = "".join(
            f"<tr><td><b>{html.escape(k.replace('_', ' '))}</b></td>"
            f"<td align='right'>{html.escape(f'{v:.4g}' if isinstance(v, float) else str(v))}</td>"
            f"<td style='color:{_c('muted')}'>{html.escape(EXPLAIN.get(k, ''))}</td></tr>"
            for k, v in result.numbers.items())
        warn = "".join(f"<p style='color:{_c('warn')}'>Warning: {html.escape(w)}</p>" for w in result.warnings)
        self.view.setHtml(f"<h3>{html.escape(result.step)}: {html.escape(Path(result.output).name)}</h3>"
                          f"<table cellspacing='4'>{rows}</table>{warn}")
        self.explain_button.setEnabled(True)

    # -------------------------------------------------------------- asking --
    def _show_answer(self, title, text, color=None):
        color = _c(color or "star") if (color or "star") in theme.TOKENS else color
        self.answers.append(text)
        self.view.append(f"<hr><p><b style='color:{color}'>{html.escape(title)}</b><br>"
                         f"{html.escape(text).replace(chr(10), '<br>')}</p>")

    def ask(self, prompt: str, title: str = "AI explanation", fallback: str | None = None):
        """Ask the AI helper in the background; when it's off, say how to turn it on."""
        self.window.raise_dock("Results")
        settings = ai.load_settings()
        if not ai.enabled(settings):
            if fallback:
                self._show_answer("Glossary", fallback, "blue")
            self._show_answer("AI helper is off",
                              "Turn it on in Edit > AI helper settings: Ollama runs free on this computer, "
                              "or use your own free Gemini key (GEMINI_API_KEY).", "muted")
            return None
        self.ask_button.setEnabled(False)
        self.window.statusBar().showMessage(f"Asking the AI helper ({settings['ai']})…")

        def done(answer):
            self.ask_button.setEnabled(True)
            self._show_answer(f"{title} ({settings['ai']}, may be wrong: check it)", answer)

        def failed(msg):
            self.ask_button.setEnabled(True)
            self._show_answer("AI helper unavailable", msg, "warn")

        return self.window.jobs.run("Asking the AI helper", lambda pr: ai.ask(prompt, settings), done, failed,
                                    quiet=True)

    def explain_last(self):
        if self.last:
            from ..pipeline import EXPLAIN
            step, numbers, warnings = self.last
            self.ask(ai.result_prompt(step, numbers, warnings, EXPLAIN), f"About the {step} step")

    def ask_question(self):
        q = self.question.text().strip()
        if not q:
            return
        a = self.window.a
        header = ai.header_summary(a.header) if a is not None and a.header is not None else ""
        stats = {k: v for k, v in (a.stats if a is not None else {}).items()
                 if isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool)}
        stats = {k: float(v) if isinstance(v, (float, np.floating)) else int(v) for k, v in stats.items()}
        self._show_answer("You asked", q, "black")
        self.question.clear()
        self.ask(ai.question_prompt(q, header, stats), "Answer")


class AISettingsDialog(QDialog):
    """Off / Ollama / Gemini. Keys are never stored: Gemini reads GEMINI_API_KEY."""

    LABELS = {"off": "Off", "ollama": "Ollama (free, runs on this computer)",
              "gemini": "Gemini (your own free key)"}

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle("AI helper settings")
        s = ai.load_settings()
        lay = QVBoxLayout(self)
        intro = QLabel("The AI helper explains header keywords, results and errors in plain words. "
                       "It only ever sends text (never pixels), and it can be wrong. Free options only:")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        form = QFormLayout()
        self.provider = QComboBox()
        for k, label in self.LABELS.items():
            self.provider.addItem(label, k)
        self.provider.setCurrentIndex(max(0, self.provider.findData(s["ai"])))
        form.addRow("Helper", self.provider)
        self.ollama_model = QLineEdit(s["ollama_model"])
        self.ollama_host = QLineEdit(s["ollama_host"])
        form.addRow("Ollama model", self.ollama_model)
        form.addRow("Ollama address", self.ollama_host)
        self.gemini_model = QLineEdit(s["gemini_model"])
        form.addRow("Gemini model", self.gemini_model)
        has_key = bool(os.environ.get("GEMINI_API_KEY"))
        self.key_label = QLabel("GEMINI_API_KEY is set." if has_key else
                                "GEMINI_API_KEY is not set. Get a free key at https://aistudio.google.com, then "
                                "in a terminal: setx GEMINI_API_KEY yourkey and restart fitskit. "
                                "fitskit never saves the key.")
        self.key_label.setWordWrap(True)
        form.addRow("Gemini key", self.key_label)
        lay.addLayout(form)
        self.test_result = QLabel()
        self.test_result.setWordWrap(True)
        lay.addWidget(self.test_result)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        test = buttons.addButton("Test", QDialogButtonBox.ActionRole)
        test.clicked.connect(self.test)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def values(self) -> dict:
        return {"ai": self.provider.currentData(), "ollama_model": self.ollama_model.text().strip() or None,
                "ollama_host": self.ollama_host.text().strip() or None,
                "gemini_model": self.gemini_model.text().strip() or None}

    def save(self):
        ai.save_settings(**self.values())
        self.window.results_panel.refresh_status()
        self.window.log(f"fitskit ai use {self.values()['ai']}")
        self.accept()

    def test(self):
        settings = dict(ai.load_settings(), **{k: v for k, v in self.values().items() if v})
        if not ai.enabled(settings):
            self.test_result.setText("The helper is off: nothing to test.")
            return
        self.test_result.setText("Asking…")
        self.window.jobs.run("Testing the AI helper", lambda pr: ai.ask("In one sentence, what is a FITS file?",
                                                                         settings),
                             lambda a: self.test_result.setText(f"Works: {a}"),
                             lambda m: self.test_result.setText(f"Not working: {m}"), quiet=True)


def solve_key_help(parent) -> QMessageBox:
    from ..core.solve import KEY_ENV

    box = QMessageBox(QMessageBox.Information, "Plate solving needs a key",
                      "Plate solving uses astrometry.net, which is free but needs your own key.\n\n"
                      "1. Sign in at https://nova.astrometry.net and open 'API' to copy your key.\n"
                      f"2. In a terminal run:  setx {KEY_ENV} yourkey\n"
                      "3. Close and reopen fitskit.\n\n"
                      "Only a list of star positions is sent, never the image. fitskit never saves the key.",
                      QMessageBox.Ok, parent)
    box.open()
    return box


# ------------------------------------------------------------- photometry --

PHOT_COLUMNS = ["File", "Star", "x", "y", "RA", "Dec", "mag", "error", "FWHM", "SNR", "Flag"]


class RealMagDialog(QDialog):
    """Choose the frames and where the stars of known brightness come from."""

    def __init__(self, parent, current: Path | None, start_dir: str):
        super().__init__(parent)
        self.setWindowTitle("Real magnitudes")
        self.paths: list[Path] = [current] if current else []
        self.start_dir = start_dir
        lay = QVBoxLayout(self)
        intro = QLabel("Your clicked stars get real magnitudes by comparing them with stars of known brightness "
                       "in the same frames. Stars that disagree with the others are left out.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        row = QHBoxLayout()
        self.frames_label = QLabel()
        self.frames_label.setTextFormat(Qt.PlainText)
        row.addWidget(self.frames_label, 1)
        b = QPushButton("Choose frames…")
        b.clicked.connect(self.choose_frames)
        row.addWidget(b)
        lay.addLayout(row)
        self.own = QRadioButton("My list of known stars (CSV: name, ra, dec or x, y, mag)")
        self.own.setChecked(True)
        lay.addWidget(self.own)
        row = QHBoxLayout()
        self.ref = QLineEdit()
        self.ref.setPlaceholderText("references.csv")
        row.addWidget(self.ref, 1)
        b = QPushButton("Browse…")
        b.clicked.connect(self.choose_ref)
        row.addWidget(b)
        lay.addLayout(row)
        self.catalog = QRadioButton("APASS catalogue online (the frame must have sky coordinates; "
                                    "only its centre and size are sent)")
        lay.addWidget(self.catalog)
        row = QHBoxLayout()
        row.addWidget(QLabel("Band"))
        self.band = QComboBox()
        self.band.addItems(["from the FILTER keyword", "B", "V", "R", "I", "g", "r", "i"])
        row.addWidget(self.band)
        row.addStretch(1)
        lay.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self._show_frames()

    def _show_frames(self):
        n = len(self.paths)
        self.frames_label.setText("No frames chosen" if n == 0 else
                                  (self.paths[0].name if n == 1 else f"{n} frames ({self.paths[0].name} …)"))

    def choose_frames(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Frames to measure", self.start_dir,
                                                "FITS files (*.fits *.fit *.fts);;All files (*)")
        if paths:
            self.paths = [Path(p) for p in paths]
            self._show_frames()

    def choose_ref(self):
        p, _ = QFileDialog.getOpenFileName(self, "List of known stars", self.start_dir, "CSV (*.csv);;All files (*)")
        if p:
            self.ref.setText(p)

    def ref_path(self) -> Path | None:
        return Path(self.ref.text().strip()) if self.own.isChecked() and self.ref.text().strip() else None

    def band_value(self) -> str | None:
        return None if self.band.currentIndex() == 0 else self.band.currentText()

    def problem(self) -> str | None:
        if not self.paths:
            return "Choose the frames to measure."
        if self.own.isChecked():
            p = self.ref_path()
            if p is None or not p.exists():
                return "Choose your CSV of known stars, or pick the APASS catalogue."
        return None

    def _ok(self):
        msg = self.problem()
        if msg:
            QMessageBox.warning(self, "Real magnitudes", msg)
            return
        self.accept()


class PhotometryPanel(QWidget):
    """Click stars on the image, measure them, see the table and a light curve."""

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self.positions: list[tuple[float, float]] = []
        self.rows: list[dict] = []
        self.last_csv: Path | None = None
        self.calibrated = False  # True when the table shows real (zero-pointed) magnitudes
        self._overlay = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        help_ = QLabel("Turn on Add stars and click stars on the image (they snap to the centre), then Measure. "
                       "The circle is the aperture; the dashed ring is where the sky is measured.")
        help_.setWordWrap(True)
        help_.setProperty("role", "muted")
        lay.addWidget(help_)
        row = QHBoxLayout()
        self.add_button = QPushButton("Add stars", checkable=True)
        self.add_button.setToolTip("While this is on, clicking the image adds a star")
        row.addWidget(self.add_button)
        measure = QPushButton("Measure")
        measure.setDefault(True)
        measure.setToolTip("Measure the clicked stars in this image")
        measure.clicked.connect(self.measure_current)
        row.addWidget(measure)
        more = QToolButton(text="More ▾", popupMode=QToolButton.InstantPopup)
        menu = QMenu(more)
        for label, fn, tip in (
                ("Measure several frames…", self.measure_dialog,
                 "Same pixel positions in every frame: use aligned frames (Tools > Align frames)"),
                ("Real magnitudes…", self.real_magnitudes_dialog,
                 "Compare with stars of known brightness (your list or the APASS catalogue)"),
                (None, None, None),
                ("Aperture radius…", self.radius_dialog, "Default: twice each star's width"),
                ("Remove selected star", self.remove_selected, ""), ("Clear all stars", self.clear, ""),
                (None, None, None),
                ("Save CSV…", self.save_csv, "")):
            if label is None:
                menu.addSeparator()
                continue
            act = menu.addAction(label, fn)
            act.setToolTip(tip)
        menu.setToolTipsVisible(True)
        more.setMenu(menu)
        self.more_menu = menu
        row.addWidget(more)
        row.addStretch(1)
        self.radius_label = QLabel()
        self.radius_label.setProperty("role", "muted")
        row.addWidget(self.radius_label)
        lay.addLayout(row)
        self.radius = QDoubleSpinBox(minimum=0, maximum=100, decimals=1, singleStep=0.5, value=0)
        self.radius.setSpecialValueText("auto (2×FWHM)")
        self.radius.setToolTip("Aperture radius in pixels; auto = twice the star's width")
        self.radius.valueChanged.connect(lambda _: (self._show_radius(), self.window.draw_overlays()))
        self._show_radius()
        self.table = QTableWidget(0, len(PHOT_COLUMNS))
        self.table.setHorizontalHeaderLabels(PHOT_COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        lay.addWidget(self.table, 2)
        self.fig = Figure(figsize=(5, 2.4), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.canvas.setMinimumHeight(170)
        lay.addWidget(self.canvas, 1)
        self._draw_light_curve()

    @property
    def adding(self) -> bool:
        return self.add_button.isChecked()

    def _show_radius(self):
        v = self.radius.value()
        self.radius_label.setText(f"radius {v:g} px" if v > 0 else "radius auto")

    def radius_dialog(self):
        """A small popup for the aperture radius (0 = auto)."""
        dlg = QDialog(self)
        dlg.setWindowTitle("Aperture radius")
        form = QFormLayout(dlg)
        spin = QDoubleSpinBox(minimum=0, maximum=100, decimals=1, singleStep=0.5, value=self.radius.value())
        spin.setSpecialValueText("auto (2×FWHM)")
        form.addRow("Radius (pixels)", spin)
        note = QLabel("Auto uses twice each star's width (FWHM). Use one radius for every star when comparing.")
        note.setWordWrap(True)
        note.setProperty("role", "muted")
        form.addRow(note)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        form.addRow(buttons)
        dlg.accepted.connect(lambda: self.radius.setValue(spin.value()))
        dlg.open()
        self._radius_dlg = dlg
        return dlg

    # -------------------------------------------------------------- stars --
    def add_star(self, x: float, y: float, recentre: bool = True):
        a = self.window.a
        if a is None or a.data is None:
            return None
        flag = ""
        if recentre:
            from ..core.phot import _centroid
            nx, ny, flag = _centroid(np.asarray(a.img, dtype=float), x, y)
            if not flag:
                x, y = nx, ny
        self.positions.append((float(x), float(y)))
        self.rows = []
        self._fill_table()
        self.window.draw_overlays()
        self.window.statusBar().showMessage(f"Star {len(self.positions)} at ({x:.1f}, {y:.1f})"
                                            + (f": {flag}" if flag else ""))
        return x, y

    def remove_selected(self):
        rows = sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True)
        stars = {int(self.table.item(r, 1).text()) for r in rows if self.table.item(r, 1)}
        if not stars and self.positions:
            stars = {len(self.positions)}
        self.positions = [p for i, p in enumerate(self.positions, 1) if i not in stars]
        self.rows = []
        self._fill_table()
        self.window.draw_overlays()

    def clear(self):
        self.positions, self.rows = [], []
        self._fill_table()
        self.window.draw_overlays()

    def _radius_for(self, i: int) -> float:
        if self.radius.value() > 0:
            return self.radius.value()
        for r in self.rows:
            if int(r["star"]) == i and r.get("radius"):
                return float(r["radius"])
        return 10.0

    def draw_on(self, ax):
        """Draw the apertures on an image axes (called after every redraw)."""
        artists = []
        ax.set_autoscale_on(False)  # circles near the edge must not zoom the image out
        for i, (x, y) in enumerate(self.positions, 1):
            r = self._radius_for(i)
            artists.append(ax.add_patch(Circle((x, y), r, fill=False, color=_c("star"), lw=1.2)))
            for rr in (r + 3, r + 8):
                artists.append(ax.add_patch(Circle((x, y), rr, fill=False, color=_c("star"), lw=0.7, ls="--",
                                                   alpha=0.7)))
            artists.append(ax.text(x + r + 9, y, str(i), color=_c("star"), fontsize=10, fontweight="bold",
                                   va="center", clip_on=True))
        return artists

    # ------------------------------------------------------------ measure --
    def measure_current(self):
        a = self.window.a
        if a is None:
            return
        return self.measure([a.path])

    def measure_dialog(self):
        w = self.window
        start = str(w.project.output if w.project else (w.a.path.parent if w.a else Path.cwd()))
        paths, _ = QFileDialog.getOpenFileNames(self, "Frames to measure (same stars in each)", start,
                                                "FITS files (*.fits *.fit *.fts);;All files (*)")
        if paths:
            self.measure([Path(p) for p in paths])

    def measure(self, paths):
        from ..pipeline import run_phot

        if not self.positions:
            self.window.show_error("Photometry", "Add stars first: turn on Add stars and click on them.")
            return None
        w = self.window
        project = w.ensure_project()
        if project is None:
            return None
        xy = list(self.positions)
        radius = self.radius.value() or None
        return w.jobs.run("Measuring stars", lambda pr: run_phot(
            list(paths), xy=xy, radius=radius, project=project, progress=pr, source="gui"), self._measured)

    def _measured(self, out):
        from ..core.phot import read_csv

        result, cmd = out
        self.last_csv = Path(result.output)
        self.rows = read_csv(self.last_csv)
        self.calibrated = False
        self._fill_table()
        self._draw_light_curve()
        w = self.window
        w.step_finished(result, cmd)
        w.draw_overlays()

    # ----------------------------------------------------- real magnitudes --
    def real_magnitudes_dialog(self):
        w = self.window
        if not self.positions:
            w.show_error("Real magnitudes", "Add your target stars first: turn on Add stars "
                                            "and click on them.")
            return None
        dlg = RealMagDialog(self, w.a.path if w.a else None,
                            str(w.project.output if w.project else (w.a.path.parent if w.a else Path.cwd())))
        if dlg.exec() != QDialog.Accepted:
            return None
        return self.real_magnitudes(dlg.paths, ref=dlg.ref_path(), catalog=dlg.catalog.isChecked(),
                                    band=dlg.band_value())

    def real_magnitudes(self, paths, ref=None, catalog=False, band=None, query=None):
        """Zero point from reference stars, then calibrated magnitudes of the clicked stars."""
        from ..pipeline import run_calmag

        w = self.window
        if not self.positions:
            w.show_error("Real magnitudes", "Add your target stars first.")
            return None
        project = w.ensure_project()
        if project is None:
            return None
        xy = list(self.positions)
        radius = self.radius.value() or None
        return w.jobs.run("Finding the zero point", lambda pr: run_calmag(
            list(paths), ref=ref, catalog=catalog, band=band, xy=xy, radius=radius, project=project,
            progress=pr, source="gui", query=query), self._calibrated)

    def _calibrated(self, out):
        from ..core.phot import read_csv

        result, cmd = out
        self.last_csv = Path(result.output)
        self.rows = [{"file": r["file"], "star": r["star"].replace("target", ""), "x": r["x"], "y": r["y"],
                      "mag": r["mag"], "mag_err": r["mag_err"], "flag": r["flag"] or
                      ("" if r["zero_point"] else "no zero point")}
                     for r in read_csv(self.last_csv) if r["role"] == "target"]
        self.calibrated = True
        self._fill_table()
        self._draw_light_curve()
        w = self.window
        w.step_finished(result, cmd)
        w.draw_overlays()

    def _fill_table(self):
        t = self.table
        if self.rows:
            t.setRowCount(len(self.rows))
            for r, row in enumerate(self.rows):
                def num(k, d):
                    v = row.get(k)
                    return f"{float(v):.{d}f}" if v not in (None, "") else ""
                vals = [row["file"], row["star"], num("x", 1), num("y", 1), num("ra_deg", 5), num("dec_deg", 5),
                        num("mag", 3), num("mag_err", 3), num("fwhm", 2), num("snr", 1), row.get("flag", "")]
                for c, v in enumerate(vals):
                    item = QTableWidgetItem(str(v))
                    if row.get("flag"):
                        item.setForeground(QColor(_c("warn")))
                    t.setItem(r, c, item)
        else:
            t.setRowCount(len(self.positions))
            for r, (x, y) in enumerate(self.positions):
                vals = ["(not measured)", str(r + 1), f"{x:.1f}", f"{y:.1f}"] + [""] * 7
                a = self.window.a
                if a is not None and a.wcs is not None:
                    try:
                        sky = a.wcs.pixel_to_world(x, y)
                        vals[4], vals[5] = f"{sky.ra.deg:.5f}", f"{sky.dec.deg:.5f}"
                    except Exception:
                        pass
                for c, v in enumerate(vals):
                    t.setItem(r, c, QTableWidgetItem(v))

    def _draw_light_curve(self):
        ax = self.ax
        ax.clear()
        frames = sorted({r["file"] for r in self.rows})
        if len(frames) < 2:
            ax.text(0.5, 0.5, "Measure two or more frames to see a light curve", ha="center", va="center",
                    color=_c("muted"), transform=ax.transAxes, fontsize=9)
            ax.set_axis_off()
        else:
            ax.set_axis_on()
            use_time = all(r.get("mjd") for r in self.rows)
            for star in sorted({int(r["star"]) for r in self.rows}):
                pts = [r for r in self.rows if int(r["star"]) == star and r.get("mag")]
                if use_time:
                    xs = [float(r["mjd"]) for r in pts]
                else:
                    xs = [frames.index(r["file"]) for r in pts]
                ax.errorbar(xs, [float(r["mag"]) for r in pts], yerr=[float(r["mag_err"] or 0) for r in pts],
                            fmt="o-", ms=4, lw=1, label=f"star {star}")
            ax.invert_yaxis()  # brighter = up
            ax.set_xlabel("MJD" if use_time else "frame")
            ax.set_ylabel("real mag" if self.calibrated else "instrumental mag")
            ax.legend(fontsize=8)
        self.fig.tight_layout()
        self.canvas.draw_idle()

    def save_csv(self):
        import shutil

        if not self.last_csv or not self.last_csv.exists():
            self.window.show_error("Save CSV", "Measure some stars first.")
            return
        out, _ = QFileDialog.getSaveFileName(self, "Save photometry CSV", str(self.last_csv), "CSV (*.csv)")
        if out and Path(out).resolve() != self.last_csv.resolve():
            shutil.copyfile(self.last_csv, out)
            self.window.statusBar().showMessage(f"Saved {out}")
