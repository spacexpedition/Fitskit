"""Plate solving: find where on the sky a frame points, using astrometry.net.

Only a list of star positions (x, y) is sent, never the image itself. The
learner's own API key is read from the ASTROMETRY_NET_API_KEY environment
variable; it is never written into code, logs or project files.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Optional

import numpy as np
from astropy.io import fits
from astropy.wcs import WCS
from astropy.wcs.utils import proj_plane_pixel_scales

from .calibrate import Progress, StepResult, _tick, read_frame, write_like

KEY_ENV = "ASTROMETRY_NET_API_KEY"

# A solver takes (x, y, width, height, hints) and returns a FITS header with the WCS, or None.
Solver = Callable[[np.ndarray, np.ndarray, int, int, dict], Optional[fits.Header]]


def find_star_list(img: np.ndarray, n: int = 80, fwhm: float = 5.0):
    """Brightest unsaturated star-like sources as (x, y) arrays, brightest first."""
    from astropy.stats import sigma_clipped_stats
    from photutils.detection import DAOStarFinder

    finite = np.isfinite(img)
    work = np.where(finite, img, np.nanmedian(img))
    mean, median, std = sigma_clipped_stats(work, sigma=3.0)
    table = DAOStarFinder(fwhm=fwhm, threshold=5 * std, exclude_border=True)(work - median)
    if table is None or len(table) == 0:
        return np.array([]), np.array([])
    table.sort("flux", reverse=True)
    table = table[:n]
    xc = "x_centroid" if "x_centroid" in table.colnames else "xcentroid"
    yc = "y_centroid" if "y_centroid" in table.colnames else "ycentroid"
    return np.asarray(table[xc]), np.asarray(table[yc])


def header_hints(hdr: fits.Header) -> dict:
    """Rough pointing from the header, to speed up solving (degrees)."""
    hints = {}
    for ra_key, dec_key, ra_hours in (("CATRA", "CATDEC", True), ("TELRA", "TELDEC", True),
                                      ("RA", "DEC", False), ("OBJCTRA", "OBJCTDEC", False)):
        if ra_key in hdr and dec_key in hdr:
            try:
                ra, dec = float(hdr[ra_key]), float(hdr[dec_key])
            except (TypeError, ValueError):
                continue  # sexagesimal strings: skip, the solver can work without hints
            if ra_hours and ra <= 24:
                ra *= 15
            hints = {"center_ra": ra, "center_dec": dec, "radius": 2.0}
            break
    return hints


def astrometry_net_solver(api_key: str, timeout: int = 300) -> Solver:
    def solve(x, y, width, height, hints):
        from astroquery.astrometry_net import AstrometryNet

        ast = AstrometryNet()
        ast.api_key = api_key
        return ast.solve_from_source_list(x, y, width, height, solve_timeout=timeout, **hints) or None
    return solve


def describe_wcs(header: fits.Header, shape) -> dict:
    w = WCS(header).celestial
    ny, nx = shape
    centre = w.pixel_to_world((nx - 1) / 2, (ny - 1) / 2)
    scale = proj_plane_pixel_scales(w) * 3600
    cd = w.pixel_scale_matrix
    rot = float(np.degrees(np.arctan2(cd[1, 0], cd[1, 1])))
    return {
        "centre_ra_deg": float(centre.ra.deg),
        "centre_dec_deg": float(centre.dec.deg),
        "centre": centre.to_string("hmsdms", precision=1),
        "pixel_scale_arcsec": float(np.mean(scale)),
        "field_arcmin": f"{nx * scale[0] / 60:.1f} x {ny * scale[1] / 60:.1f}",
        "rotation_deg": rot,
    }


def solve_frame(path: str | Path, out: str | Path, solver: Solver | None = None, api_key: str | None = None,
                timeout: int = 300, progress: Progress = None) -> StepResult:
    """Plate-solve one frame and write a copy with the sky coordinates (WCS) in its header."""
    path = Path(path)
    if solver is None:
        api_key = api_key or os.environ.get(KEY_ENV)
        if not api_key:
            raise ValueError(f"plate solving needs your own free astrometry.net API key. Get one at "
                             f"https://nova.astrometry.net (sign in, then 'API'), then set it, e.g. in PowerShell: "
                             f'$env:{KEY_ENV} = "your-key"')
        solver = astrometry_net_solver(api_key, timeout)
    _tick(progress, 0, 3, f"Solving {path.name}: finding stars")
    img, hdr = read_frame(path)
    x, y = find_star_list(img)
    if len(x) < 8:
        raise ValueError(f"{path.name}: only {len(x)} stars found; plate solving needs at least 8")
    hints = header_hints(hdr)
    _tick(progress, 1, 3, f"Solving {path.name}: sending {len(x)} star positions to astrometry.net (can take a minute)")
    try:
        wcs_header = solver(x + 1, y + 1, img.shape[1], img.shape[0], hints)  # astrometry.net counts from 1
    except Exception as e:
        if os.environ.get("FITSKIT_DEBUG"):
            import traceback
            traceback.print_exc()
        raise ValueError(f"{path.name}: the solver failed ({e})") from e
    if not wcs_header:
        raise ValueError(f"{path.name}: no solution found. Try a frame with more stars, or check the hints.")
    new = hdr.copy()
    for card in fits.Header(wcs_header).cards:
        if card.keyword in ("COMMENT", "HISTORY", "", "SIMPLE", "BITPIX", "NAXIS", "NAXIS1", "NAXIS2"):
            continue
        new[card.keyword] = (card.value, card.comment)
    info = describe_wcs(new, img.shape)
    _tick(progress, 2, 3, f"Solving {path.name}: writing")
    out = write_like(out, img, new, [f"fitskit solve: astrometry.net from {len(x)} stars; centre {info['centre']}"])
    _tick(progress, 3, 3, f"Solved {path.name}")
    return StepResult(step="solve", output=out, inputs=[path],
                      settings={"stars_sent": int(len(x)), "hints": hints}, numbers=info, warnings=[])
