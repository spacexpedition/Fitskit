"""Practice data: `fitskit sample` makes a small, realistic night of frames, offline.

It is made up (no permission or download needed) but behaves like the real thing:
bias frames with read noise, vignetted twilight flats, and a series of science frames
with a variable star, steady comparison stars, cosmic rays, hot pixels, a dead column,
a saturated star and a slight telescope drift between frames. The answers are known,
so a workshop can check its results: see the README.txt written next to the frames.

`fitskit sample --url URL` instead downloads and unpacks a zip of real frames that a
workshop organiser has put online.
"""

from __future__ import annotations

import math
import zipfile
from pathlib import Path

import numpy as np
from astropy.io import fits

SIZE = 512
BIAS_LEVEL = 380.0
READ_NOISE = 9.0       # ADU
GAIN = 1.5             # electrons per ADU
SATURATION = 16383     # 14-bit camera, like the Hanle SBIG frames
EXPTIME = 60.0
SKY = 120.0            # sky counts per pixel in one science frame (before the flat)
FWHM = 3.2
DEAD_COLUMN = 431
HOT_PIXELS = [(57, 300), (210, 77), (333, 333), (480, 150), (99, 444)]

# (x, y, counts in 60 s). Star V is variable, C1..C3 are steady comparison stars, S saturates.
STARS = {
    "V": (256.0, 250.0, 60000.0),
    "C1": (180.0, 320.0, 80000.0),
    "C2": (340.0, 190.0, 45000.0),
    "C3": (120.0, 140.0, 30000.0),
    "S": (400.0, 400.0, 1.2e6),
}
# Made-up sky position and pixel scale, so the practice frames have sky coordinates (WCS)
FIELD_RA, FIELD_DEC = 150.0, 2.0   # degrees; no real stars are meant
PIXEL_SCALE = 0.6                  # arcsec per pixel
ZERO_POINT = 22.0                  # true R zero point: mag = ZERO_POINT - 2.5 log10(counts per second)
VARIABLE_AMPLITUDE = 0.30   # magnitudes, peak to peak
VARIABLE_PERIOD_FRAMES = 6


def _pattern(ny, nx):
    """Vignetting: 1 in the centre falling to about 0.75 in the corners."""
    yy, xx = np.mgrid[:ny, :nx]
    r2 = ((xx - nx / 2) / (nx / 2)) ** 2 + ((yy - ny / 2) / (ny / 2)) ** 2
    return 1 - 0.125 * r2


def variable_delta_mag(i: int, n: int = VARIABLE_PERIOD_FRAMES) -> float:
    """How much fainter star V is in frame i than at its brightest (magnitudes)."""
    return VARIABLE_AMPLITUDE / 2 * (1 - math.cos(2 * math.pi * i / n))


def _wcs(size: int, dx: float = 0.0, dy: float = 0.0):
    """The frame's sky coordinates: north up, east left, centred on FIELD_RA/DEC in frame 1."""
    from astropy.wcs import WCS

    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crpix = [size / 2 + 1 + dx, size / 2 + 1 + dy]  # FITS pixels count from 1
    w.wcs.crval = [FIELD_RA, FIELD_DEC]
    w.wcs.cd = [[-PIXEL_SCALE / 3600, 0], [0, PIXEL_SCALE / 3600]]
    return w


def true_mag(counts_60s: float) -> float:
    """The made-up 'catalogue' R magnitude of a star with these counts in 60 s."""
    return ZERO_POINT - 2.5 * math.log10(counts_60s / EXPTIME)


def _header(kind, exptime, filt, i, obj=None):
    h = fits.Header()
    h["IMAGETYP"] = (kind, "frame type")
    h["EXPTIME"] = (exptime, "exposure time in seconds")
    h["FILTER"] = (filt, "filter")
    h["DATE-OBS"] = ("2026-01-15", "UTC date of the observation")
    minutes = {"bias": 0, "flat": 30, "object": 120}[kind] + i * 2
    h["TIME-OBS"] = (f"{18 + minutes // 60:02d}:{minutes % 60:02d}:00", "UTC start time")
    h["GAIN"] = (GAIN, "electrons per ADU")
    h["RDNOISE"] = (READ_NOISE, "read noise in ADU")
    h["TELESCOP"] = ("fitskit practice telescope", "made-up data")
    h["INSTRUME"] = ("fitskit practice camera", "made-up data")
    h["XBINNING"], h["YBINNING"] = 1, 1
    if obj:
        h["OBJECT"] = (obj, "target name")
    return h


def _write(path, data, header):
    data = np.clip(np.round(data), 0, SATURATION).astype(np.uint16)
    fits.PrimaryHDU(data, header).writeto(path, overwrite=True)


def make_sample_night(folder: str | Path, n_science: int = 6, n_bias: int = 8, n_flat: int = 5,
                      seed: int = 2026, size: int = SIZE) -> dict:
    """Write Bias/, Flat/, Science/, README.txt and pipeline.yaml into folder. Returns a summary."""
    folder = Path(folder)
    rng = np.random.default_rng(seed)
    ny = nx = size
    scale = size / SIZE
    pattern = _pattern(ny, nx)
    bias_struct = 3.0 * np.sin(np.arange(nx) / 37.0)[None, :]  # a faint fixed column pattern
    dirs = {k: folder / k for k in ("Bias", "Flat", "Science")}
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)

    def bias_frame():
        return BIAS_LEVEL + bias_struct + rng.normal(0, READ_NOISE, (ny, nx))

    def add_defects(img, exptime):
        for x, y in HOT_PIXELS:
            if x < nx and y < ny:
                img[int(y * scale), int(x * scale)] += 40 * exptime
        col = int(DEAD_COLUMN * scale)
        img[:, col] = BIAS_LEVEL + rng.normal(0, READ_NOISE, ny)  # no light reaches it
        return img

    for i in range(n_bias):
        _write(dirs["Bias"] / f"bias_{i + 1:02d}.fits", bias_frame(), _header("bias", 0.0, "C", i))

    for i in range(n_flat):
        level = 18000 * (0.85 ** i)  # twilight fading: each flat a bit fainter
        light = level * pattern
        img = bias_frame() + rng.poisson(light * GAIN) / GAIN
        _write(dirs["Flat"] / f"flat_R_{i + 1:02d}.fits", add_defects(img, 0), _header("flat", 5.0 + 3 * i, "R", i))

    yy, xx = np.mgrid[:ny, :nx]
    sig = FWHM / 2.355
    field = [(rng.uniform(10, nx - 10), rng.uniform(10, ny - 10), rng.uniform(800, 8000)) for _ in range(40)]
    truth = []
    for i in range(n_science):
        dx, dy = 1.5 * i, -1.0 * i  # the telescope drifts a little
        sky = np.full((ny, nx), SKY)
        for name, (x, y, flux) in STARS.items():
            f = flux * (10 ** (-0.4 * variable_delta_mag(i)) if name == "V" else 1.0)
            x, y = x * scale + dx, y * scale + dy
            sky += f / (2 * np.pi * sig ** 2) * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * sig ** 2))
        for x, y, f in field:  # fainter field stars, the same in every frame
            x, y = x + dx, y + dy
            sky += f / (2 * np.pi * sig ** 2) * np.exp(
                -((xx - x) ** 2 + (yy - y) ** 2) / (2 * sig ** 2))
        img = bias_frame() + rng.poisson(sky * pattern * GAIN) / GAIN
        img = add_defects(img, EXPTIME)
        for _ in range(25):  # cosmic rays: sharp single or double pixels
            cx, cy = int(rng.integers(2, nx - 2)), int(rng.integers(2, ny - 2))
            if any(math.hypot(cx - (x * scale + dx), cy - (y * scale + dy)) < 20 for x, y, _ in STARS.values()):
                continue  # keep the measured stars clean, so the known answers hold
            img[cy, cx] += rng.uniform(800, 5000)
            if rng.random() < 0.4:
                img[cy, cx + 1] += rng.uniform(300, 2000)
        hdr = _header("object", EXPTIME, "R", i, obj="PRACTICE-VAR")
        w = _wcs(nx, dx, dy)
        hdr.update(w.to_header())
        for key in ("PC1_1", "PC1_2", "PC2_1", "PC2_2", "CDELT1", "CDELT2"):
            hdr.remove(key, ignore_missing=True)
        for (a, b), v in np.ndenumerate(w.wcs.cd):  # the CD matrix form, common in real data
            hdr[f"CD{a + 1}_{b + 1}"] = (float(v), "degrees per pixel")
        _write(dirs["Science"] / f"target_R_{i + 1:02d}.fits", img, hdr)
        truth.append({"frame": i + 1, "shift": (dx, dy), "variable_delta_mag": variable_delta_mag(i)})

    refs = _write_references(folder / "references.csv", nx, scale, field)
    v, c1 = STARS["V"], STARS["C1"]
    (folder / "README.txt").write_text(f"""fitskit practice night (made-up data, safe to share)

Bias/     {n_bias} bias frames (0 s): level about {BIAS_LEVEL:.0f} ADU, read noise {READ_NOISE} ADU
Flat/     {n_flat} R-band twilight flats, vignetted (corners about 75% of the centre)
Science/  {n_science} frames of PRACTICE-VAR, {EXPTIME:.0f} s each, 2 minutes apart

Things to find:
  - star V at about x={v[0] * scale:.0f}, y={v[1] * scale:.0f} in frame 1 changes brightness by {VARIABLE_AMPLITUDE} mag
  - comparison star C1 at about x={c1[0] * scale:.0f}, y={c1[1] * scale:.0f} stays constant (also C2 {STARS['C2'][0] * scale:.0f},{STARS['C2'][1] * scale:.0f} and C3 {STARS['C3'][0] * scale:.0f},{STARS['C3'][1] * scale:.0f})
  - the telescope drifts 1.5 px right and 1 px down per frame: align before photometry
  - star S at {STARS['S'][0] * scale:.0f},{STARS['S'][1] * scale:.0f} is saturated ({SATURATION} ADU): never measure it
  - cosmic rays, {len(HOT_PIXELS)} hot pixels and a dead column at x={int(DEAD_COLUMN * scale)}

Try:
  fitskit run pipeline.yaml
  or step by step: fitskit bias Bias -p night ; fitskit flat Flat -p night ;
  fitskit calibrate Science -p night ; fitskit clean night/output/*_cal.fits -p night ;
  fitskit align night/output/*_clean.fits -p night ;
  fitskit phot night/output/*_aligned.fits --xy "{v[0] * scale:.0f},{v[1] * scale:.0f}" --xy "{c1[0] * scale:.0f},{c1[1] * scale:.0f}" -p night
  Then V minus C1 in photometry.csv should go from about {v_minus_c(0, scale):.2f} to {v_minus_c(n_science // 2, scale):.2f} mag and back.

Real magnitudes:
  the frames have (made-up) sky coordinates and references.csv lists {len(refs)} stars with known R
  magnitudes, like a catalogue would. Then
  fitskit calmag night/output/*_aligned.fits --ref references.csv --xy "{v[0] * scale:.0f},{v[1] * scale:.0f}" -p night
  gives star V's real R magnitude: {true_mag(v[2]):.2f} at its brightest, {true_mag(v[2]) + VARIABLE_AMPLITUDE:.2f} at its faintest.
  The zero point should come out near {ZERO_POINT + 2.5 * math.log10(float(np.median(pattern))):.2f}: {ZERO_POINT:.2f} for the raw light, less the
  {-2.5 * math.log10(float(np.median(pattern))):.2f} mag the master flat takes because it is scaled to its median (vignetted) level.
""", encoding="utf-8")
    (folder / "pipeline.yaml").write_text(f"""# fitskit pipeline for the practice night. Run it with:  fitskit run pipeline.yaml
project: night
bias: Bias
flat: Flat
science: Science
clean: true
solve: false
align: true
phot:
  xy: [[{v[0] * scale:.1f}, {v[1] * scale:.1f}], [{c1[0] * scale:.1f}, {c1[1] * scale:.1f}]]
calmag:                 # real magnitudes from the stars in references.csv
  ref: references.csv
  xy: [[{v[0] * scale:.1f}, {v[1] * scale:.1f}]]
""", encoding="utf-8")
    return {"folder": folder, "references": folder / "references.csv", "bias": n_bias, "flat": n_flat, "science": n_science, "truth": truth,
            "variable_xy": (v[0] * scale, v[1] * scale), "comparison_xy": (c1[0] * scale, c1[1] * scale)}


def _write_references(path: Path, size: int, scale: float, field) -> list:
    """references.csv: the steady named stars and the brighter field stars, with true R mags."""
    import csv

    w = _wcs(size)
    stars = [(n, x * scale, y * scale, f) for n, (x, y, f) in STARS.items() if n in ("C1", "C2", "C3")]
    stars += [(f"F{k + 1}", x, y, f) for k, (x, y, f) in enumerate(field) if f > 3000
              and 25 < x < size - 25 and 25 < y < size - 25]
    rows = []
    for name, x, y, f in stars:
        ra, dec = w.pixel_to_world_values(x, y)
        rows.append({"name": name, "ra": f"{float(ra):.6f}", "dec": f"{float(dec):.6f}",
                     "mag": f"{true_mag(f):.3f}", "mag_err": "0.010"})
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=["name", "ra", "dec", "mag", "mag_err"])
        wr.writeheader()
        wr.writerows(rows)
    return rows


def v_minus_c(i: int, scale: float = 1.0) -> float:
    """The expected instrumental V - C1 magnitude difference in frame i (0-based)."""
    return -2.5 * math.log10(STARS["V"][2] / STARS["C1"][2]) + variable_delta_mag(i)


MAX_DOWNLOAD = 1 << 30   # 1 GB: a practice zip is far smaller
MAX_UNPACKED = 4 << 30   # 4 GB unpacked, so a "zip bomb" can't fill the disk


def download_sample(url: str, folder: str | Path, timeout: float = 120) -> list[Path]:
    """Download a zip of FITS frames and unpack it safely into folder."""
    import io
    import urllib.request

    if not url.lower().startswith(("https://", "http://")):
        raise ValueError("give a web address starting with https://")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            blob = r.read(MAX_DOWNLOAD + 1)
    except OSError as e:
        raise ValueError(f"couldn't download {url}: {getattr(e, 'reason', e)}") from e
    if len(blob) > MAX_DOWNLOAD:
        raise ValueError(f"{url} is bigger than {MAX_DOWNLOAD >> 20} MB; download it by hand instead")
    try:
        zf = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile as e:
        raise ValueError(f"{url} is not a zip file") from e
    return extract_zip(zf, folder)


def extract_zip(zf: zipfile.ZipFile, folder: Path) -> list[Path]:
    root = folder.resolve()
    if sum(i.file_size for i in zf.infolist()) > MAX_UNPACKED:
        raise ValueError(f"the zip would unpack to more than {MAX_UNPACKED >> 30} GB; refusing")
    written = []
    for info in zf.infolist():
        target = (folder / info.filename).resolve()
        if root != target and root not in target.parents:  # refuse ../ tricks
            raise ValueError(f"the zip contains an unsafe path: {info.filename}")
        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(zf.read(info))
        written.append(target)
    return written
