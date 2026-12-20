"""The decluttered window: one toolbar, popups for settings, a status bar, the star theme."""

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fitskit.project import Project  # noqa: E402
from fitskit.sample import make_sample_night  # noqa: E402


@pytest.fixture(scope="module")
def night(tmp_path_factory):
    root = tmp_path_factory.mktemp("lay") / "practice"
    make_sample_night(root, size=128, n_science=2, n_bias=2, n_flat=2)
    return sorted((root / "Science").glob("*.fits"))


@pytest.fixture
def win(tmp_path, monkeypatch):
    monkeypatch.setenv("FITSKIT_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("FITSKIT_THEME", raising=False)
    monkeypatch.delenv("FITSKIT_AI", raising=False)
    monkeypatch.chdir(tmp_path)
    from fitskit.qt.main import MainWindow, make_app
    app = make_app()
    w = MainWindow()
    w.jobs.sync = True
    yield w
    w.close()
    w.deleteLater()
    app.processEvents()


def test_quiet_layout(win):
    from PySide6.QtWidgets import QToolBar
    assert len(win.findChildren(QToolBar)) == 2  # ours, plus matplotlib's hidden one
    assert win.toolbar.isVisibleTo(win) and win.nav.isHidden()
    menus = [a.text().replace("&", "") for a in win.menuBar().actions()]
    assert menus == ["File", "Edit", "View", "Tools", "Help"]
    assert all(d.isHidden() for d in win.docks.values())  # the welcome page stands alone
    assert win.docks["Show command"].windowTitle() == "Commands"
    assert win.stack.currentWidget() is win.welcome  # nothing open yet
    assert not win.tb_mode_actions["blink"].isVisible()


def test_status_bar_and_commands(win, night):
    assert win.open_file(night[0])
    open_docks = [n for n, d in win.docks.items() if not d.isHidden()]
    assert set(open_docks) == {"Header", "Histogram", "Project"}  # one tabbed sidebar, with the first file
    assert win.stack.currentWidget() is win.canvas
    assert "target_R_01.fits" in win.file_label.text() and "128×128" in win.file_label.text()
    assert "median" in win.file_label.toolTip()
    assert win.sat_label.isVisibleTo(win) and "saturated" in win.sat_label.text()
    assert win.cmd_button.text().startswith("› fitskit stats")
    win.toggle_commands()
    assert not win.docks["Show command"].isHidden()
    win.cmd_panel.copy_last()
    from PySide6.QtGui import QGuiApplication
    assert QGuiApplication.clipboard().text() == win.commands[-1]


def test_compare_switches_appear_only_when_comparing(win, night):
    win.open_file(night[0])
    assert not win.tb_mode_actions["compare"].isVisible()
    win.open_comparison(night[1], "blink")
    assert all(a.isVisible() for a in win.tb_mode_actions.values())
    assert win.tb_mode_actions["blink"].isChecked() and win.mode_actions["blink"].isChecked()
    assert "A: target_R_01.fits" in win.file_label.text()
    win.tb_mode_actions["compare"].trigger()
    assert win.mode == "compare" and win.mode_actions["compare"].isChecked()
    win.open_file(night[0])
    assert not win.tb_mode_actions["compare"].isVisible()


def test_display_settings_popup(win, night):
    dlg = win.show_display_dialog()
    assert dlg.isVisible() and not dlg.isModal()
    win.open_file(night[0])
    assert not dlg.form.isRowVisible(dlg.hdu_box) and not dlg.form.isRowVisible(dlg.plane_spin)
    dlg.stretch_box.setCurrentText("asinh")
    dlg.stretch_box.activated.emit(dlg.stretch_box.currentIndex())
    assert win.display.stretch == "asinh" and "--stretch asinh" in win.commands[-1]
    dlg.min_edit.setText("400")
    dlg.max_edit.setText("900")
    dlg.apply_button.click()
    assert win.display.scale == "manual" and "--min 400" in win.commands[-1]


def test_zoom_and_pan_tools_are_exclusive(win, night):
    win.open_file(night[0])
    win.act_zoom.setChecked(True)
    assert "zoom" in win._nav_mode()
    win.act_pan.setChecked(True)
    assert "pan" in win._nav_mode() and not win.act_zoom.isChecked()
    win.act_pan.setChecked(False)
    assert win._nav_mode() == ""
    win.zoom_fit()


def test_theme_toggle_is_remembered(win, night, tmp_path):
    from fitskit import theme
    from PySide6.QtWidgets import QApplication
    win.open_file(night[0])
    assert theme.current() == "dark" and win.theme_button.text() == "Light theme"
    win.act_light.setChecked(True)
    assert theme.current() == "light"
    assert (tmp_path / "home" / "theme.txt").read_text().strip() == "light"
    assert theme.colors("light")["bg"] in QApplication.instance().styleSheet()
    assert win.fig.get_facecolor()[:3] != (0, 0, 0)
    assert win.theme_button.text() == "Dark theme"
    win.theme_button.click()
    assert theme.current() == "dark"


def test_recent_files_and_welcome(win, night):
    win.open_file(night[0])
    win.open_file(night[1])
    assert [os.path.basename(p) for p in win.recent_files()] == ["target_R_02.fits", "target_R_01.fits"]
    win.a = None
    win.redraw()
    assert win.stack.currentWidget() is win.welcome and win.welcome.recent.count() == 2
    win._fill_recent()
    assert len(win.recent_menu.actions()) == 2


def test_jobs_show_in_the_status_bar(win):
    win.job_started("Cleaning cosmic rays")
    assert win.job_label.isVisibleTo(win) and not win.act_clean.isEnabled()
    win.job_progress(1, 4, "frame 2 of 4")
    assert win.job_bar.maximum() == 4 and win.job_label.text() == "frame 2 of 4"
    win.job_finished()
    assert win.job_label.isHidden() and win.act_clean.isEnabled()


def test_popups_and_reset(win, night):
    box = win.show_shortcuts()
    assert "Ctrl+D" in box.text() and "Ctrl+Shift+L" in box.text()
    box.close()
    about = win.show_about()
    assert "fitskit" in about.text()
    about.close()
    win.set_project(Project.create(win.tutorial_dir.parent / "p"))
    win.raise_dock("Photometry")
    win.reset_layout()
    assert win.docks["Photometry"].isHidden()
    panel = win.phot_panel
    dlg = panel.radius_dialog()
    dlg.findChild(type(panel.radius)).setValue(6)
    dlg.accept()
    assert panel.radius.value() == 6 and panel.radius_label.text() == "radius 6 px"
    assert [a.text() for a in panel.more_menu.actions() if a.text()][:2] == ["Measure several frames…",
                                                                             "Real magnitudes…"]


def test_ai_controls_hidden_while_ai_is_off(win):
    assert not win.header_panel.ai_button.isVisibleTo(win)
    assert not win.results_panel.ai_box.isVisibleTo(win.results_panel)


def test_job_callbacks_run_on_the_gui_thread(win):
    """Real background jobs: every callback must run on the GUI thread (on Windows, touching the
    window from the worker thread crashed the app when Measure, Clean, Align or Real magnitudes ended)."""
    import time
    from PySide6.QtCore import QThread
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    gui = app.thread()
    win.jobs.sync = False
    seen = {}

    def work(progress):
        progress(1, 2, "half")
        return 42

    def done(r):
        seen["done"] = (r, QThread.currentThread() is gui or QThread.currentThread() == gui)

    def fail(m):
        seen["failed"] = (m, QThread.currentThread() == gui)

    progress_threads = []
    orig = win.job_progress
    win.job_progress = lambda *a: (progress_threads.append(QThread.currentThread() == gui), orig(*a))
    finished = []
    orig_fin = win.job_finished
    win.job_finished = lambda: (finished.append(QThread.currentThread() == gui), orig_fin())
    win.jobs.run("Test job", work, done)
    win.jobs.run("Failing job", lambda p: (_ for _ in ()).throw(ValueError("nope")), done, fail)
    t0 = time.time()
    while (win.jobs.running or len(finished) < 2) and time.time() - t0 < 10:
        app.processEvents()
        time.sleep(0.01)
    assert seen["done"] == (42, True)
    assert seen["failed"] == ("nope", True)
    assert progress_threads and all(progress_threads)
    assert finished == [True, True] and not win.jobs.running


def test_theme_switch_after_wizard(win):
    """Switching theme after the calibration wizard was opened crashed on Windows: the app style
    object must not be replaced on every switch."""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    win.open_wizard()
    app.processEvents()
    win._wizard.close()
    for i in range(6):
        win.act_light.trigger()
        app.processEvents()
    assert app.property("fitskit_fusion")  # Fusion was set once, not on every switch
