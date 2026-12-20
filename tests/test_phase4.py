"""Phase 4: practice data, self-test, tutorial mode, help text."""

import io
import os
import zipfile

import numpy as np
import pytest
from astropy.io import fits
from typer.testing import CliRunner

from fitskit import cli
from fitskit.cli import app
from fitskit.sample import SATURATION, extract_zip, make_sample_night, v_minus_c

runner = CliRunner()


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("FITSKIT_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("FITSKIT_AI", raising=False)


def test_sample_night_is_realistic(tmp_path):
    s = make_sample_night(tmp_path / "s", size=256)
    root = s["folder"]
    assert len(list((root / "Bias").glob("*.fits"))) == 8
    assert len(list((root / "Flat").glob("*.fits"))) == 5
    sci = sorted((root / "Science").glob("*.fits"))
    assert len(sci) == 6
    d, h = fits.getdata(sci[0]), fits.getheader(sci[0])
    assert d.dtype == np.uint16 and d.max() == SATURATION  # the saturated star
    assert h["EXPTIME"] == 60 and h["FILTER"] == "R" and h["IMAGETYP"] == "object"
    assert (root / "README.txt").exists() and "fitskit run pipeline.yaml" in (root / "README.txt").read_text()
    assert v_minus_c(3) - v_minus_c(0) == pytest.approx(0.30)


def test_sample_cli_and_pipeline(tmp_path, monkeypatch):
    res = runner.invoke(app, ["sample", str(tmp_path / "s"), "--frames", "3"])
    assert res.exit_code == 0, res.output
    assert len(list((tmp_path / "s" / "Science").glob("*.fits"))) == 3
    monkeypatch.chdir(tmp_path / "s")
    res = runner.invoke(app, ["run", "pipeline.yaml"])
    assert res.exit_code == 0, res.output
    assert (tmp_path / "s" / "night" / "output" / "photometry.csv").exists()


def test_zip_extraction_refuses_unsafe_paths(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Bias/b1.fits", b"x")
    files = extract_zip(zipfile.ZipFile(buf), tmp_path / "ok")
    assert files[0].name == "b1.fits"
    bad = io.BytesIO()
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../evil.txt", b"x")
    with pytest.raises(ValueError, match="unsafe"):
        extract_zip(zipfile.ZipFile(bad), tmp_path / "bad")
    assert not (tmp_path / "evil.txt").exists()


def test_sample_url_must_be_web(tmp_path):
    res = runner.invoke(app, ["sample", str(tmp_path / "s"), "--url", "file:///etc/passwd"])
    assert res.exit_code == 1 and "https://" in res.output


def test_selftest_cli_without_gui(tmp_path):
    res = runner.invoke(app, ["selftest", "--no-gui", "--keep", str(tmp_path / "st")])
    assert res.exit_code == 0, res.output
    assert "All 7 checks passed" in res.output


def test_every_command_has_help():
    import typer.main

    group = typer.main.get_command(app)
    names = list(group.commands)
    for required in ("info", "header", "stats", "preview", "gui", "explain", "bias", "flat", "calibrate",
                     "wizard", "clean", "solve", "align", "phot", "run", "replay", "sample", "selftest", "ai"):
        assert required in names
    for name in names:
        res = runner.invoke(app, [name, "--help"])
        assert res.exit_code == 0, name
        assert len(group.commands[name].help or "") > 20, f"{name} needs a longer help text"
    top = runner.invoke(app, ["--help"]).output
    assert "Examples" in top or "fitskit sample" in top


def test_gui_tutorial_flag(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "_launch_gui", lambda *a, **k: calls.append(k))
    assert runner.invoke(app, ["gui", "--tutorial"]).exit_code == 0
    assert calls[-1] == {"tutorial": True}
    assert runner.invoke(app, ["gui", "--tutorial", "--classic"]).exit_code == 1


# ------------------------------------------------------------ tutorial --

@pytest.fixture
def qtwin(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FITSKIT_SAMPLE_DIR", str(tmp_path / "practice"))
    from fitskit.qt.main import MainWindow, make_app
    app_ = make_app()
    w = MainWindow()
    w.jobs.sync = True
    yield w
    w.close()
    w.deleteLater()
    app_.processEvents()


def test_tutorial_show_me_completes_every_lesson(qtwin, tmp_path):
    tut = qtwin.open_tutorial()
    assert qtwin.tutorial_dir == tmp_path / "practice"
    assert tut.count() == 9
    for i in range(tut.count()):
        tut.go(i)
        if not tut.check():
            tut.do_it()
        assert tut.check(), f"lesson {i + 1} ({tut.lesson.title}) not done after Show me"
    assert any(c.startswith("fitskit phot") for c in qtwin.commands)
    tut.go(tut.count())  # Finish hides the panel
    assert qtwin.docks["Tutorial"].isHidden()


def test_selftest_with_gui(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from fitskit.selftest import run_selftest
    checks = run_selftest(gui=True, folder=tmp_path / "st")
    assert all(c.ok for c in checks), [(c.name, c.detail) for c in checks if not c.ok]
    assert len(checks) == 12
