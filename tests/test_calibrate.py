import json

import numpy as np
import pytest
from astropy.io import fits

from fitskit.core import calibrate as cal
from fitskit.project import Project
from fitskit import pipeline


def test_expand_inputs(night):
    assert len(cal.expand_inputs([night / "Bias"])) == 6
    assert len(cal.expand_inputs([str(night / "Bias" / "*.fits")])) == 6
    assert len(cal.expand_inputs([night / "Bias" / "b0.fits", night / "Bias" / "b0.fits"])) == 1
    with pytest.raises(FileNotFoundError):
        cal.expand_inputs([night / "nope"])


def test_full_calibration(night, tmp_path):
    calls = []
    b = cal.make_master_bias([night / "Bias"], tmp_path / "mb.fits", progress=lambda *a: calls.append(a))
    assert calls and calls[-1][0] == calls[-1][1]  # progress reaches 100%
    assert abs(b.numbers["median"] - 100) < 1
    mb = fits.getdata(b.output)
    assert abs(mb[5, 5] - 100) < 5  # cosmic ray rejected
    assert 1.5 < b.numbers["noise_single_frame"] < 2.6

    f = cal.make_master_flat([night / "Flat"], tmp_path / "mf.fits", b.output)
    mf = fits.getdata(f.output)
    assert abs(np.median(mf) - 1) < 1e-3
    assert f.numbers["corner_to_centre"] < 0.95

    for s in sorted((night / "Data").iterdir()):
        r = cal.calibrate_frame(s, cal.calibrated_name(s, tmp_path), b.output, f.output)
        img = fits.getdata(r.output)
        # the flat is normalised to median 1, so the sky comes out at 50 x the pattern's median (~47)
        assert 44 < np.median(img) < 50
        assert np.std(img) < 3, "flat-fielding should leave an even sky, corners included"
        assert fits.getheader(r.output)["FKFLAT"] == "mf.fits"


def test_flat_sky_numbers(night, tmp_path):
    b = cal.make_master_bias([night / "Bias"], tmp_path / "mb.fits")
    f = cal.make_master_flat([night / "Flat"], tmp_path / "mf.fits", b.output)
    s = night / "Data" / "s0.fits"
    raw = fits.getdata(s).astype(float) - 100
    r = cal.calibrate_frame(s, tmp_path / "c.fits", b.output, f.output)
    img = fits.getdata(r.output)
    # raw: corners darker than centre by ~10-20%; calibrated: within 3%
    assert raw[:3, :3].mean() / raw[18:22, 23:27].mean() < 0.9
    assert abs(img[:3, :3].mean() / img[18:22, 23:27].mean() - 1) < 0.03


def test_shape_mismatch(night, tmp_path):
    fits.PrimaryHDU(np.zeros((10, 10), np.uint16)).writeto(night / "Bias" / "odd.fits")
    with pytest.raises(ValueError, match="not all the same size"):
        cal.make_master_bias([night / "Bias"], tmp_path / "x.fits")


def test_filter_mismatch_warning(night, tmp_path):
    b = cal.make_master_bias([night / "Bias"], tmp_path / "mb.fits")
    f = cal.make_master_flat([night / "Flat"], tmp_path / "mf.fits", b.output)
    s = tmp_path / "v.fits"
    d, h = fits.getdata(night / "Data" / "s0.fits", header=True)
    h["FILTER"] = "V"
    fits.writeto(s, d, h)
    r = cal.calibrate_frame(s, tmp_path / "vc.fits", b.output, f.output)
    assert any("filter V" in w for w in r.warnings)


def test_project_log(night, tmp_path):
    proj = Project.create(tmp_path / "proj")
    assert (proj.folder / "raw").is_dir() and (proj.folder / "output").is_dir()
    r1, c1 = pipeline.run_bias([night / "Bias"], project=proj)
    r2, c2 = pipeline.run_flat([night / "Flat"], project=proj)          # bias taken from the project
    r3, c3 = pipeline.run_calibrate(night / "Data" / "s0.fits", project=proj)
    log = json.loads(proj.log_path.read_text())
    assert [s["step"] for s in log["steps"]] == ["bias", "flat", "calibrate"]
    assert log["steps"][1]["settings"]["bias"] == "output/master_bias.fits"
    assert log["steps"][2]["output"] == "output/s0_cal.fits"
    assert c2.startswith("fitskit flat ") and "--bias output/master_bias.fits" in c2.replace("\\", "/")
    assert proj.latest("flat") == proj.output / "master_flat.fits"
    assert Project.find(proj.folder).log_path == proj.log_path


@pytest.mark.slow
def test_hanle_master_bias(science, tmp_path):
    bias_dir = science.parent.parent / "Bias"
    r = cal.make_master_bias([bias_dir], tmp_path / "mb.fits")
    assert r.numbers["frames"] == 18
    assert abs(r.numbers["median"] - 374.8) < 1.0
    assert 8 < r.numbers["noise_single_frame"] < 12
    f = cal.make_master_flat([science.parent.parent / "Flat"], tmp_path / "mf.fits", r.output)
    assert f.numbers["filter"] == "R" and 0.6 < f.numbers["corner_to_centre"] < 0.8
    c = cal.calibrate_frame(science, tmp_path / "c.fits", r.output, f.output)
    assert abs(c.numbers["median_after"] - 65) < 5
