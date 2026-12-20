"""Tutorial mode: short lessons that walk a beginner through the app with the practice data.

Each lesson says what to do, ticks itself off when the learner has done it (the window
is checked twice a second), and has a "Show me" button that does it for them. Open it
from Help > Tutorial or with `fitskit gui --tutorial`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from .style import set_role


@dataclass
class Lesson:
    title: str
    text: str                      # HTML
    done: Callable[[object], bool]  # window -> finished?
    show: Callable[[object], None]  # window -> do it for the learner


def _sample(win) -> Path:
    return Path(win.tutorial_dir)


def _project(win):
    from ..project import Project
    return Project.create(_sample(win) / "night")


def _science(win, i=1) -> Path:
    return _sample(win) / "Science" / f"target_R_{i:02d}.fits"


def _has_sample(win) -> bool:
    return _science(win).exists()


def _make_sample(win):
    from ..sample import make_sample_night

    win.jobs.run("Making practice data", lambda pr: make_sample_night(_sample(win)),
                 lambda s: win.statusBar().showMessage(f"Practice data is in {s['folder']}"))


def _latest(win, step):
    if not _has_sample(win):
        return None
    return _project(win).latest(step)


def _calibrate(win):
    from .. import pipeline

    if not _has_sample(win):
        return _make_sample(win)
    proj = _project(win)
    win.set_project(proj)
    root = _sample(win)

    def job(pr):
        out = [pipeline.run_bias([root / "Bias"], project=proj, source="gui"),
               pipeline.run_flat([root / "Flat"], project=proj, source="gui")]
        out += [pipeline.run_calibrate(p, project=proj, source="gui") for p in sorted((root / "Science").glob("*.fits"))]
        return out

    def done(pairs):
        for result, cmd in pairs:
            win.step_finished(result, cmd)
        win.open_file(pairs[-1][0].output)

    win.jobs.run("Calibrating the practice frames", job, done)


def _clean(win):
    cal = _latest(win, "calibrate")
    if cal is None:
        return _calibrate(win)
    win.set_project(_project(win))
    win.open_file(cal)
    win.clean_current()


def _measure(win):
    from ..sample import STARS

    clean = _latest(win, "clean")
    if clean is None:
        return _clean(win)
    win.set_project(_project(win))
    win.open_file(clean)
    panel = win.phot_panel
    panel.clear()
    # the last frame drifted 7.5 px right and 5 px down from frame 1
    i = int(clean.name.split("_")[2]) - 1 if clean.name.startswith("target_R_") else 0
    for name in ("V", "C1"):
        x, y, _ = STARS[name]
        panel.add_star(x + 1.5 * i, y - 1.0 * i)
    win.raise_dock("Photometry")
    panel.measure_current()


def lessons() -> list[Lesson]:
    return [
        Lesson("Get practice data",
               "fitskit can make a small, made-up night of telescope frames for practice: bias frames, flat "
               "frames and six pictures of a star that changes brightness.<br><br>Click <b>Show me</b> to make "
               "them (it takes a few seconds). In a terminal the same thing is <tt>fitskit sample</tt>.",
               _has_sample, _make_sample),
        Lesson("Open a picture",
               "Use <b>File &gt; Open</b> (Ctrl+O), or drag a file onto the window, and open "
               "<tt>Science/target_R_01.fits</tt> from the practice folder.<br><br>Move the mouse over the "
               "image: the status bar at the bottom shows each pixel's position and value.",
               lambda w: w.a is not None and w.a.name.startswith("target_R"),
               lambda w: w.open_file(_science(w)) if _has_sample(w) else _make_sample(w)),
        Lesson("Read the header",
               "Every FITS file starts with a <b>header</b>: notes about how the picture was taken. In the "
               "<b>Header</b> panel on the left, click <b>EXPTIME</b> to see what it means. Try the search "
               "box too.",
               lambda w: bool(w.header_panel.current) and w.header_panel.current[0] == "EXPTIME",
               lambda w: (w.raise_dock("Header"), w.header_panel.select_keyword("EXPTIME"))),
        Lesson("Make faint things visible",
               "Most pixels are dark sky, so the picture needs <b>stretching</b>. Open <b>View &gt; Display settings</b> "
               "(Ctrl+D), set <b>Scale</b> to 99.5% and <b>Stretch</b> to asinh, and watch faint stars appear. Then open the "
               "<b>Histogram</b> panel: the shaded band is the range shown on screen.",
               lambda w: w.display.stretch != "linear" or w.display.scale != "zscale",
               lambda w: (w.set_display(scale="99.5%", stretch="asinh"), w.raise_dock("Histogram"))),
        Lesson("Spot the difference",
               "<b>Blink</b> flicks between two pictures so anything that moved or changed jumps out. Open "
               "frame 1, then <b>File &gt; Compare with…</b> frame 6 and choose <b>Blink</b> in the toolbar. The stars shift: the "
               "telescope drifted during the night.",
               lambda w: w.mode == "blink",
               lambda w: (w.open_file(_science(w)), w.open_comparison(_science(w, 6), "blink"))),
        Lesson("Calibrate",
               "Raw pictures carry the camera's own pattern. <b>Tools &gt; Calibration wizard</b> removes it "
               "in three steps: master bias, master flat, then calibrate. Use the practice folders "
               "<tt>Bias</tt>, <tt>Flat</tt> and <tt>Science</tt>, and the project folder <tt>night</tt> "
               "inside the practice folder.",
               lambda w: _latest(w, "calibrate") is not None, _calibrate),
        Lesson("Remove cosmic rays",
               "Sharp white dots that are not stars are cosmic rays and hot pixels. Open a calibrated frame "
               "(<tt>night/output/*_cal.fits</tt>) and use <b>Tools &gt; Clean cosmic rays</b>. It shows the "
               "picture before and after, side by side.",
               lambda w: _latest(w, "clean") is not None, _clean),
        Lesson("Measure a star",
               "Open a cleaned frame. Open <b>Tools &gt; Photometry</b> (Ctrl+M), turn on <b>Add stars</b>, click "
               "the variable star (near the centre, about x=256, y=250) and a comparison star (about x=180, "
               "y=320), then <b>Measure</b>. Smaller magnitude means brighter.",
               lambda w: _latest(w, "phot") is not None, _measure),
        Lesson("Do it again from the terminal",
               "Everything you did has a matching terminal command. The last one is in the status bar at the "
               "bottom: click it to see them all, or use <b>Edit &gt; Copy last command</b>. <b>File &gt; Export session as pipeline.yaml</b> "
               "saves the whole session; <tt>fitskit run pipeline.yaml</tt> repeats it on new frames.<br><br>"
               "That's the tour. The <b>Results</b> panel explains every number, and the optional AI helper "
               "(Edit &gt; AI helper settings) can explain more.",
               lambda w: True, lambda w: w.raise_dock("Show command")),
    ]


class TutorialPanel(QWidget):
    def __init__(self, window, parent=None):
        super().__init__(parent)
        self.window = window
        self.lessons = lessons()
        self.index = 0
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        self.progress = QProgressBar(maximum=len(self.lessons), textVisible=True)
        lay.addWidget(self.progress)
        self.title = QLabel()
        set_role(self.title, "title")
        lay.addWidget(self.title)
        self.text = QLabel(wordWrap=True)
        self.text.setMinimumHeight(140)
        lay.addWidget(self.text)
        self.status = QLabel()
        lay.addWidget(self.status)
        row = QHBoxLayout()
        self.back = QPushButton("◀ Back")
        self.back.clicked.connect(lambda: self.go(self.index - 1))
        self.show_me = QPushButton("Show me")
        self.show_me.clicked.connect(self.do_it)
        self.next = QPushButton("Next ▶")
        self.next.clicked.connect(lambda: self.go(self.index + 1))
        for b in (self.back, self.show_me, self.next):
            row.addWidget(b)
        lay.addLayout(row)
        where = QLabel(f"Practice files go in: {window.tutorial_dir}")
        where.setWordWrap(True)
        set_role(where, "muted")
        lay.addWidget(where)
        lay.addStretch(1)
        self.timer = QTimer(self, interval=500)
        self.timer.timeout.connect(self.check)
        self.go(0)

    def count(self) -> int:
        return len(self.lessons)

    @property
    def lesson(self) -> Lesson:
        return self.lessons[self.index]

    def go(self, i: int):
        if i >= len(self.lessons):  # Finish
            self.timer.stop()
            if "Tutorial" in self.window.docks:
                self.window.docks["Tutorial"].hide()
            return
        if not self.timer.isActive() and hasattr(self, "timer"):
            self.timer.start()
        self.index = max(0, min(i, len(self.lessons) - 1))
        self.title.setText(f"{self.index + 1}. {self.lesson.title}")
        self.text.setText(self.lesson.text)
        self.back.setEnabled(self.index > 0)
        self.next.setText("Finish" if self.index == len(self.lessons) - 1 else "Next ▶")
        self.progress.setValue(self.index)
        self.progress.setFormat(f"Lesson {self.index + 1} of {len(self.lessons)}")
        self.check()

    def check(self) -> bool:
        try:
            ok = bool(self.lesson.done(self.window))
        except Exception:
            ok = False
        self.status.setText("✔ Done! Click Next." if ok else "Waiting for you… (or click Show me)")
        set_role(self.status, "ok" if ok else "muted")
        return ok

    def do_it(self):
        self.lesson.show(self.window)
        self.check()

    def close(self):
        self.timer.stop()
        return super().close()
