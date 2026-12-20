"""Run a calibration step and record it in the project log.

This is the one place that joins the core functions to a project, so the CLI,
the wizard and the GUI all produce the same files, the same log entries and the
same "matching command".
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Iterable

from .commands import command
from .core import calibrate as cal
from .project import Project


def _arg(p) -> Path | str:
    """Keep wildcards as typed; turn everything else into a Path for relative display."""
    s = str(p)
    return s if any(c in s for c in "*?[") else Path(s)


def _cwd(project: Project | None):
    return project.folder if project else None


def default_output(project: Project | None, name: str) -> Path:
    return (project.output if project else Path.cwd()) / name


def run_bias(inputs: Iterable, out: str | Path | None = None, project: Project | None = None,
             sigma: float = 3.0, progress=None, source: str = "cli"):
    inputs = list(inputs)
    out = Path(out) if out else default_output(project, "master_bias.fits")
    t0 = time.perf_counter()
    result = cal.make_master_bias(inputs, out, sigma=sigma, progress=progress)
    cmd = command("bias", *map(_arg, inputs), out=out, sigma=sigma if sigma != 3.0 else None, cwd=_cwd(project))
    if project:
        project.add_step(result, cmd, time.perf_counter() - t0, source)
    return result, cmd


def run_flat(inputs: Iterable, bias: str | Path | None = None, out: str | Path | None = None,
             project: Project | None = None, sigma: float = 3.0, progress=None, source: str = "cli"):
    inputs = list(inputs)
    if bias is None and project is not None:
        bias = project.latest("bias")
    out = Path(out) if out else default_output(project, "master_flat.fits")
    t0 = time.perf_counter()
    result = cal.make_master_flat(inputs, out, bias, sigma=sigma, progress=progress)
    cmd = command("flat", *map(_arg, inputs), bias=Path(bias) if bias else None, out=out,
                  sigma=sigma if sigma != 3.0 else None, cwd=_cwd(project))
    if project:
        project.add_step(result, cmd, time.perf_counter() - t0, source)
    return result, cmd


def run_calibrate(science: str | Path, bias: str | Path | None = None, flat: str | Path | None = None,
                  out: str | Path | None = None, project: Project | None = None, progress=None,
                  source: str = "cli"):
    science = Path(science)
    if project is not None:
        bias = bias or project.latest("bias")
        flat = flat or project.latest("flat")
    out = Path(out) if out else cal.calibrated_name(science, project.output if project else None)
    t0 = time.perf_counter()
    result = cal.calibrate_frame(science, out, bias, flat, progress=progress)
    cmd = command("calibrate", science, bias=Path(bias) if bias else None, flat=Path(flat) if flat else None,
                  out=out, cwd=_cwd(project))
    if project:
        project.add_step(result, cmd, time.perf_counter() - t0, source)
    return result, cmd


# Plain-language notes on each number, shared by the CLI tables and the GUI.
EXPLAIN = {
    "frames": "how many frames were used",
    "median": "typical pixel value: the camera's zero level (bias level)",
    "mean": "average pixel value",
    "noise_single_frame": "read noise of one frame in counts (random, changes every frame)",
    "pattern_master": "pixel-to-pixel structure left in the master (fixed pattern, same every frame)",
    "rejected_percent": "share of values thrown out as outliers (hot pixels, cosmic rays)",
    "filter": "filter the flats were taken through",
    "frame_levels": "brightness of each flat after removing the bias (they get scaled to match)",
    "min": "darkest part of the flat, relative to the median (1.0)",
    "max": "brightest part of the flat, relative to the median (1.0)",
    "corner_to_centre": "corners vs centre brightness: below 1 means vignetting (darker edges)",
    "median_before": "typical pixel value before calibration",
    "median_after": "typical sky level after removing the bias (and dividing by the flat)",
    "sky_noise_after": "pixel-to-pixel scatter of the sky after calibration",
    "nan_pixels": "pixels with no usable flat signal, set to NaN (not a number)",
}


# ------------------------------------------------------------------ phase 3 --

def _readnoise_from_project(project: Project | None) -> float | None:
    """The read noise `fitskit bias` measured, if this project has one."""
    if project is None:
        return None
    for s in reversed(project.steps):
        if s.get("step") == "bias":
            return s.get("results", {}).get("noise_single_frame")
    return None


def run_clean(science: str | Path, out: str | Path | None = None, project: Project | None = None,
              readnoise: float | None = None, progress=None, source: str = "cli"):
    from .core.clean import clean_cosmic_rays

    science = Path(science)
    rn = readnoise if readnoise is not None else _readnoise_from_project(project)
    out = Path(out) if out else cal.suffixed_name(science, "_clean", project.output if project else None)
    t0 = time.perf_counter()
    result = clean_cosmic_rays(science, out, readnoise=None if rn is None else round(float(rn), 2), progress=progress)
    cmd = command("clean", science, out=out, readnoise=f"{rn:.2f}" if readnoise is not None else None,
                  cwd=_cwd(project))
    if project:
        project.add_step(result, cmd, time.perf_counter() - t0, source)
    return result, cmd


def run_solve(science: str | Path, out: str | Path | None = None, project: Project | None = None,
              solver=None, progress=None, source: str = "cli"):
    from .core.solve import solve_frame

    science = Path(science)
    out = Path(out) if out else cal.suffixed_name(science, "_wcs", project.output if project else None)
    t0 = time.perf_counter()
    result = solve_frame(science, out, solver=solver, progress=progress)
    cmd = command("solve", science, out=out, cwd=_cwd(project))
    if project:
        project.add_step(result, cmd, time.perf_counter() - t0, source)
    return result, cmd


def run_align(frames: list, reference: str | Path | None = None, project: Project | None = None,
              progress=None, source: str = "cli"):
    from .core.align import align_frames

    paths = cal.expand_inputs(frames)
    outs = [cal.suffixed_name(p, "_aligned", project.output if project else None) for p in paths]
    t0 = time.perf_counter()
    results = align_frames(paths, outs, reference, progress=progress)
    cmd = command("align", *map(_arg, frames), reference=Path(reference) if reference else None, cwd=_cwd(project))
    if project:
        for r in results:
            project.add_step(r, cmd, (time.perf_counter() - t0) / len(results), source)
    return results, cmd


def run_phot(frames: list, xy=None, radec=None, out: str | Path | None = None, radius: float | None = None,
             gain: float = 1.0, project: Project | None = None, progress=None, source: str = "cli"):
    from .core.phot import photometry

    paths = cal.expand_inputs(frames)
    out = Path(out) if out else default_output(project, "photometry.csv")
    t0 = time.perf_counter()
    result = photometry(paths, out, positions=xy, sky_positions=radec, radius=radius, gain=gain, progress=progress)
    opts = {}
    if xy:
        opts["xy"] = [f"{x:.1f},{y:.1f}" for x, y in xy]
    if radec:
        opts["radec"] = [f"{r:.6f},{d:.6f}" for r, d in radec]
    cmd = command("phot", *map(_arg, frames), **opts, radius=radius, gain=gain if gain != 1.0 else None,
                  out=out, cwd=_cwd(project))
    if project:
        project.add_step(result, cmd, time.perf_counter() - t0, source)
    return result, cmd


def run_calmag(frames: list, ref: str | Path | None = None, catalog: bool = False, band: str | None = None,
               xy=None, radec=None, out: str | Path | None = None, radius: float | None = None, gain: float = 1.0,
               project: Project | None = None, progress=None, source: str = "cli", query=None):
    """Real magnitudes: zero point from reference stars (your CSV, or APASS for a solved frame)."""
    from .core import zeropoint as zpm

    paths = cal.expand_inputs(frames)
    if not paths:
        raise ValueError("no frames to measure")
    if bool(ref) == bool(catalog):
        raise ValueError("give either a reference list (--ref stars.csv) or --catalog, not both")
    out = Path(out) if out else default_output(project, "magnitudes.csv")
    t0 = time.perf_counter()
    warnings = []
    if ref:
        refs = zpm.read_references(ref)
    else:
        refs = zpm.catalogue_references(paths[0], band=band, query=query)
        if not refs:
            raise ValueError("the catalogue has no usable stars in this field (is the frame solved correctly?)")
        saved = zpm.write_references(refs, out.with_name(out.stem + "_references.csv"))
        warnings.append(f"{len(refs)} catalogue stars saved to {saved.name}; edit it and use --ref to reuse them")
    result = zpm.calibrate_magnitudes(paths, out, refs, targets_xy=xy, targets_radec=radec, radius=radius,
                                      gain=gain, progress=progress)
    result.warnings = warnings + result.warnings
    result.settings.update({"ref": str(ref) if ref else None, "catalog": bool(catalog), "band": band})
    opts = {}
    if xy:
        opts["xy"] = [f"{x:.1f},{y:.1f}" for x, y in xy]
    if radec:
        opts["radec"] = [f"{r:.6f},{d:.6f}" for r, d in radec]
    cmd = command("calmag", *map(_arg, frames), ref=Path(ref) if ref else None, catalog=bool(catalog),
                  band=band, **opts, radius=radius, gain=gain if gain != 1.0 else None, out=out, cwd=_cwd(project))
    if project:
        project.add_step(result, cmd, time.perf_counter() - t0, source)
    return result, cmd


EXPLAIN.update({
    "reference_stars": "stars of known brightness (from your list or a catalogue) used to set the scale",
    "references_used": "reference stars that agreed with each other; the rest were left out",
    "zero_point": "the offset that turns instrumental magnitudes into real ones: real = instrumental + zero point",
    "zero_point_err": "uncertainty of the zero point, from the scatter of the reference stars",
    "target1_mag": "real (catalogue-scale) magnitude of your first target star in the first frame",
    "target1_mag_err": "its uncertainty: the star's own noise and the zero point's, combined",
    "frames": "how many frames were measured",
})


EXPLAIN.update({
    "cosmic_ray_pixels": "pixels replaced because they were much sharper than a star: cosmic rays and hot pixels",
    "flagged_percent": "share of the image that was replaced",
    "centre": "where the middle of the frame points on the sky (RA Dec)",
    "centre_ra_deg": "right ascension of the frame centre, degrees",
    "centre_dec_deg": "declination of the frame centre, degrees",
    "pixel_scale_arcsec": "how much sky one pixel covers, in arcseconds",
    "field_arcmin": "size of the whole frame on the sky",
    "rotation_deg": "how far the frame is turned from north-up",
    "shift_x": "how far this frame was moved left/right to line up, pixels",
    "shift_y": "how far this frame was moved up/down to line up, pixels",
    "matched_stars": "stars used to work out the shift",
    "reference": "this is the frame the others were aligned to",
    "stars": "how many stars were measured",
    "measurements": "rows written to the CSV (stars x frames)",
    "star1_mag": "instrumental magnitude of star 1: -2.5 log10(counts per second); smaller = brighter",
    "star1_mag_err": "uncertainty of that magnitude",
    "star1_snr": "signal-to-noise ratio of star 1: 100 means about 1% precision",
    "star1_fwhm": "width of star 1's image in pixels (seeing + focus)",
})
