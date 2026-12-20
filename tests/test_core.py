import numpy as np
import pytest

from fitskit import core
from fitskit.explain import explain_keyword


def test_list_hdus_tiny(tiny):
    hdus = core.list_hdus(tiny)
    assert [h.kind for h in hdus] == ["Primary", "Image", "BinTable"]
    assert hdus[0].shape == (10, 10) and hdus[0].dtype == "uint16"
    assert hdus[1].size_text == "6 x 4" and hdus[1].dtype == "float32"
    assert not hdus[2].has_image


def test_load_image_picks_first_image(tiny):
    data, hdr, idx = core.load_image(tiny)
    assert idx == 0 and data.dtype == np.float64 and data[0, 0] == 65535


def test_load_image_bad_hdu(tiny):
    with pytest.raises(ValueError, match="no image"):
        core.load_image(tiny, hdu=2)
    with pytest.raises(ValueError, match="does not exist"):
        core.load_image(tiny, hdu=9)


def test_stats_ignores_nan(tiny):
    data, hdr, _ = core.load_image(tiny, hdu=1)
    s = core.image_stats(data, hdr)
    assert s["bad_pixels"] == 18 and s["mean"] == 5.0 and s["saturated_pixels"] is None


def test_stats_saturation(tiny):
    data, hdr, _ = core.load_image(tiny)
    s = core.image_stats(data, hdr)
    assert s["saturation_level"] == 65535 and s["saturated_pixels"] == 1


def test_stats_saturation_override_and_pileup():
    data = np.full((10, 10), 100.0)
    data[:3, :3] = 16380
    s = core.image_stats(data, None, saturation=16000)
    assert s["saturated_pixels"] == 9 and s["pixels_at_max"] == 9


def test_find_keywords(tiny):
    hdr = core.list_hdus(tiny)[0].header
    assert [k for k, *_ in core.find_keywords(hdr, "exp")] == ["EXPTIME"]
    assert [k for k, *_ in core.find_keywords(hdr, "NAXIS?")] == ["NAXIS1", "NAXIS2"]


def test_glossary():
    assert "bits" in explain_keyword("bitpix")
    assert "axis 3" in explain_keyword("NAXIS3") or "planes" in explain_keyword("NAXIS3")
    assert explain_keyword("MYKEY", "something custom") == "(from the file) something custom"
    assert explain_keyword("NOPE") is None


def test_preview(tiny, tmp_path):
    out = core.save_preview(tiny, tmp_path / "p.png")
    assert out.stat().st_size > 0


# --- real Hanle frame ------------------------------------------------------

def test_science_frame(science):
    hdus = core.list_hdus(science)
    assert len(hdus) == 1 and hdus[0].size_text == "2056 x 2048" and hdus[0].dtype == "uint16"
    keys = dict((k, v) for k, v, _ in core.key_values(hdus[0].header))
    assert keys["OBJECT"] == "NGC7469_PSP" and keys["EXPTIME"] == 60 and keys["FILTER"].strip() == "R"


def test_science_stats(science):
    data, hdr, _ = core.load_image(science)
    s = core.image_stats(data, hdr)
    assert data.shape == (2048, 2056)
    assert s["min"] <= s["median"] <= s["max"] <= 65535
    lo, hi = core.zscale_limits(data)
    assert lo < s["median"] < hi
