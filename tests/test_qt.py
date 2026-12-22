"""Qt app and wizard smoke tests (run without showing windows)."""

import json
import os
import shlex

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from typer.testing import CliRunner  # noqa: E402

from fitskit import cli  # noqa: E402
from fitskit.commands import command  # noqa: E402
from fitskit.project import Project  # noqa: E402

import sys  # noqa: E402
sys.path.insert(0, os.path.dirname(__file__))


@pytest.fixture(scope="module")
def app():
    from fitskit.qt.main import make_app
    return make_app()


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from fitskit.qt.main import MainWindow
    w = MainWindow()
    yield w
    w.close()
    w.deleteLater()
    app.processEvents()


def run_logged(cmds, monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "_launch_gui", lambda *a, **k: None)
    runner = CliRunner()
    for c in cmds:
        args = [a[1:-1] if len(a) > 1 and a[0] == a[-1] == '"' else a for a in shlex.split(c, posix=False)]
        if "-o" in args and args[1] == "preview":
            args[args.index("-o") + 1] = str(tmp_path / "out.png")
        r = runner.invoke(cli.app, args[1:])
        assert r.exit_code == 0, c + "\n" + r.output


def test_viewer(win, app, tiny, night, monkeypatch, tmp_path):
    assert win.open_file(tiny)
    assert win.commands[:2] == [command("info", tiny), command("stats", tiny)]
    assert win.header_panel.table.rowCount() > 5
    win.set_display(scale="99.5%", stretch="asinh", cmap="magma")
    win.set_display(stretch="sqrt")
    assert "--stretch sqrt" in win.commands[-1] and sum("preview" in c for c in win.commands) == 1
    win.header_panel.search.setText("EXP")
    win._log_search()
    assert win.commands[-1] == command("header", tiny, find="EXP")
    assert win.header_panel.select_keyword("EXPTIME")
    assert "shutter" in win.header_panel.meaning.text() and win.commands[-1] == "fitskit explain EXPTIME"
    win.min_edit.setText("10")
    win.max_edit.setText("90")
    win.apply_manual()
    assert "--min 10 --max 90" in win.commands[-1]
    assert win.export_png(tmp_path / "v.png").exists()
    win.select_hdu(2)  # a table, no image
    win.select_hdu(1)

    other = night / "Data" / "s0.fits"
    win.open_file(night / "Data" / "s1.fits")
    assert win.open_comparison(other)
    assert len(win.fig.axes) == 2
    win.set_mode("blink")
    a, b = win._artists["a"], win._artists["b"]
    win.blink_step()
    assert b.get_visible() and not a.get_visible()
    win.drop_paths([str(tiny)])  # one file dropped onto a comparison replaces the second
    assert win.b.path == tiny
    win.set_mode("single")
    run_logged(win.commands, monkeypatch, tmp_path)


def test_wizard(win, app, night, tmp_path):
    wiz = win.open_wizard()
    wiz.page(0).folder.setText(str(tmp_path / "proj"))
    assert wiz.page(0).validatePage()
    proj = wiz.project
    for page, folder in ((wiz.page_bias, "Bias"), (wiz.page_flat, "Flat"), (wiz.page_calibrate, "Data")):
        page.initializePage()
        page.inputs.setText(str(night / folder))
        assert page.files and page.run_button.isEnabled()
        assert not page.isComplete()
        page.run_step(sync=True)
        assert page.isComplete(), page.title
        assert len(page.fig.axes) >= 2  # before / after
    assert len(wiz.page_calibrate.results) == 2
    steps = json.loads(proj.log_path.read_text())["steps"]
    assert [s["step"] for s in steps] == ["bias", "flat", "calibrate", "calibrate"]
    assert {s["source"] for s in steps} == {"gui"}
    assert win.commands[-1].startswith("fitskit calibrate")  # wizard steps show in the command panel
    assert win.project_panel.table.rowCount() == 4

    done = wiz.page(4)
    done.initializePage()
    assert "fitskit bias" in done.cmds.toPlainText()
    done.open_result()
    assert win.mode == "compare" and win.b.path.name == "s0_cal.fits"
    wiz.close()

    # A second wizard on the same project offers the existing masters
    wiz2 = win.open_wizard()
    wiz2.set_project(Project(proj.folder))
    wiz2.page_bias.initializePage()
    assert wiz2.page_bias.existing.isVisible() or not wiz2.page_bias.existing.isHidden()
    wiz2.page_bias.existing.setChecked(True)
    assert wiz2.page_bias.isComplete() and wiz2.masters["bias"].name == "master_bias.fits"
    wiz2.close()


def test_wizard_threaded(win, app, night, tmp_path):
    """The real background-thread path: the step runs off the GUI thread and reports back."""
    import time
    wiz = win.open_wizard()
    wiz.set_project(Project.create(tmp_path / "p2"))
    page = wiz.page_bias
    page.initializePage()
    page.inputs.setText(str(night / "Bias"))
    page.run_step()
    assert not page.isComplete()  # running
    t0 = time.time()
    while page.running and time.time() - t0 < 30:
        app.processEvents()
        time.sleep(0.01)
    assert page.isComplete() and page.result.output.exists()
    page.inputs.setText(str(night / "nope"))
    assert not page.run_button.isEnabled()
    wiz.close()


def test_cube_planes(win, tmp_path):
    import numpy as np
    from astropy.io import fits
    path = tmp_path / "cube.fits"
    fits.PrimaryHDU(np.arange(3 * 8 * 8, dtype=np.float32).reshape(3, 8, 8)).writeto(path)
    win.open_file(path)
    win.plane_spin.setValue(2)
    assert win.a.img[0, 0] == 128
    assert "--plane 2" in win.commands[-1]


def test_gui_flags(monkeypatch, tiny):
    calls = []
    monkeypatch.setattr(cli, "_launch_gui", lambda *a, **k: calls.append((a, k)))
    r = CliRunner().invoke(cli.app, ["gui", "--wizard"])
    assert r.exit_code == 0 and calls[-1][1] == {"wizard": True}


# ------------------------------------------------------------- phase 3 --

@pytest.fixture
def win3(win, tmp_path, monkeypatch):
    monkeypatch.setenv("FITSKIT_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("FITSKIT_AI", raising=False)
    monkeypatch.delenv("ASTROMETRY_NET_API_KEY", raising=False)
    win.jobs.sync = True
    win.set_project(Project.create(tmp_path / "proj"))
    return win


def test_clean_tool_compares_before_after(win3, stars):
    assert win3.open_file(stars["paths"][0])
    win3.clean_current()
    assert win3.mode == "compare" and win3.b.name == "f0_clean.fits"
    assert win3.commands[-3].startswith("fitskit clean") or any(c.startswith("fitskit clean") for c in win3.commands)
    assert win3.project.steps[-1]["step"] == "clean"
    assert "cosmic ray pixels" in win3.results_panel.view.toPlainText()


def test_photometry_panel_click_measure_light_curve(win3, stars, monkeypatch, tmp_path):
    from types import SimpleNamespace

    x, y, flux = max(stars["stars"], key=lambda s: s[2])
    assert win3.open_file(stars["paths"][0])
    panel = win3.phot_panel
    panel.add_button.setChecked(True)
    ax = win3._axes["a"]
    win3._on_click(SimpleNamespace(inaxes=ax, xdata=x + 1.2, ydata=y - 0.8, button=1))
    assert len(panel.positions) == 1
    px, py = panel.positions[0]
    assert abs(px - x) < 0.3 and abs(py - y) < 0.3  # snapped to the star
    assert len(win3._overlay) == 4  # aperture, two sky rings, label
    win3.redraw()
    assert len(win3._overlay) == 4  # still drawn after a redraw
    panel.measure(stars["paths"])
    assert len(panel.rows) == 3 and panel.table.rowCount() == 3
    assert abs(float(panel.rows[0]["flux"]) - flux) / flux < 0.05
    assert panel.ax.get_ylabel() == "instrumental mag"  # a light curve was drawn
    cmd = win3.commands[-1]
    assert cmd.startswith("fitskit phot") and "--xy" in cmd
    monkeypatch.chdir(win3.project.folder)  # commands are written relative to the project
    run_logged([cmd], monkeypatch, tmp_path)  # the logged command works in a terminal
    panel.table.selectRow(0)
    panel.remove_selected()
    assert panel.positions == []


def test_solve_tool_without_key_and_with_fake_solver(win3, stars):
    from test_phase3 import fake_solver

    assert win3.open_file(stars["paths"][0])
    box = win3.solve_current()
    assert "nova.astrometry.net" in box.text()
    box.close()
    win3.solve_current(solver=fake_solver)
    assert win3.a.name == "f0_wcs.fits" and win3.a.wcs is not None
    assert win3.project.steps[-1]["step"] == "solve"


def test_align_tool_and_export_pipeline(win3, stars, tmp_path):
    win3.align(stars["paths"])
    assert win3.mode == "blink" and win3.b.name == "f1_aligned.fits"
    out = win3.export_pipeline(tmp_path / "proj" / "pipeline.yaml")
    from fitskit.runner import load_config
    cfg = load_config(out)
    assert cfg["align"] is True
    assert win3.commands[-1].startswith("fitskit replay") and "--save" in win3.commands[-1]


def test_ai_buttons_off_then_fake(win3, tiny, monkeypatch):
    assert win3.open_file(tiny)
    assert win3.header_panel.select_keyword("EXPTIME")
    win3.header_panel.ask_ai()
    text = win3.results_panel.view.toPlainText()
    assert "AI helper is off" in text and "shutter" in text  # glossary still answers
    monkeypatch.setenv("FITSKIT_AI", "fake")
    win3.header_panel.ask_ai()
    assert "(fake AI)" in win3.results_panel.answers[-1]
    win3.results_panel.question.setText("Why is the sky bright?")
    win3.results_panel.ask_question()
    assert "(fake AI)" in win3.results_panel.answers[-1]
    box = win3.show_error("Test", "something broke")
    next(b for b in box.buttons() if b.text() == "Explain…").click()
    assert "(fake AI)" in win3.results_panel.answers[-1]
    box.close()


def test_ai_settings_dialog_saves_without_keys(win3, monkeypatch):
    from fitskit.explain import ai
    monkeypatch.setenv("GEMINI_API_KEY", "secret-123")
    dlg = win3.open_ai_settings()
    dlg.provider.setCurrentIndex(dlg.provider.findData("gemini"))
    dlg.gemini_model.setText("gemini-3.6-flash")
    assert "is set" in dlg.key_label.text()
    dlg.save()
    s = ai.load_settings()
    assert s["ai"] == "gemini" and s["gemini_model"] == "gemini-3.6-flash"
    assert "secret" not in ai.config_file().read_text()
    assert "Gemini" in win3.results_panel.status.text()
