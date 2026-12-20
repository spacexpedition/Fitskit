import os
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits

# The FIST sample data sits next to this package: FIST/pranav/Filter.
# Set FITSKIT_SAMPLE_DATA to point somewhere else.
SAMPLE = Path(os.environ.get("FITSKIT_SAMPLE_DATA", Path(__file__).resolve().parents[2] / "pranav" / "Filter"))


@pytest.fixture(autouse=True)
def _own_settings_folder(tmp_path_factory, monkeypatch):
    """Never write recent files, theme or AI settings into the user's real ~/.fitskit."""
    if not os.environ.get("FITSKIT_HOME", "").startswith(str(tmp_path_factory.getbasetemp())):
        monkeypatch.setenv("FITSKIT_HOME", str(tmp_path_factory.mktemp("fitskit_home")))


_REAL_CURRENT_USER = None


@pytest.fixture(autouse=True, scope="session")
def _signed_in():
    """Tests run as a signed-in test user (test_auth.py checks the real sign-in).
    Session-wide, so module fixtures that run commands are signed in too."""
    global _REAL_CURRENT_USER
    from fitskit import auth
    _REAL_CURRENT_USER = auth.current_user
    user = auth.User("tester@example.com", "Test User", "0", 0.0, 4e9)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(auth, "current_user", lambda: user)
        yield


@pytest.fixture
def real_auth(monkeypatch):
    from fitskit import auth
    monkeypatch.setattr(auth, "current_user", _REAL_CURRENT_USER)
    return auth


@pytest.fixture
def science():
    p = SAMPLE / "Data" / "data.fits"
    if not p.exists():
        pytest.skip(f"sample data not found at {p}")
    return p


@pytest.fixture
def tiny(tmp_path):
    """A small uint16 image with a primary HDU, a float extension and a table."""
    data = np.arange(100, dtype=np.uint16).reshape(10, 10)
    data[0, 0] = 65535
    prim = fits.PrimaryHDU(data)
    prim.header["EXPTIME"] = (30.0, "seconds")
    prim.header["OBJECT"] = "TEST"
    prim.header["MYKEY"] = (1, "something custom")
    ext = fits.ImageHDU(np.full((4, 6), np.nan, dtype=np.float32), name="SCI")
    ext.data[1:3, 1:4] = 5.0
    tab = fits.BinTableHDU.from_columns([fits.Column(name="x", format="E", array=[1.0, 2.0])], name="CAT")
    path = tmp_path / "tiny.fits"
    fits.HDUList([prim, ext, tab]).writeto(path)
    return path


@pytest.fixture
def night(tmp_path):
    """A tiny synthetic night: 6 bias, 5 flats (vignetted), 2 science frames with known sky.

    bias level 100, read noise 2; flat pattern = 1 at centre falling to 0.8 at the edge;
    science sky = 50 counts * flat pattern + bias. After calibration the sky should be 50 everywhere.
    """
    rng = np.random.default_rng(42)
    ny, nx = 40, 50
    yy, xx = np.mgrid[:ny, :nx]
    pattern = 1 - 0.2 * (((xx - nx / 2) / (nx / 2)) ** 2 + ((yy - ny / 2) / (ny / 2)) ** 2) / 2
    root = tmp_path / "night"
    for d in ("Bias", "Flat", "Data"):
        (root / d).mkdir(parents=True)

    def write(path, data, **hdr):
        h = fits.Header()
        for k, v in hdr.items():
            h[k.replace("_", "-")] = v
        fits.PrimaryHDU(np.clip(np.round(data), 0, 65535).astype(np.uint16), h).writeto(path)

    for i in range(6):
        b = 100 + rng.normal(0, 2, (ny, nx))
        if i == 0:
            b[5, 5] = 5000  # a cosmic ray, should be rejected
        write(root / "Bias" / f"b{i}.fits", b, IMAGETYP="bias", EXPTIME=0.0)
    for i, level in enumerate([10000, 12000, 11000, 9000, 10500]):
        write(root / "Flat" / f"f{i}.fits", 100 + level * pattern + rng.normal(0, 3, (ny, nx)),
              IMAGETYP="flat", EXPTIME=5.0, FILTER="R")
    for i in range(2):
        write(root / "Data" / f"s{i}.fits", 100 + 50 * pattern + rng.normal(0, 0.5, (ny, nx)),
              IMAGETYP="object", EXPTIME=60.0, FILTER="R", OBJECT="TEST", DATE_OBS="2022-09-19")
    return root


def _star_field(nx=200, ny=160, shift=(0.0, 0.0), seed=1, n=25, sky=100.0, cosmics=0, exptime=10.0):
    """A synthetic star field (Gaussian stars, FWHM ~3 px) with optional cosmic-ray hits."""
    rng = np.random.default_rng(seed)
    star_rng = np.random.default_rng(7)  # the same stars in every frame
    xs = star_rng.uniform(15, nx - 15, n)
    ys = star_rng.uniform(15, ny - 15, n)
    fl = star_rng.uniform(2000, 30000, n)
    yy, xx = np.mgrid[:ny, :nx]
    img = np.full((ny, nx), sky)
    sig = 3.0 / 2.355
    for x, y, f in zip(xs + shift[0], ys + shift[1], fl):
        img += f / (2 * np.pi * sig ** 2) * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * sig ** 2))
    img = rng.poisson(img).astype(float)
    hits = []
    for _ in range(cosmics):
        cx, cy = int(rng.integers(5, nx - 5)), int(rng.integers(5, ny - 5))
        img[cy, cx] += 3000
        hits.append((cx, cy))
    return img.astype(np.float32), list(zip(xs, ys, fl)), hits


@pytest.fixture
def stars(tmp_path):
    """Three star-field frames (the 2nd and 3rd shifted) plus truths: dict with paths, stars, hits."""
    root = tmp_path / "stars"
    root.mkdir()
    paths, all_hits = [], []
    for i, shift in enumerate([(0, 0), (4.0, -3.0), (-2.5, 1.5)]):
        img, truth, hits = _star_field(shift=shift, seed=i + 1, cosmics=20 if i == 0 else 0)
        h = fits.Header()
        h["EXPTIME"] = 10.0
        h["DATE-OBS"] = "2022-09-19"
        h["TIME-OBS"] = f"20:0{i}:00"
        h["RDNOISE"] = 5.0
        p = root / f"f{i}.fits"
        fits.PrimaryHDU(img, h).writeto(p)
        paths.append(p)
        all_hits.append(hits)
    return {"paths": paths, "stars": truth, "hits": all_hits[0], "root": root}
