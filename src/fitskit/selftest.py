"""`fitskit selftest`: check an installation end to end in about half a minute.

Makes the practice night in a temporary folder, runs every step from the command-line
core, then (unless --no-gui) opens each sample file in the window app without showing it
and runs every calibration-wizard step plus cleaning and photometry, the way a learner
would. Run it after installing or before each release; it needs no network and no keys.
"""

from __future__ import annotations

import os
import tempfile
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass
class Check:
    name: str
    ok: bool
    detail: str
    seconds: float


def _run(name: str, fn: Callable[[], str], checks: list[Check], report=None):
    t0 = time.perf_counter()
    try:
        detail, ok = fn() or "", True
    except Exception as e:  # a self-test reports every failure, whatever it is
        detail, ok = f"{type(e).__name__}: {e}", False
        if os.environ.get("FITSKIT_DEBUG"):
            traceback.print_exc()
    c = Check(name, ok, detail, time.perf_counter() - t0)
    checks.append(c)
    if report:
        report(c)
    return ok


def run_selftest(gui: bool = True, folder: str | Path | None = None, report=None, size: int = 256) -> list[Check]:
    """Run all checks; returns them. folder=None uses a temporary folder that is removed afterwards."""
    if folder is None:
        with tempfile.TemporaryDirectory(prefix="fitskit_selftest_") as tmp:
            return run_selftest(gui, tmp, report, size)
    folder = Path(folder)
    checks: list[Check] = []
    from . import pipeline
    from .core import io as fio
    from .project import Project
    from .sample import make_sample_night, v_minus_c

    state: dict = {}

    def sample():
        state["s"] = make_sample_night(folder / "sample", size=size)
        return f"{state['s']['bias']} bias, {state['s']['flat']} flats, {state['s']['science']} science frames"

    if not _run("make practice data", sample, checks, report):
        return checks
    s = state["s"]
    root = s["folder"]
    science = sorted((root / "Science").glob("*.fits"))

    def read_all():
        files = sorted(root.rglob("*.fits"))
        for f in files:
            fio.image_stats(fio.load_image(f)[0])
        return f"{len(files)} files read"

    _run("read every FITS file", read_all, checks, report)

    proj = Project.create(folder / "cli_project")

    def calibration():
        b, _ = pipeline.run_bias([root / "Bias"], project=proj)
        f, _ = pipeline.run_flat([root / "Flat"], project=proj)
        state["cal"] = [pipeline.run_calibrate(p, project=proj)[0].output for p in science]
        noise = b.numbers["noise_single_frame"]
        if not 7 < noise < 11:
            raise AssertionError(f"read noise {noise:.1f} ADU, expected about 9")
        return f"read noise {noise:.1f} ADU, flat corner/centre {f.numbers['corner_to_centre']:.2f}"

    _run("bias, flat, calibrate", calibration, checks, report)

    def clean_align_phot():
        cleaned = [pipeline.run_clean(p, project=proj)[0].output for p in state["cal"]]
        results, _ = pipeline.run_align(cleaned, project=proj)
        state["aligned"] = [r.output for r in results]
        res, _ = pipeline.run_phot([r.output for r in results], xy=[s["variable_xy"], s["comparison_xy"]],
                                   project=proj)
        from .core.phot import read_csv
        rows = read_csv(res.output)
        worst = 0.0
        for i, f in enumerate(sorted({r["file"] for r in rows})):
            mags = {r["star"]: float(r["mag"]) for r in rows if r["file"] == f}
            worst = max(worst, abs(mags["1"] - mags["2"] - v_minus_c(i)))
        if worst > 0.05:
            raise AssertionError(f"variable star off by {worst:.3f} mag (allowed 0.05)")
        return f"light curve matches the known answer within {worst:.3f} mag"

    _run("clean, align, photometry", clean_align_phot, checks, report)

    def real_magnitudes():
        from .sample import STARS, true_mag, variable_delta_mag
        res, _ = pipeline.run_calmag(state["aligned"], ref=s["references"], xy=[s["variable_xy"]], project=proj)
        from .core.phot import read_csv
        rows = [r for r in read_csv(res.output) if r["role"] == "target"]
        worst = max(abs(float(r["mag"]) - true_mag(STARS["V"][2]) - variable_delta_mag(i)) for i, r in enumerate(rows))
        if worst > 0.05:
            raise AssertionError(f"real magnitude off by {worst:.3f} mag (allowed 0.05)")
        return f"zero point {res.numbers['zero_point']:.2f}; star V within {worst:.3f} mag of the truth"

    _run("real magnitudes (zero point)", real_magnitudes, checks, report)

    def run_yaml():
        from .runner import load_config, run_config
        done, p = run_config(load_config(root / "pipeline.yaml"), root, project_override=folder / "yaml_project")
        return f"{len(done)} steps from pipeline.yaml"

    _run("fitskit run pipeline.yaml", run_yaml, checks, report)

    def solver_library():
        from .core.solve import find_star_list
        from .core.calibrate import read_frame
        import astroquery.astrometry_net  # noqa: F401  (loads without the network; solving itself needs a key)
        x, _ = find_star_list(read_frame(science[0])[0])
        return f"astrometry.net client loads; {len(x)} stars found to send"

    _run("plate-solving library", solver_library, checks, report)

    if gui:
        _gui_checks(folder, root, science, s, checks, report)
    return checks


def _gui_checks(folder, root, science, s, checks, report):
    def start():
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from .qt.main import MainWindow, make_app
        app = make_app()
        win = MainWindow()
        win.jobs.sync = True
        _gui_checks.state = (app, win)
        return "window created"

    if not _run("window app starts", start, checks, report):
        return
    app, win = _gui_checks.state
    from .project import Project

    def open_each():
        files = sorted(root.rglob("*.fits"))
        for f in files:
            if not win.open_file(f):
                raise AssertionError(f"could not open {f.name}")
            app.processEvents()
        return f"opened {len(files)} files"

    _run("open each sample file", open_each, checks, report)

    def wizard():
        wiz = win.open_wizard()
        wiz.page(0).folder.setText(str(folder / "gui_project"))
        if not wiz.page(0).validatePage():
            raise AssertionError("project page refused the folder")
        for page, sub in ((wiz.page_bias, "Bias"), (wiz.page_flat, "Flat"), (wiz.page_calibrate, "Science")):
            page.initializePage()
            page.inputs.setText(str(root / sub))
            page.run_step(sync=True)
            if page.result is None:
                raise AssertionError(f"{page.title} step failed")
        n = len(wiz.page_calibrate.results)
        wiz.close()
        return f"bias, flat and calibrate ran; {n} frames calibrated"

    _run("calibration wizard, every step", wizard, checks, report)

    def tools():
        proj = win.project or Project.create(folder / "gui_project")
        win.set_project(proj)
        cal = sorted(proj.output.glob("*_cal.fits"))[0]
        win.open_file(cal)
        win.clean_current()
        if win.b is None or "_clean" not in win.b.name:
            raise AssertionError("cleaning did not open the before/after view")
        win.open_file(win.b.path)
        win.phot_panel.clear()
        win.phot_panel.add_star(*s["variable_xy"])
        win.phot_panel.measure_current()
        if not win.phot_panel.rows or not win.phot_panel.rows[0]["mag"]:
            raise AssertionError("photometry gave no magnitude")
        out = win.export_pipeline(proj.folder / "session.yaml")
        return f"clean, photometry (mag {float(win.phot_panel.rows[0]['mag']):.2f}), export {out.name}"

    _run("clean + photometry + export in the window", tools, checks, report)

    def tutorial():
        tut = win.open_tutorial()
        n = tut.count()
        tut.close()
        return f"{n} tutorial lessons load"

    _run("tutorial mode loads", tutorial, checks, report)
    win.close()
    win.deleteLater()
    app.processEvents()
