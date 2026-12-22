"""Calibration wizard: Project -> Bias -> Flat -> Calibrate -> Done, with before/after views.

Each step runs in the background with a progress bar, writes to the project's
output/ folder and log.json (exactly like the CLI) and shows its terminal command.
"""

from __future__ import annotations

import os
from pathlib import Path

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget, QWizard, QWizardPage,
)

from .style import set_role
from ..core.calibrate import expand_inputs, read_frame
from ..gui.render import Display, draw_images
from ..pipeline import EXPLAIN, run_bias, run_calibrate, run_flat
from ..project import Project
from . import worker

MONO = "font-family: Consolas, 'Courier New', monospace;"


def _guess(base: Path, *names) -> str:
    for root in (base, base.parent, Path.cwd(), Path.cwd().parent):
        for name in names:
            try:
                hits = [h for h in sorted(root.glob(f"**/{name}"))[:3] if h.is_dir()]
            except OSError:
                hits = []
            if hits:
                return str(hits[0])
    return ""


class ProjectPage(QWizardPage):
    def __init__(self, wiz):
        super().__init__()
        self.wiz = wiz
        self.setTitle("Calibration wizard")
        self.setSubTitle("Turn raw frames into calibrated ones in three steps. Every step shows the command "
                         "that does the same thing in the terminal.")
        lay = QVBoxLayout(self)
        intro = QLabel(
            "<ol><li><b>Master bias</b>: the camera's zero level, averaged from many 0-second frames.</li>"
            "<li><b>Master flat</b>: how sensitive each pixel is, from frames of an evenly lit screen or sky.</li>"
            "<li><b>Calibrate</b>: (science − bias) ÷ flat.</li></ol>"
            "Results go into a <b>project folder</b>: <tt>output/</tt> holds the new files and "
            "<tt>log.json</tt> records every step, so the terminal and this window can share the work.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        row = QHBoxLayout()
        row.addWidget(QLabel("Project folder:"))
        start = wiz.project.folder if wiz.project else Path.cwd() / "fitskit_project"
        self.folder = QLineEdit(str(start))
        self.folder.textChanged.connect(self.completeChanged)
        row.addWidget(self.folder, 1)
        b = QPushButton("Browse…")
        b.clicked.connect(self._browse)
        row.addWidget(b)
        lay.addLayout(row)
        lay.addStretch(1)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Project folder", self.folder.text())
        if d:
            self.folder.setText(d)

    def isComplete(self):
        return bool(self.folder.text().strip())

    def validatePage(self):
        try:
            self.wiz.set_project(Project.create(Path(self.folder.text().strip().strip('"'))))
        except OSError as e:
            QMessageBox.warning(self, "Project folder", f"Can't use that folder: {e}")
            return False
        return True


class StepPage(QWizardPage):
    """One calibration step: choose inputs, run, see numbers + before/after + command."""

    step = ""            # "bias", "flat" or "calibrate"
    title = ""
    what = ""            # e.g. "bias frames"
    explain = ""
    guess_names: tuple = ()
    button = ""

    def __init__(self, wiz):
        super().__init__()
        self.wiz = wiz
        self.result = None
        self.results = []
        self.files: list[Path] = []
        self._thread = None
        self.running = False
        self.setTitle(self.title)
        self.setSubTitle(self.explain)
        lay = QVBoxLayout(self)

        row = QHBoxLayout()
        row.addWidget(QLabel(f"Your {self.what}:"))
        self.inputs = QLineEdit(placeholderText="a folder, a wildcard like Bias/*.fits, or a file")
        self.inputs.textChanged.connect(self._update_found)
        row.addWidget(self.inputs, 1)
        for label, fn in (("Folder…", self._pick_folder), ("Files…", self._pick_files)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        self.found = QLabel(" ")
        self.found.setTextFormat(Qt.PlainText)
        lay.addWidget(self.found)

        row = QHBoxLayout()
        self.existing = QCheckBox()
        self.existing.setVisible(False)
        self.existing.toggled.connect(self._use_existing)
        row.addWidget(self.existing)
        self.skip = QCheckBox()
        self.skip.setVisible(False)
        self.skip.toggled.connect(lambda _: self.completeChanged.emit())
        row.addWidget(self.skip)
        row.addStretch(1)
        lay.addLayout(row)

        row = QHBoxLayout()
        self.run_button = QPushButton(self.button)
        self.run_button.setEnabled(False)
        self.run_button.clicked.connect(lambda: self.run_step())
        row.addWidget(self.run_button)
        self.bar = QProgressBar()
        self.bar.setTextVisible(True)
        self.bar.setFormat("")
        row.addWidget(self.bar, 1)
        lay.addLayout(row)

        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Result", "Value", "What it means"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.setWordWrap(True)
        ll.addWidget(self.table, 1)
        self.warnings = QLabel()
        self.warnings.setWordWrap(True)
        set_role(self.warnings, "warn")
        ll.addWidget(self.warnings)
        split.addWidget(left)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.which = QComboBox()
        self.which.setVisible(False)
        self.which.activated.connect(lambda i: self.show_before_after(self.results[i]))
        rl.addWidget(self.which)
        self.fig = Figure(figsize=(7, 3.6), dpi=90)
        self.canvas = FigureCanvasQTAgg(self.fig)
        rl.addWidget(NavigationToolbar2QT(self.canvas, right))
        rl.addWidget(self.canvas, 1)
        split.addWidget(right)
        split.setSizes([420, 620])
        lay.addWidget(split, 1)

        self.cmd = QLabel()
        self.cmd.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.cmd.setWordWrap(True)
        set_role(self.cmd, "code")
        self.cmd.setVisible(False)
        lay.addWidget(self.cmd)

    # ---- inputs
    def initializePage(self):
        if not self.inputs.text():
            self.inputs.setText(_guess(self.wiz.project.folder, *self.guess_names))
        latest = self.wiz.project.latest(self.step) if self.step != "calibrate" else None
        if latest is not None:
            self.existing.setText(f"Use the master already in this project ({latest.name})")
            self.existing.setVisible(True)
        self._update_found()

    def _pick_folder(self):
        d = QFileDialog.getExistingDirectory(self, f"Folder with your {self.what}", self.inputs.text() or os.getcwd())
        if d:
            self.inputs.setText(d)

    def _pick_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, f"Your {self.what}", self.inputs.text() or os.getcwd(),
                                                "FITS files (*.fits *.fit *.fts);;All files (*)")
        if files:
            self.inputs.setText(";".join(files))

    def _items(self):
        return [s.strip().strip('"') for s in self.inputs.text().split(";") if s.strip()]

    def _update_found(self):
        try:
            self.files = expand_inputs(self._items()) if self._items() else []
            names = ", ".join(f.name for f in self.files[:3]) + (" …" if len(self.files) > 3 else "")
            self.found.setText(f"Found {len(self.files)} file{'s' if len(self.files) != 1 else ''}: {names}"
                               if self.files else "Choose a folder or files.")
            set_role(self.found, None)
        except FileNotFoundError as e:
            self.files = []
            self.found.setText(str(e))
            set_role(self.found, "danger")
        self.run_button.setEnabled(bool(self.files) and not self.existing.isChecked() and not self.running)

    def _use_existing(self, on):
        if on:
            self.result = None
            self.wiz.masters[self.step] = self.wiz.project.latest(self.step)
            self.show_existing(self.wiz.masters[self.step])
        self._update_found()
        self.completeChanged.emit()

    def isComplete(self):
        if self.running:
            return False
        return self.result is not None or self.existing.isChecked() or self.skip.isChecked()

    # ---- running
    def job(self, progress):
        raise NotImplementedError

    def run_step(self, sync: bool = False):
        """Run the step in a background thread (sync=True runs it here, for tests)."""
        if not self.files:
            return
        self.run_button.setEnabled(False)
        self.bar.setRange(0, 0)
        self.bar.setFormat("starting…")
        self.running = True
        if sync:
            try:
                self._done(self.job(self._progress))
            except (ValueError, FileNotFoundError) as e:
                self._failed(str(e))
            return
        self._thread = worker.start(self, self.job, self._progress, self._done, self._failed)
        self._thread.finished.connect(self._thread_finished)
        self.completeChanged.emit()

    def _thread_finished(self):
        self._thread = None

    def _progress(self, done, total, msg):
        self.bar.setRange(0, max(total, 1))
        self.bar.setValue(done)
        self.bar.setFormat(msg)

    def _finish_thread(self):
        self.running = False  # the thread object is dropped when it reports finished

    def _failed(self, text):
        self._finish_thread()
        self.bar.setRange(0, 1)
        self.bar.setValue(0)
        self.bar.setFormat("failed")
        QMessageBox.warning(self, self.title, text)
        self._update_found()
        self.completeChanged.emit()

    def _done(self, out):
        self._finish_thread()
        pairs = out if isinstance(out, list) else [out]
        self.results = [r for r, _ in pairs]
        self.result = self.results[-1]
        self.bar.setRange(0, 1)
        self.bar.setValue(1)
        self.bar.setFormat("done")
        for result, cmd in pairs:
            self.wiz.commands.append(cmd)
            self.wiz.step_done(result, cmd)
        if self.step != "calibrate":
            self.wiz.masters[self.step] = self.result.output
        self.show_result(self.result)
        self.cmd.setText("Same step in the terminal (from the project folder):\n" + "\n".join(c for _, c in pairs))
        self.cmd.setVisible(True)
        if len(self.results) > 1:
            self.which.clear()
            self.which.addItems([r.inputs[0].name for r in self.results])
            self.which.setCurrentIndex(len(self.results) - 1)
            self.which.setVisible(True)
        self._update_found()
        self.completeChanged.emit()

    # ---- showing
    def show_result(self, result):
        nums = result.numbers
        self.table.setRowCount(len(nums))
        for r, (k, v) in enumerate(nums.items()):
            if isinstance(v, float):
                v = f"{v:.4g}"
            elif isinstance(v, list):
                v = ", ".join(str(x) for x in v)
            for c, text in enumerate((k.replace("_", " "), str(v), EXPLAIN.get(k, ""))):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.table.setItem(r, c, item)
        self.table.resizeRowsToContents()
        self.warnings.setText("\n".join(f"⚠ {w}" for w in result.warnings))
        self.show_before_after(result)

    def show_existing(self, path):
        self.table.setRowCount(0)
        self.warnings.setText("")
        img, _ = read_frame(path)
        draw_images(self.fig, img, Display(), a_title=f"existing: {path.name}")
        self.canvas.draw_idle()

    def before_after_titles(self, result):
        return f"before: one raw frame ({result.inputs[0].name})", f"after: {result.output.name}"

    def show_before_after(self, result):
        # full resolution, so the linked zoom shows real pixels and real pixel numbers
        before, _ = read_frame(result.inputs[0])
        after, _ = read_frame(result.output)
        ta, tb = self.before_after_titles(result)
        draw_images(self.fig, before, Display(), after, "compare", ta, tb)
        self.canvas.draw_idle()


class BiasPage(StepPage):
    step, what, button = "bias", "bias frames", "Make master bias"
    title = "Step 1 of 3: master bias"
    explain = ("Bias frames are 0-second exposures with the shutter closed. Averaging many of them gives the "
               "camera's zero level for every pixel, with much less noise than one frame.")
    guess_names = ("Bias", "bias")

    def job(self, progress):
        return run_bias(self._items(), project=self.wiz.project, progress=progress, source="gui")

    def before_after_titles(self, result):
        return (f"one raw bias ({result.inputs[0].name})",
                f"master bias, {len(result.inputs)} frames averaged: smoother")


class FlatPage(StepPage):
    step, what, button = "flat", "flat frames", "Make master flat"
    title = "Step 2 of 3: master flat"
    explain = ("Flats are pictures of an evenly lit screen or twilight sky, through the same filter as your "
               "science frames. They map vignetting, dust shadows and pixel-to-pixel sensitivity.")
    guess_names = ("Flat", "flat", "Flats")

    def __init__(self, wiz):
        super().__init__(wiz)
        self.skip.setText("I have no flats (skip this step)")
        self.skip.setVisible(True)

    def job(self, progress):
        return run_flat(self._items(), bias=self.wiz.masters.get("bias"), project=self.wiz.project,
                        progress=progress, source="gui")

    def before_after_titles(self, result):
        return (f"one raw flat ({result.inputs[0].name})",
                "master flat, normalised to 1: dark corners = vignetting")


class CalibratePage(StepPage):
    step, what, button = "calibrate", "science frames", "Calibrate"
    title = "Step 3 of 3: calibrate"
    explain = ("Each science frame has the master bias subtracted and is divided by the master flat. "
               "Compare before and after: the sky becomes even and the dark corners disappear.")
    guess_names = ("Data", "Light", "Science")

    def initializePage(self):
        super().initializePage()
        m = self.wiz.masters
        parts = [f"bias: {m['bias'].name}" if m.get("bias") else "no bias",
                 f"flat: {m['flat'].name}" if m.get("flat") else "no flat"]
        self.found.setToolTip("Using " + ", ".join(parts))

    def job(self, progress):
        m = self.wiz.masters
        if not m.get("bias") and not m.get("flat"):
            raise ValueError("there is no master bias or flat to calibrate with: go back a step")
        out = []
        n = len(self.files)
        for i, f in enumerate(self.files):
            def sub(d, t, msg, i=i):
                progress(i * t + d, n * t, f"[{i + 1}/{n}] {msg}")
            out.append(run_calibrate(f, m.get("bias"), m.get("flat"), project=self.wiz.project,
                                     progress=sub, source="gui"))
        return out

    def before_after_titles(self, result):
        return f"before: {result.inputs[0].name} (raw)", f"after: {result.output.name} (calibrated)"


class DonePage(QWizardPage):
    def __init__(self, wiz):
        super().__init__()
        self.wiz = wiz
        self.setTitle("Done")
        lay = QVBoxLayout(self)
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        lay.addWidget(QLabel("The same work as terminal commands (run them from the project folder):"))
        self.cmds = QPlainTextEdit(readOnly=True)
        set_role(self.cmds, "code")
        lay.addWidget(self.cmds, 1)
        self.open_btn = QPushButton("Open the first calibrated frame next to the original")
        self.open_btn.clicked.connect(self.open_result)
        lay.addWidget(self.open_btn)

    def initializePage(self):
        cal = self.wiz.page_calibrate.results
        self.summary.setText(f"Calibrated {len(cal)} frame{'s' if len(cal) != 1 else ''} into "
                             f"<b>{self.wiz.project.output}</b>. Every step is recorded in "
                             f"<b>{self.wiz.project.log_path.name}</b>.")
        self.cmds.setPlainText("\n".join(self.wiz.commands))
        self.open_btn.setEnabled(bool(cal) and self.wiz.viewer is not None)

    def open_result(self):
        r = self.wiz.page_calibrate.results[0]
        self.wiz.viewer.open_file(r.inputs[0])
        self.wiz.viewer.open_comparison(r.output, "compare")
        self.wiz.viewer.raise_()


class CalibrationWizard(QWizard):
    def __init__(self, viewer=None, project: Project | None = None):
        super().__init__(viewer)
        self.viewer = viewer
        self.project = project
        self.masters: dict[str, Path | None] = {}
        self.commands: list[str] = []
        self.setWindowTitle("fitskit: calibration wizard")
        self.setWizardStyle(QWizard.ModernStyle)
        self.setOption(QWizard.NoBackButtonOnLastPage, True)
        self.resize(1150, 780)
        self.addPage(ProjectPage(self))
        self.page_bias = BiasPage(self)
        self.page_flat = FlatPage(self)
        self.page_calibrate = CalibratePage(self)
        for p in (self.page_bias, self.page_flat, self.page_calibrate):
            self.addPage(p)
        self.addPage(DonePage(self))

    def set_project(self, project: Project):
        self.project = project
        if self.viewer is not None:
            self.viewer.set_project(project)

    def step_done(self, result, cmd):
        if self.viewer is not None:
            self.viewer.on_wizard_step(result, cmd, self.project)

    def reject(self):
        for p in (self.page_bias, self.page_flat, self.page_calibrate):
            if p.running:
                QMessageBox.information(self, "Please wait", "A step is still running; close the wizard when it finishes.")
                return
        super().reject()
