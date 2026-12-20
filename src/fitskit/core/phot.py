"""Aperture photometry: how bright is a star, with an honest error bar.

For each star: re-centre on the light, estimate its width (FWHM), add up the
counts inside a circle, subtract the sky measured in a ring around it, and
turn that into an instrumental magnitude, -2.5 log10(counts per second).
"""

from __future__ import annotations

import csv
import warnings
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.time import Time

from .calibrate import Progress, StepResult, _tick, read_frame
from .display import safe_wcs
from .io import detect_saturation


@dataclass
class StarMeasurement:
    file: str
    star: int
    x: float
    y: float
    ra_deg: float | None
    dec_deg: float | None
    mjd: float | None
    fwhm: float
    radius: float
    sky_per_pixel: float
    flux: float          # counts above sky in the aperture
    flux_err: float
    mag: float | None    # instrumental: -2.5 log10(flux / exptime)
    mag_err: float | None
    snr: float
    peak: float
    flag: str            # "" or e.g. "saturated", "near edge", "no star"


def observation_mjd(hdr: fits.Header) -> float | None:
    """Mid-exposure MJD from DATE-OBS (+ TIME-OBS or UT) and EXPTIME."""
    date = str(hdr.get("DATE-OBS", "")).strip()
    if not date:
        return float(hdr["MJD-OBS"]) if "MJD-OBS" in hdr else None
    try:
        if "T" not in date:
            clock = hdr.get("TIME-OBS", hdr.get("UT"))
            date = f"{date}T{str(clock).strip()}" if clock else date
        t = Time(date, scale="utc")
    except ValueError:
        return None
    return float(t.mjd + float(hdr.get("EXPTIME", 0)) / 2 / 86400)


def _centroid(img, x, y, box=11):
    from photutils.centroids import centroid_2dg, centroid_quadratic

    ny, nx = img.shape
    h = box // 2
    x0, y0 = int(round(x)), int(round(y))
    if not (h <= x0 < nx - h and h <= y0 < ny - h):
        return x, y, "near edge"
    cut = img[y0 - h:y0 + h + 1, x0 - h:x0 + h + 1]
    cut = cut - np.nanmedian(cut)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # "maximum at the edge": handled by the checks below
            cx, cy = centroid_quadratic(np.nan_to_num(cut))
        if not (np.isfinite(cx) and np.isfinite(cy)) or abs(cx - h) > h or abs(cy - h) > h:
            cx, cy = centroid_2dg(np.nan_to_num(cut))
    except Exception:
        return x, y, "no star"
    if abs(cx - h) > h or abs(cy - h) > h:
        return x, y, "no star"
    return x0 - h + float(cx), y0 - h + float(cy), ""


def _fwhm(img, x, y, default=5.0):
    try:
        from photutils.psf import fit_fwhm

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # a poor fit falls back to the default below
            f = float(np.atleast_1d(fit_fwhm(np.nan_to_num(img), xypos=[(x, y)], fit_shape=11))[0])
        return f if 1.0 < f < 15 else default
    except Exception:
        return default


def measure(path: str | Path, positions=None, sky_positions=None, radius: float | None = None,
            annulus: tuple[float, float] | None = None, gain: float = 1.0,
            recentre: bool = True, star_ids=None) -> list[StarMeasurement]:
    """Measure stars in one frame. positions: [(x, y)] pixels (0-based); or sky_positions: [(ra, dec)] degrees.

    radius defaults to 2 x FWHM of each star; the sky ring to (radius + 3, radius + 8).
    gain (electrons per ADU) sets the star's photon noise; the sky ring's scatter covers sky and read noise.
    """
    from photutils.aperture import ApertureStats, CircularAnnulus, CircularAperture, aperture_photometry

    path = Path(path)
    img, hdr = read_frame(path)
    wcs = safe_wcs(hdr)
    if sky_positions:
        if wcs is None:
            raise ValueError(f"{path.name} has no sky coordinates (WCS): run 'fitskit solve' first, or use --xy")
        from astropy.coordinates import SkyCoord
        c = SkyCoord([p[0] for p in sky_positions], [p[1] for p in sky_positions], unit="deg")
        xs, ys = wcs.world_to_pixel(c)
        positions = list(zip(np.atleast_1d(xs).tolist(), np.atleast_1d(ys).tolist()))
    if not positions:
        raise ValueError("give at least one star position")
    exptime = float(hdr.get("EXPTIME", 1.0)) or 1.0
    mjd = observation_mjd(hdr)
    sat = detect_saturation(img, hdr)
    out = []
    for i, (x, y) in enumerate(positions):
        flag = ""
        if recentre:
            x, y, flag = _centroid(img, x, y)
        fw = _fwhm(img, x, y)
        r = radius or max(3.0, 2.0 * fw)
        r_in, r_out = annulus or (r + 3, r + 8)
        ap = CircularAperture((x, y), r=r)
        ring = CircularAnnulus((x, y), r_in=r_in, r_out=r_out)
        mask = ~np.isfinite(img)
        from astropy.stats import SigmaClip
        sky = ApertureStats(img, ring, mask=mask, sigma_clip=SigmaClip(sigma=3.0, maxiters=10))
        sky_pp = float(sky.median)
        sky_std = float(sky.std)
        phot = aperture_photometry(np.nan_to_num(img, nan=sky_pp), ap)
        flux = float(phot["aperture_sum"][0]) - sky_pp * ap.area
        # noise: star photons + sky scatter in the aperture + uncertainty of the sky level itself
        var = max(flux, 0) / gain + ap.area * sky_std ** 2 + (ap.area ** 2) * sky_std ** 2 / max(sky.sum_aper_area.value, 1)
        flux_err = float(np.sqrt(var))
        snr = flux / flux_err if flux_err > 0 else 0.0
        peak = float(ApertureStats(img, ap, mask=mask).max)
        if sat is not None and peak >= 0.95 * sat:
            flag = "saturated"
        elif peak - sky_pp < 5 * sky_std or snr < 3:
            flag = "no clear star"
        ny, nx = img.shape
        if not (r_out <= x < nx - r_out and r_out <= y < ny - r_out):
            flag = flag or "near edge"
        if flux > 0:
            mag = -2.5 * np.log10(flux / exptime)
            mag_err = 1.0857 / snr if snr > 0 else None
        else:
            mag = mag_err = None
            flag = flag or "no star"
        ra = dec = None
        if wcs is not None:
            s = wcs.pixel_to_world(x, y)
            ra, dec = float(s.ra.deg), float(s.dec.deg)
        out.append(StarMeasurement(
            file=path.name, star=(star_ids[i] if star_ids else i + 1), x=float(x), y=float(y), ra_deg=ra,
            dec_deg=dec, mjd=mjd, fwhm=fw, radius=float(r), sky_per_pixel=sky_pp, flux=flux, flux_err=flux_err,
            mag=None if mag is None else float(mag), mag_err=None if mag_err is None else float(mag_err),
            snr=float(snr), peak=peak, flag=flag))
    return out


def write_csv(rows: list[StarMeasurement], out: str | Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = list(StarMeasurement.__dataclass_fields__)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            d = asdict(r)
            w.writerow({k: (f"{v:.6f}" if isinstance(v, float) else ("" if v is None else v)) for k, v in d.items()})
    return out


def read_csv(path: str | Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def photometry(paths: list[Path], out_csv: str | Path, positions=None, sky_positions=None,
               radius: float | None = None, gain: float = 1.0,
               progress: Progress = None) -> StepResult:
    """Measure the same stars in every frame and write one CSV (a light curve when there are many frames)."""
    rows: list[StarMeasurement] = []
    for i, p in enumerate(paths):
        _tick(progress, i, len(paths), f"Measuring {Path(p).name}")
        rows.extend(measure(p, positions, sky_positions, radius, gain=gain))
    _tick(progress, len(paths), len(paths), "Photometry done")
    out = write_csv(rows, out_csv)
    good = [r for r in rows if r.mag is not None]
    warnings = sorted({f"star {r.star} in {r.file}: {r.flag}" for r in rows if r.flag})
    numbers = {"frames": len(paths), "stars": len(positions or sky_positions or []), "measurements": len(rows)}
    if good:
        first = good[0]
        numbers.update({"star1_mag": first.mag, "star1_mag_err": first.mag_err, "star1_snr": first.snr,
                        "star1_fwhm": first.fwhm})
    return StepResult(step="phot", output=out, inputs=[Path(p) for p in paths],
                      settings={"xy": [list(map(float, p)) for p in positions] if positions else None,
                                "radec": [list(map(float, p)) for p in sky_positions] if sky_positions else None,
                                "radius": radius, "gain": gain},
                      numbers=numbers, warnings=warnings)
