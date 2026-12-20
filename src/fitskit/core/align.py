"""Align frames to a reference frame by matching star patterns (astroalign)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .calibrate import Progress, StepResult, _tick, read_frame, write_like


def align_frames(paths: list[Path], out_paths: list[Path], reference: Path | None = None,
                 progress: Progress = None) -> list[StepResult]:
    """Shift/rotate every frame onto the reference (default: the first). One result per frame."""
    import astroalign as aa

    if not paths:
        raise ValueError("no frames to align")
    reference = Path(reference or paths[0])
    ref, ref_hdr = read_frame(reference)
    from .display import safe_wcs

    ref_wcs = safe_wcs(ref_hdr)
    ref = np.nan_to_num(ref, nan=float(np.nanmedian(ref)))
    results = []
    for i, (p, out) in enumerate(zip(paths, out_paths)):
        p = Path(p)
        _tick(progress, i, len(paths), f"Aligning {p.name}")
        img, hdr = read_frame(p)
        work = np.nan_to_num(img, nan=float(np.nanmedian(img)))
        warnings = []
        if p.resolve() == reference.resolve():  # the reference stays as it is, WCS included
            out = write_like(out, img, hdr, ["fitskit align: reference frame (unchanged)"])
            results.append(StepResult(step="align", output=out, inputs=[p], settings={"reference": str(reference)},
                                      numbers={"shift_x": 0.0, "shift_y": 0.0, "rotation_deg": 0.0,
                                               "matched_stars": 0, "reference": True}))
            continue
        try:
            transform, (src, dst) = aa.find_transform(work, ref, max_control_points=50)
            aligned, footprint = aa.apply_transform(transform, work, ref, fill_value=np.nan)
        except aa.MaxIterError as e:
            raise ValueError(f"{p.name}: couldn't match its stars to {reference.name} ({e})") from e
        except ValueError as e:
            raise ValueError(f"{p.name}: alignment failed ({e}); are there enough stars?") from e
        dx, dy = (float(v) for v in transform.translation)
        rot = float(np.degrees(transform.rotation))
        had_wcs = any(k.startswith("CTYPE") for k in hdr)
        for key in [k for k in hdr if k.startswith(("CTYPE", "CRVAL", "CRPIX", "CD1_", "CD2_", "PC", "CDELT",
                                                     "A_", "B_", "AP_", "BP_", "WCSAXES", "CUNIT"))]:
            hdr.remove(key, ignore_missing=True, remove_all=True)  # the old WCS no longer matches the pixels
        if ref_wcs is not None:  # the pixels now match the reference, so its sky coordinates apply
            hdr.update(ref_wcs.to_header(relax=True))
            hdr["HISTORY"] = f"fitskit align: sky coordinates (WCS) copied from {reference.name}"
        elif had_wcs:
            warnings.append("its sky coordinates (WCS) were removed because the pixels moved; "
                            "solve the reference frame to get them back")
        out = write_like(out, aligned, hdr, [f"fitskit align: onto {reference.name}, shift ({dx:.2f}, {dy:.2f}) px, "
                                             f"rotation {rot:.3f} deg, {len(src)} matched stars"])
        results.append(StepResult(
            step="align", output=out, inputs=[p], settings={"reference": str(reference)},
            numbers={"shift_x": dx, "shift_y": dy, "rotation_deg": rot, "matched_stars": int(len(src))},
            warnings=warnings))
    _tick(progress, len(paths), len(paths), "Aligned")
    return results
