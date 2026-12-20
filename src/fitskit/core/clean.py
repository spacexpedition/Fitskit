"""Cosmic-ray removal with L.A.Cosmic (astroscrappy)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .calibrate import Progress, StepResult, _tick, read_frame, write_like

DEFAULT_READNOISE = 10.0  # ADU; what `fitskit bias` measures for the Hanle SBIG frames


def clean_cosmic_rays(path: str | Path, out: str | Path, readnoise: float | None = None, gain: float = 1.0,
                      sigclip: float = 4.5, objlim: float = 5.0, saturation: float | None = None,
                      progress: Progress = None) -> StepResult:
    """Find and replace cosmic-ray hits (and hot pixels) in one frame.

    readnoise is in the image's units (ADU when gain is 1). Too small a value makes
    ordinary noise look like cosmic rays; `fitskit bias` reports the right number.
    """
    import astroscrappy

    path = Path(path)
    _tick(progress, 0, 3, f"Cleaning {path.name}: reading")
    img, hdr = read_frame(path)
    warnings = []
    if readnoise is None:
        readnoise = float(hdr.get("RDNOISE", DEFAULT_READNOISE))
        if "RDNOISE" not in hdr:
            warnings.append(f"read noise not given and not in the header: using {readnoise:g} ADU")
    bad = ~np.isfinite(img)
    fill = float(np.nanmedian(img))
    work = np.where(bad, fill, img).astype(np.float32)
    if saturation is None and "SATURATE" in hdr:
        saturation = float(hdr["SATURATE"])
    if saturation is None:
        vmax = float(work.max())
        saturation = vmax * 0.98 if int((work == vmax).sum()) >= 5 else 1e9  # pile-up at the top = saturated
    _tick(progress, 1, 3, f"Cleaning {path.name}: finding cosmic rays (L.A.Cosmic)")
    mask, cleaned = astroscrappy.detect_cosmics(
        work, inmask=bad, sigclip=sigclip, sigfrac=0.3, objlim=objlim, gain=gain, readnoise=readnoise,
        satlevel=saturation, niter=4, cleantype="meanmask", fsmode="median")
    cleaned = np.where(bad, np.nan, cleaned)
    n = int((mask & ~bad).sum())
    frac = n / max(1, int((~bad).sum()))
    if frac > 0.02:
        warnings.append(f"{100 * frac:.1f}% of pixels were flagged; the read noise ({readnoise:g}) may be too low")
    _tick(progress, 2, 3, f"Cleaning {path.name}: writing")
    out = write_like(out, cleaned, hdr,
                     [f"fitskit clean: L.A.Cosmic sigclip={sigclip:g} objlim={objlim:g} readnoise={readnoise:g} "
                      f"gain={gain:g}; {n} pixels replaced"],
                     {"FKCRPIX": (n, "pixels replaced by fitskit clean")})
    _tick(progress, 3, 3, f"Cleaned {path.name}")
    return StepResult(
        step="clean", output=out, inputs=[path],
        settings={"readnoise": readnoise, "gain": gain, "sigclip": sigclip, "objlim": objlim},
        numbers={"cosmic_ray_pixels": n, "flagged_percent": 100 * frac},
        warnings=warnings,
    )
