"""Phase 6: real magnitudes (zero point from reference stars)."""

import csv
import os
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from typer.testing import CliRunner

from fitskit.cli import app
from fitskit.core import zeropoint as zpm
from fitskit.core.display import safe_wcs
from fitskit.project import Project
from fitskit.sample import EXPTIME, STARS, VARIABLE_AMPLITUDE, make_sample_night, true_mag, variable_delta_mag

runner = CliRunner()
SIZE = 256


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("FITSKIT_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("FITSKIT_AI", raising=False)


@pytest.fixture(scope="module")
def night(tmp_path_factory):
    """The practice night, run through calibrate, clean and align once for all tests."""
    root = tmp_path_factory.mktemp("p6") / "practice"
    make_sample_night(root, size=SIZE)
    res = runner.invoke(app, ["run", str(root / "pipeline.yaml")])
    assert res.exit_code == 0, res.output
    out = root / "night" / "output"
    return {"root": root, "aligned": sorted(out.glob("*_aligned.fits")), "cal": sorted(out.glob("*_cal.fits")),
            "refs": root / "references.csv", "v": (STARS["V"][0] * SIZE / 512, STARS["V"][1] * SIZE / 512)}


def truth_v(i):
    return true_mag(STARS["V"][2]) + variable_delta_mag(i)


# ------------------------------------------------------------- maths --

def test_zero_point_ignores_an_outlier_and_weights_by_error():
    rng = np.random.default_rng(1)
    inst = rng.uniform(-9, -5, 12)
    err = np.full(12, 0.01)
    known = inst + 21.0 + rng.normal(0, 0.01, 12)
    known[3] += 0.8  # a variable star or a wrong catalogue value
    zp, zp_err, used = zpm.zero_point(known, inst, err, err)
    assert zp == pytest.approx(21.0, abs=0.01)
    assert not used[3] and used.sum() == 11
    assert 0.002 < zp_err < 0.02
    # many faint, noisy stars can't outvote a few precise bright ones
    known2 = np.r_[inst[:3] + 21.0, inst[3:] + 21.15]
    err2 = np.r_[np.full(3, 0.005), np.full(9, 0.2)]
    zp2, _, _ = zpm.zero_point(known2, inst, np.zeros(12), err2)
    assert zp2 == pytest.approx(21.0, abs=0.03)


def test_zero_point_with_one_star_uses_its_errors():
    zp, err, used = zpm.zero_point([15.0], [-6.0], [0.03], [0.04])
    assert zp == 21.0 and used.all()
    assert err == pytest.approx(np.sqrt(0.03 ** 2 + 0.04 ** 2 + 0.01 ** 2), abs=1e-6)
    with pytest.raises(ValueError):
        zpm.zero_point([np.nan], [1.0])


def test_read_references_formats(tmp_path):
    p = tmp_path / "r.csv"
    p.write_text("\ufeffName,X,Y,Mag\nA,10,20,12.5\nB,30,40,\nC,50,60,13.1\n", encoding="utf-8")
    refs = zpm.read_references(p)
    assert [r.name for r in refs] == ["A", "C"] and refs[0].x == 10 and refs[0].mag_err == 0
    bad = tmp_path / "bad.csv"
    bad.write_text("name,mag\nA,12\n")
    with pytest.raises(ValueError, match="ra, dec"):
        zpm.read_references(bad)
    back = zpm.read_references(zpm.write_references(refs, tmp_path / "w.csv"))
    assert [(r.name, r.mag, r.x) for r in back] == [(r.name, r.mag, r.x) for r in refs]


def test_band_and_colour_conversion():
    assert zpm.band_from_filter("R") == "R" and zpm.band_from_filter("Bessell V") == "V"
    assert zpm.band_from_filter("r'") == "r" and zpm.band_from_filter("C") is None
    R, I = zpm._lupton(15.0, 15.0)
    assert R == pytest.approx(15.0 - 0.1439) and I == pytest.approx(15.0 - 0.3820)


# ------------------------------------------------------- practice data --

def test_practice_frames_have_sky_coordinates_and_references(night):
    hdr = fits.getheader(night["root"] / "Science" / "target_R_01.fits")
    assert safe_wcs(hdr) is not None
    refs = zpm.read_references(night["refs"])
    assert len(refs) >= 10 and {"C1", "C2", "C3"} <= {r.name for r in refs}
    assert "fitskit calmag" in (night["root"] / "README.txt").read_text()


def test_aligned_frames_get_the_reference_frames_wcs(night):
    w1 = safe_wcs(fits.getheader(night["aligned"][0]))
    w3 = safe_wcs(fits.getheader(night["aligned"][2]))
    assert w3 is not None
    assert np.allclose(w1.wcs.crpix, w3.wcs.crpix) and np.allclose(w1.wcs.crval, w3.wcs.crval)
    # and the sky position of star C1 lands on the same pixel as in frame 1
    c1 = next(r for r in zpm.read_references(night["refs"]) if r.name == "C1")
    x, y = w3.world_to_pixel_values(c1.ra, c1.dec)
    assert (x, y) == pytest.approx((STARS["C1"][0] * SIZE / 512, STARS["C1"][1] * SIZE / 512), abs=0.5)


def test_pipeline_yaml_ran_calmag(night):
    proj = Project.create(night["root"] / "night")
    step = next(s for s in reversed(proj.steps) if s["step"] == "calmag")
    assert step["command"].startswith("fitskit calmag")
    rows = list(csv.DictReader(open(proj.resolve(step["output"]), encoding="utf-8")))
    targets = [r for r in rows if r["role"] == "target"]
    assert len(targets) == 6
    for i, r in enumerate(targets):
        assert float(r["mag"]) == pytest.approx(truth_v(i), abs=0.04), (i, r["mag"])


def test_calmag_cli_recovers_true_magnitudes(night, tmp_path):
    out = tmp_path / "mags.csv"
    x, y = night["v"]
    res = runner.invoke(app, ["calmag", *map(str, night["aligned"]), "--ref", str(night["refs"]),
                              "--xy", f"{x},{y}", "--gain", "1.5", "-o", str(out), "-p", str(tmp_path / "proj"),
                              "--explain"])
    assert res.exit_code == 0, res.output
    assert "Zero point per frame" in res.output and "instrumental" in res.output  # --explain says what it is
    rows = list(csv.DictReader(open(out, encoding="utf-8")))
    targets = [r for r in rows if r["role"] == "target"]
    mags = [float(r["mag"]) for r in targets]
    for i, m in enumerate(mags):
        assert m == pytest.approx(truth_v(i), abs=0.03)
        assert 0 < float(targets[i]["mag_err"]) < 0.05
    assert max(mags) - min(mags) == pytest.approx(VARIABLE_AMPLITUDE, abs=0.04)
    refs = [r for r in rows if r["role"] == "reference"]
    assert sum(r["used"] == "yes" for r in refs) >= 6 * 8
    # the logged command reproduces the same file
    proj = Project.create(tmp_path / "proj")
    cmd = proj.steps[-1]["command"]
    assert cmd.startswith("fitskit calmag") and "--ref" in cmd and "--xy" in cmd


def test_calmag_cli_errors(night, tmp_path):
    f = str(night["aligned"][0])
    assert runner.invoke(app, ["calmag", f]).exit_code != 0  # neither --ref nor --catalog
    r = runner.invoke(app, ["calmag", f, "--ref", str(night["refs"]), "--catalog"])
    assert r.exit_code != 0 and "either" in r.output
    assert runner.invoke(app, ["calmag", f, "--catalog", "--band", "Q"]).exit_code != 0
    assert runner.invoke(app, ["calmag", f, "--ref", str(tmp_path / "nope.csv")]).exit_code != 0
    # a frame with no sky coordinates can't use the catalogue
    bias = str(next((night["root"] / "Bias").glob("*.fits")))
    r = runner.invoke(app, ["calmag", bias, "--catalog", "--band", "R", "-o", str(tmp_path / "m.csv")])
    assert r.exit_code != 0 and "solve" in r.output


def test_catalogue_path_with_a_fake_catalogue(night, tmp_path):
    asked = {}
    known = zpm.read_references(night["refs"])

    def fake_query(ra, dec, radius, band):
        asked.update(ra=ra, dec=dec, radius=radius, band=band)
        far = zpm.RefStar("far away", 12.0, 0.01, ra + 1.0, dec)  # outside the frame: must be dropped
        return known + [far]

    from fitskit.pipeline import run_calmag
    x, y = night["v"]
    result, cmd = run_calmag(night["aligned"][:2], catalog=True, xy=[(x, y)], out=tmp_path / "m.csv",
                             query=fake_query)
    assert asked["band"] == "R"  # from the FILTER keyword
    assert asked["ra"] == pytest.approx(150.0, abs=0.01) and 0.01 < asked["radius"] < 0.05
    assert "--catalog" in cmd
    saved = zpm.read_references(tmp_path / "m_references.csv")
    assert len(saved) == len(known)
    assert result.numbers["target1_mag"] == pytest.approx(truth_v(0), abs=0.03)


def test_apass_columns_are_read(monkeypatch):
    """APASS rows from VizieR become reference stars; R comes from r and i."""
    from astropy.table import Table
    import astroquery.vizier as vz

    t = Table({"RAJ2000": [150.0, 150.01], "DEJ2000": [2.0, 2.01], "Vmag": [14.0, 15.0], "e_Vmag": [0.02, 0.5],
               "r'mag": [13.8, 14.9], "e_r'mag": [0.02, 0.03], "i'mag": [13.6, 14.8], "e_i'mag": [0.02, 0.03]})

    class FakeVizier:
        def __init__(self, **kw):
            pass

        def query_region(self, *a, **k):
            return [t]

    monkeypatch.setattr(vz, "Vizier", FakeVizier)
    v = zpm.apass_query(150, 2, 0.1, "V")
    assert [r.mag for r in v] == [14.0]  # the second star's V error is too big
    R = zpm.apass_query(150, 2, 0.1, "R")
    assert len(R) == 2 and R[0].mag == pytest.approx(13.8 - 0.2936 * 0.2 - 0.1439)


def test_apass_falls_back_to_a_mirror(monkeypatch):
    """If the main VizieR server fails (it gave a 404 on Windows), the next mirror is tried."""
    from astropy.table import Table
    import astroquery.vizier as vz

    t = Table({"RAJ2000": [150.0], "DEJ2000": [2.0], "Vmag": [14.0], "e_Vmag": [0.02]})
    tried = []

    class FakeVizier:
        VIZIER_SERVER = "vizier.cds.unistra.fr"

        def __init__(self, **kw):
            pass

        def query_region(self, *a, **k):
            tried.append(self.VIZIER_SERVER)
            if self.VIZIER_SERVER != "vizier.cfa.harvard.edu":
                raise OSError("404 Not Found")
            return [t]

    monkeypatch.setattr(vz, "Vizier", FakeVizier)
    monkeypatch.delenv("FITSKIT_VIZIER", raising=False)
    assert [r.mag for r in zpm.apass_query(150, 2, 0.1, "V")] == [14.0]
    assert tried == ["vizier.cds.unistra.fr", "vizier.cfa.harvard.edu"]

    monkeypatch.setenv("FITSKIT_VIZIER", "my.mirror")
    tried.clear()
    with pytest.raises(ValueError, match="my.mirror"):
        FakeVizier.query_region = lambda self, *a, **k: (tried.append(self.VIZIER_SERVER), 1 / 0)
        zpm.apass_query(150, 2, 0.1, "V")
    assert tried[0] == "my.mirror" and len(tried) == len(zpm.VIZIER_MIRRORS) + 1


# ---------------------------------------------------------------- GUI --

@pytest.fixture
def qtwin(tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    monkeypatch.chdir(tmp_path)
    from fitskit.qt.main import MainWindow, make_app
    app_ = make_app()
    w = MainWindow()
    w.jobs.sync = True
    w.set_project(Project.create(tmp_path / "proj"))
    yield w
    w.close()
    w.deleteLater()
    app_.processEvents()


def test_gui_real_magnitudes(qtwin, night):
    from fitskit.qt.tools import RealMagDialog

    assert qtwin.open_file(night["aligned"][0])
    panel = qtwin.phot_panel
    assert panel.real_magnitudes_dialog() is None  # no stars yet: says so instead
    panel.add_star(*night["v"])
    dlg = RealMagDialog(panel, night["aligned"][0], str(night["root"]))
    assert dlg.problem() and "CSV" in dlg.problem()
    dlg.ref.setText(str(night["refs"]))
    assert dlg.problem() is None and dlg.ref_path() == night["refs"] and dlg.band_value() is None
    dlg.catalog.setChecked(True)
    dlg.band.setCurrentText("V")
    assert dlg.ref_path() is None and dlg.band_value() == "V" and dlg.problem() is None

    panel.real_magnitudes(night["aligned"][:3], ref=night["refs"])
    assert panel.calibrated and len(panel.rows) == 3
    assert float(panel.table.item(0, 6).text()) == pytest.approx(truth_v(0), abs=0.03)
    assert qtwin.commands[-1].startswith("fitskit calmag")
    assert qtwin.project.steps[-1]["step"] == "calmag"
    assert "zero point" in qtwin.results_panel.view.toPlainText()


def test_replay_keeps_the_calmag_step(night, tmp_path):
    from fitskit.runner import config_from_log
    cfg = config_from_log(Project.create(night["root"] / "night"), relative_to=night["root"])
    assert cfg["calmag"]["ref"] == "references.csv" and cfg["calmag"]["xy"]
