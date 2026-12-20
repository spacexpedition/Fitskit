"""Phase 3: clean, solve, align, photometry, run/replay, and the AI helper (no network)."""

import json
import math
import shlex
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from typer.testing import CliRunner

from fitskit import pipeline
from fitskit.cli import app
from fitskit.core.align import align_frames
from fitskit.core.clean import clean_cosmic_rays
from fitskit.core.phot import measure, read_csv
from fitskit.core.solve import solve_frame
from fitskit.explain import ai
from fitskit.project import Project
from fitskit.runner import config_from_log, load_config, run_config, write_config

runner = CliRunner()


@pytest.fixture(autouse=True)
def ai_home(tmp_path, monkeypatch):
    """Keep AI settings and last errors out of the real ~/.fitskit; AI off unless a test turns it on."""
    monkeypatch.setenv("FITSKIT_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("FITSKIT_AI", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ASTROMETRY_NET_API_KEY", raising=False)


def _cli(args, cwd=None):
    return runner.invoke(app, [str(a) for a in args], catch_exceptions=False)


# ---------------------------------------------------------------- clean --

def test_clean_removes_cosmic_rays(stars, tmp_path):
    src = stars["paths"][0]
    out = tmp_path / "c.fits"
    r = clean_cosmic_rays(src, out)
    before = fits.getdata(src)
    after = fits.getdata(out)
    fixed = sum(after[y, x] < before[y, x] - 1000 for x, y in stars["hits"])
    assert fixed >= 0.8 * len(stars["hits"])
    assert r.numbers["cosmic_ray_pixels"] >= fixed
    assert r.settings["readnoise"] == 5.0  # from RDNOISE in the header
    # stars survive: the brightest star's peak barely changes
    x, y, _ = max(stars["stars"], key=lambda s: s[2])
    xi, yi = int(round(x)), int(round(y))
    assert after[yi - 1:yi + 2, xi - 1:xi + 2].max() > 0.9 * before[yi - 1:yi + 2, xi - 1:xi + 2].max()


# ---------------------------------------------------------------- align --

def test_align_recovers_shift(stars, tmp_path):
    outs = [tmp_path / f"a{i}.fits" for i in range(3)]
    results = align_frames(stars["paths"], outs)
    assert results[0].numbers["reference"] is True
    # frame 1 was shifted by (+4, -3): moving it back is (-4, +3)
    assert results[1].numbers["shift_x"] == pytest.approx(-4.0, abs=0.2)
    assert results[1].numbers["shift_y"] == pytest.approx(3.0, abs=0.2)
    assert results[2].numbers["shift_x"] == pytest.approx(2.5, abs=0.2)
    assert all(o.exists() for o in outs)


# ----------------------------------------------------------------- phot --

def test_phot_measures_known_flux(stars):
    x, y, flux = max(stars["stars"], key=lambda s: s[2])
    rows = measure(stars["paths"][1], positions=[(x + 4.0 + 0.7, y - 3.0 - 0.5)])  # a bit off: it re-centres
    m = rows[0]
    assert m.x == pytest.approx(x + 4.0, abs=0.3) and m.y == pytest.approx(y - 3.0, abs=0.3)
    assert m.flux == pytest.approx(flux, rel=0.05)
    assert m.fwhm == pytest.approx(3.0, abs=0.6)
    assert m.mag == pytest.approx(-2.5 * math.log10(flux / 10.0), abs=0.06)
    assert m.flag == ""
    assert m.mjd is not None


def test_phot_flags_empty_sky_and_edge(stars):
    rows = measure(stars["paths"][0], positions=[(100.0, 3.0), (5.0, 80.0)])
    assert all(r.flag for r in rows)


def test_phot_cli_writes_csv_and_logs_command(stars, tmp_path):
    proj = tmp_path / "proj"
    x, y, _ = max(stars["stars"], key=lambda s: s[2])
    res = _cli(["phot", *stars["paths"], "--xy", f"{x:.1f},{y:.1f}", "-p", proj])
    assert res.exit_code == 0, res.output
    rows = read_csv(proj / "output" / "photometry.csv")
    assert len(rows) == 3
    mags = [float(r["mag"]) for r in rows]
    assert max(mags) - min(mags) < 0.05  # the same star: a flat light curve
    step = Project(proj).steps[-1]
    assert step["step"] == "phot" and "--xy" in step["command"]


def test_phot_cli_needs_positions(stars):
    res = _cli(["phot", stars["paths"][0]])
    assert res.exit_code == 1
    assert "--xy" in res.output


# ---------------------------------------------------------------- solve --

def fake_solver(x, y, width, height, hints):
    """Pretend astrometry.net: a simple TAN WCS, 1 arcsec/pixel, centred on RA 345, Dec 9."""
    assert len(x) >= 8 and np.all(np.asarray(x) >= 1)  # 1-based positions only, never pixels
    h = fits.Header()
    h["CTYPE1"], h["CTYPE2"] = "RA---TAN", "DEC--TAN"
    h["CRPIX1"], h["CRPIX2"] = width / 2 + 0.5, height / 2 + 0.5
    h["CRVAL1"], h["CRVAL2"] = 345.0, 9.0
    h["CD1_1"], h["CD1_2"], h["CD2_1"], h["CD2_2"] = -1 / 3600, 0.0, 0.0, 1 / 3600
    return h


def test_solve_with_fake_solver(stars, tmp_path):
    r = solve_frame(stars["paths"][0], tmp_path / "w.fits", solver=fake_solver)
    assert r.numbers["pixel_scale_arcsec"] == pytest.approx(1.0, rel=1e-3)
    assert r.numbers["centre_ra_deg"] == pytest.approx(345.0, abs=0.01)
    h = fits.getheader(tmp_path / "w.fits")
    assert h["CTYPE1"] == "RA---TAN" and h["EXPTIME"] == 10.0


def test_solve_without_key_explains(stars, tmp_path):
    with pytest.raises(ValueError, match="nova.astrometry.net"):
        solve_frame(stars["paths"][0], tmp_path / "w.fits")
    res = _cli(["solve", stars["paths"][0]])
    assert res.exit_code == 1 and "ASTROMETRY_NET_API_KEY" in res.output


def test_phot_by_radec_after_solve(stars, tmp_path):
    proj = Project.create(tmp_path / "p")
    r, _ = pipeline.run_solve(stars["paths"][0], project=proj, solver=fake_solver)
    x, y, flux = max(stars["stars"], key=lambda s: s[2])
    from astropy.wcs import WCS
    sky = WCS(fits.getheader(r.output)).pixel_to_world(x, y)
    res, cmd = pipeline.run_phot([r.output], radec=[(sky.ra.deg, sky.dec.deg)], project=proj)
    row = read_csv(res.output)[0]
    assert float(row["x"]) == pytest.approx(x, abs=0.3)
    assert "--radec" in cmd


# ------------------------------------------------------- run and replay --

def test_run_pipeline_and_replay(night, tmp_path, monkeypatch):
    # add a star so photometry has something to measure
    for p in (night / "Data").glob("*.fits"):
        with fits.open(p, mode="update") as h:
            d = h[0].data.astype(float)
            yy, xx = np.mgrid[:d.shape[0], :d.shape[1]]
            d += 3000 * np.exp(-((xx - 25) ** 2 + (yy - 20) ** 2) / 2.0)
            h[0].data = np.clip(d, 0, 65535).astype(np.uint16)
    cfg_path = night / "pipeline.yaml"
    cfg_path.write_text("project: proj\nbias: Bias\nflat: Flat\nscience: Data\nclean: {readnoise: 2}\n"
                        "phot:\n  xy: [[25, 20]]\n", encoding="utf-8")
    res = _cli(["run", cfg_path])
    assert res.exit_code == 0, res.output
    proj = Project(night / "proj")
    kinds = [s["step"] for s in proj.steps]
    assert kinds == ["bias", "flat", "calibrate", "calibrate", "clean", "clean", "phot"]
    rows = read_csv(proj.output / "photometry.csv")
    assert len(rows) == 2 and all(r["mag"] for r in rows)

    # the log turns back into the same pipeline
    cfg = config_from_log(proj, relative_to=night)
    assert cfg["bias"] == "Bias" and cfg["flat"] == "Flat" and cfg["clean"] == {"readnoise": 2.0}
    assert cfg["phot"]["xy"] == [[25.0, 20.0]]
    saved = write_config(cfg, night / "again.yaml")
    assert load_config(saved)["science"] == ["Data/s0.fits", "Data/s1.fits"]

    # replay on just one frame into a new project
    monkeypatch.chdir(night)
    res = _cli(["replay", night / "proj" / "log.json", "--science", night / "Data" / "s1.fits",
                "-p", night / "proj2"])
    assert res.exit_code == 0, res.output
    assert [s["step"] for s in Project(night / "proj2").steps] == ["bias", "flat", "calibrate", "clean", "phot"]


def test_run_rejects_bad_config(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("biass: Bias\n", encoding="utf-8")
    res = _cli(["run", p])
    assert res.exit_code == 1 and "unknown setting" in res.output


def test_every_logged_command_runs(stars, tmp_path, monkeypatch):
    """The commands written to log.json reproduce the step when pasted into a terminal."""
    proj = Project.create(tmp_path / "proj")
    pipeline.run_clean(stars["paths"][0], project=proj)
    pipeline.run_align(stars["paths"], project=proj)
    pipeline.run_phot(stars["paths"][:1], xy=[(50.0, 60.0)], project=proj)
    monkeypatch.chdir(proj.folder)
    for step in proj.steps:
        args = [a.strip('"') for a in shlex.split(step["command"], posix=False)]
        assert args[0] == "fitskit"
        res = _cli(args[1:])
        assert res.exit_code == 0, (step["command"], res.output)


# ------------------------------------------------------------ AI helper --

def test_ai_off_by_default_and_never_stores_keys(monkeypatch):
    assert ai.load_settings()["ai"] == "off"
    assert not ai.enabled()
    with pytest.raises(ai.AIError):
        ai.ask("hello")
    monkeypatch.setenv("GEMINI_API_KEY", "secret-key-123")
    ai.save_settings(ai="gemini", gemini_api_key="secret-key-123")
    assert "secret" not in ai.config_file().read_text()
    assert ai.load_settings()["ai"] == "gemini"


def test_ai_prompts_are_text_only(stars):
    with pytest.raises(TypeError):
        ai.ask(np.zeros(3), {"ai": "fake"})
    hdr = fits.getheader(stars["paths"][0])
    p = ai.question_prompt("is this ok?", ai.header_summary(hdr), {"mean": 1.5, "max": 3})
    assert isinstance(p, str) and len(p) <= ai.MAX_CONTEXT + 20
    big = ai.result_prompt("x", {f"k{i}": i for i in range(2000)}, [])
    assert len(big) <= ai.MAX_CONTEXT + 20


def test_ai_cli_with_fake_provider(monkeypatch, tiny):
    res = _cli(["explain", "EXPTIME", "--ai"])
    assert res.exit_code == 0 and "AI helper is off" in res.output
    monkeypatch.setenv("FITSKIT_AI", "fake")
    res = _cli(["explain", "EXPTIME", "--ai"])
    assert "(fake AI)" in res.output
    res = _cli(["stats", tiny, "--explain"])
    assert "(fake AI)" in res.output


def test_ai_use_status_and_last_error(monkeypatch, tmp_path):
    assert _cli(["ai", "use", "ollama", "--model", "llama3.2"]).exit_code == 0
    assert json.loads(ai.config_file().read_text())["ai"] == "ollama"
    assert "ollama" in _cli(["ai", "status"]).output
    assert _cli(["ai", "use", "banana"]).exit_code == 1
    _cli(["ai", "use", "off"])
    res = _cli(["calibrate", tmp_path / "missing.fits"])
    assert res.exit_code != 0
    res = _cli(["stats", tmp_path])  # a folder: Typer refuses before fitskit runs
    res = _cli(["explain", "--last-error"])
    assert res.exit_code == 0 and "Last error" in res.output


def test_ai_unreachable_ollama_is_friendly(monkeypatch):
    s = dict(ai.DEFAULTS, ai="ollama", ollama_host="http://127.0.0.1:9")
    with pytest.raises(ai.AIError, match="Ollama"):
        ai.ask("hi", s)


def test_gemini_needs_key():
    with pytest.raises(ai.AIError, match="GEMINI_API_KEY"):
        ai.ask("hi", dict(ai.DEFAULTS, ai="gemini"))


def test_phot_on_hanle_frame(science):
    m = measure(science, positions=[(999.6, 1104.3)])[0]
    assert m.flag == "" and m.snr > 100
    assert 3.5 < m.fwhm < 6.5
