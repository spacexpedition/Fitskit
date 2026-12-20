"""Calibration: master bias, master flat and applying them to science frames.

Frames are combined a band of rows at a time, so 20 full-size frames need only a
few hundred MB of memory. Every long function takes an optional `progress`
callback, called as progress(done, total, message); the CLI shows it as a Rich
progress bar and the GUI as a progress bar widget.
"""

from __future__ import annotations

import glob
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Optional

import numpy as np
from astropy.io import fits
from astropy.stats import sigma_clip

from .. import __version__

Progress = Optional[Callable[[int, int, str], None]]
FITS_SUFFIXES = (".fits", ".fit", ".fts", ".fits.gz", ".fit.gz")
OUTPUT_TAGS = ("master_bias", "master_flat", "_cal", "_clean", "_wcs", "_aligned")
MIN_FRAMES_TO_CLIP = 5


@dataclass
class StepResult:
    """What a calibration step made, for printing, logging and the GUI."""

    step: str
    output: Path
    inputs: list[Path]
    settings: dict = field(default_factory=dict)
    numbers: dict = field(default_factory=dict)    # e.g. median, noise
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "step": self.step,
            "output": str(self.output),
            "inputs": [str(p) for p in self.inputs],
            "settings": self.settings,
            "numbers": self.numbers,
            "warnings": self.warnings,
        }


def _tick(progress: Progress, done: int, total: int, msg: str):
    if progress is not None:
        progress(done, total, msg)


def is_fits(path: Path) -> bool:
    return path.name.lower().endswith(FITS_SUFFIXES)


def expand_inputs(items: Iterable[str | Path], skip_outputs: bool = True) -> list[Path]:
    """Turn folders, wildcards and file names into a sorted list of FITS files.

    PowerShell and cmd.exe don't expand *.fits themselves, so fitskit does it.
    Files that fitskit made earlier (master_bias, master_flat, *_cal) are skipped
    when a folder or wildcard is given, so re-running a step doesn't eat its own output.
    """
    out: list[Path] = []
    for item in items:
        s = str(item)
        p = Path(s)
        if p.is_dir():
            found = [f for f in sorted(p.iterdir()) if f.is_file() and is_fits(f)]
        elif any(c in s for c in "*?["):
            found = [Path(f) for f in sorted(glob.glob(s)) if is_fits(Path(f))]
        elif p.is_file():
            out.append(p)
            continue
        else:
            raise FileNotFoundError(f"no such file or folder: {s}")
        if skip_outputs:
            found = [f for f in found if not any(t in f.name for t in OUTPUT_TAGS)]
        if not found:
            raise FileNotFoundError(f"no FITS files in {s}")
        out.extend(found)
    seen, unique = set(), []
    for f in out:
        key = f.resolve()
        if key not in seen:
            seen.add(key)
            unique.append(f)
    return unique


def _image_hdu_index(hdul) -> int:
    for i, h in enumerate(hdul):
        if h.is_image and h.header.get("NAXIS", 0) >= 2:
            return i
    raise ValueError("no image data")


def read_frame(path: Path) -> tuple[np.ndarray, fits.Header]:
    """A whole 2-D frame as float32, with its header."""
    with fits.open(path, ignore_missing_simple=True, memmap=False) as hdul:
        i = _image_hdu_index(hdul)
        return np.asarray(hdul[i].data, dtype=np.float32), hdul[i].header.copy()


def _shapes_and_headers(paths: list[Path]) -> tuple[tuple, list[fits.Header]]:
    headers, shapes = [], {}
    for p in paths:
        try:
            with fits.open(p, ignore_missing_simple=True) as hdul:
                h = hdul[_image_hdu_index(hdul)].header.copy()
        except Exception as e:
            raise ValueError(f"{p.name}: can't read it as a FITS image ({e})") from e
        shape = (h["NAXIS2"], h["NAXIS1"])
        shapes.setdefault(shape, []).append(p.name)
        headers.append(h)
    if len(shapes) > 1:
        detail = "; ".join(f"{s[1]} x {s[0]}: {', '.join(n[:3])}{'...' if len(n) > 3 else ''}"
                           for s, n in shapes.items())
        raise ValueError(f"the frames are not all the same size ({detail})")
    return next(iter(shapes)), headers


def _as_array(frame: str | Path | np.ndarray | None) -> np.ndarray | None:
    if frame is None or isinstance(frame, np.ndarray):
        return frame
    return read_frame(Path(frame))[0]


def combine(paths: list[Path], method: str = "average", sigma: float = 3.0,
            subtract: np.ndarray | None = None, scales: list[float] | None = None,
            rows_per_chunk: int = 128, progress: Progress = None, label: str = "Combining") -> tuple[np.ndarray, float]:
    """Stack frames pixel by pixel with sigma clipping. Returns (image, fraction of values rejected).

    For each pixel the values from all frames are compared; values more than
    `sigma` robust standard deviations from the median (hot pixels, cosmic rays,
    a satellite) are thrown out, then the rest are averaged (or median-ed).
    """
    if method not in ("average", "median"):
        raise ValueError("method must be 'average' or 'median'")
    (ny, nx), _ = _shapes_and_headers(paths)
    scales = scales or [1.0] * len(paths)
    out = np.empty((ny, nx), dtype=np.float32)
    rejected = 0
    starts = list(range(0, ny, rows_per_chunk))
    handles = [fits.open(p, ignore_missing_simple=True, memmap=False, lazy_load_hdus=True) for p in paths]
    try:
        sections = [h[_image_hdu_index(h)].section for h in handles]
        for k, r0 in enumerate(starts):
            r1 = min(r0 + rows_per_chunk, ny)
            stack = np.empty((len(paths), r1 - r0, nx), dtype=np.float32)
            for i, sec in enumerate(sections):
                band = np.asarray(sec[r0:r1, :], dtype=np.float32)
                if subtract is not None:
                    band = band - subtract[r0:r1]
                stack[i] = band * scales[i]
            if len(paths) >= MIN_FRAMES_TO_CLIP:
                clipped = sigma_clip(stack, sigma=sigma, axis=0, cenfunc="median", stdfunc="mad_std",
                                     maxiters=5, masked=True)
                rejected += int(clipped.mask.sum())
                comb = clipped.mean(axis=0) if method == "average" else np.ma.median(clipped, axis=0)
                band_out = np.ma.filled(comb.astype(np.float32), np.nan)
                bad = ~np.isfinite(band_out)
                if bad.any():  # every value clipped: fall back to the plain median
                    band_out[bad] = np.median(stack, axis=0)[bad]
            else:  # with so few values per pixel, clipping throws away good data
                band_out = stack.mean(axis=0) if method == "average" else np.median(stack, axis=0)
            out[r0:r1] = band_out
            _tick(progress, k + 1, len(starts), f"{label}: rows {r1} of {ny}")
    finally:
        for h in handles:
            h.close()
    return out, rejected / (len(paths) * ny * nx)


def _robust_noise(img: np.ndarray) -> float:
    from astropy.stats import mad_std
    return float(mad_std(img[np.isfinite(img)]))


def _write(out: Path, data: np.ndarray, template: fits.Header, imagetyp: str, inputs: list[Path],
           extra: dict, history: list[str]) -> Path:
    keep = ("OBJECT", "FILTER", "EXPTIME", "DATE-OBS", "TIME-OBS", "UT", "TELESCOP", "INSTRUME", "DNAME",
            "ORIGIN", "OBSERVER", "BINX", "BINY", "XBINNING", "YBINNING", "GAIN", "RDNOISE", "C_TEMP",
            "CCD-TEMP", "AIRMASS", "RA", "DEC", "OBJCTRA", "OBJCTDEC", "SATURATE", "EQUINOX")
    hdr = fits.Header()
    for k in keep:
        if k in template:
            hdr[k] = (template[k], template.comments[k])
    hdr["IMAGETYP"] = (imagetyp, "made by fitskit")
    hdr["NCOMBINE"] = (len(inputs), "number of frames used")
    for k, (v, c) in extra.items():
        hdr[k] = (v, c)
    hdr["FKVERS"] = (__version__, "fitskit version")
    hdr["FKDATE"] = (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"), "when fitskit wrote this (UTC)")
    for line in history:
        hdr.add_history(line)
    for p in inputs[:50]:
        hdr.add_history(f"input: {p.name}")
    out.parent.mkdir(parents=True, exist_ok=True)
    fits.PrimaryHDU(data.astype(np.float32), hdr).writeto(out, overwrite=True)
    return out


def _exptimes(headers):
    return [h.get("EXPTIME") for h in headers]


def make_master_bias(inputs: Iterable[str | Path], out: str | Path, sigma: float = 3.0,
                     progress: Progress = None) -> StepResult:
    """Average bias frames (with sigma clipping) into a master bias."""
    paths = expand_inputs(inputs)
    if len(paths) < 2:
        raise ValueError("a master bias needs at least 2 bias frames (10 or more is better)")
    _, headers = _shapes_and_headers(paths)
    warnings = []
    types = {str(h.get("IMAGETYP", h.get("EXP_TYP", ""))).strip().lower() for h in headers} - {""}
    if types and not types <= {"bias", "bias frame", "zero"}:
        warnings.append(f"some frames are not labelled as bias in their header (IMAGETYP: {', '.join(sorted(types))})")
    exps = {e for e in _exptimes(headers) if e is not None}
    if exps and max(exps) > 0.1:
        warnings.append(f"bias frames should be 0 s exposures; these have EXPTIME up to {max(exps):g} s")
    if len(paths) < MIN_FRAMES_TO_CLIP:
        warnings.append(f"only {len(paths)} frames: the master bias will be noisy and cosmic rays can't be "
                        "rejected (10 or more is better)")

    img, frac = combine(paths, "average", sigma, progress=progress, label="Master bias")
    single, _ = read_frame(paths[0])
    out = _write(Path(out), img, headers[0], "MASTERBIAS", paths,
                 {"EXPTIME": (0.0, "bias")},
                 [f"fitskit bias: sigma-clipped ({sigma:g} sigma) average of {len(paths)} frames"])
    return StepResult(
        step="bias", output=out, inputs=paths, settings={"sigma": sigma, "method": "average"},
        numbers={
            "frames": len(paths),
            "median": float(np.nanmedian(img)),
            "mean": float(np.nanmean(img)),
            "noise_single_frame": _robust_noise(single - img),
            "pattern_master": _robust_noise(img - np.nanmedian(img)),
            "rejected_percent": 100 * frac,
        },
        warnings=warnings,
    )


def make_master_flat(inputs: Iterable[str | Path], out: str | Path, bias: str | Path | np.ndarray | None,
                     sigma: float = 3.0, progress: Progress = None) -> StepResult:
    """Bias-subtract flats, scale each to the same level, median-combine, normalise to 1."""
    paths = expand_inputs(inputs)
    if len(paths) < 2:
        raise ValueError("a master flat needs at least 2 flat frames")
    shape, headers = _shapes_and_headers(paths)
    bias_arr = _as_array(bias)
    warnings = []
    if bias_arr is None:
        warnings.append("no master bias given: the flat still contains the bias level, which makes it wrong")
    elif bias_arr.shape != tuple(shape):
        raise ValueError(f"master bias is {bias_arr.shape[1]} x {bias_arr.shape[0]} but flats are {shape[1]} x {shape[0]}")
    filters = {str(h.get("FILTER", "")).strip() for h in headers} - {""}
    if len(filters) > 1:
        warnings.append(f"flats were taken through different filters ({', '.join(sorted(filters))}); "
                        "make one master flat per filter")

    # First pass: each flat's level, so they can be scaled to match
    medians = []
    n = len(paths)
    for i, p in enumerate(paths):
        frame, h = read_frame(p)
        level = float(np.nanmedian(frame - bias_arr if bias_arr is not None else frame))
        if level <= 0:
            raise ValueError(f"{p.name}: after removing the bias its median is {level:.4g}; is it really a flat?")
        medians.append(level)
        from .io import saturation_level
        sat = saturation_level(h)
        if sat and float(np.nanmedian(frame)) > 0.8 * sat:
            warnings.append(f"{p.name} is very bright (median {np.nanmedian(frame):.0f}); it may be near saturation")
        _tick(progress, i + 1, n * 2, f"Master flat: measuring {p.name}")

    def sub_progress(done, total, msg):
        _tick(progress, n + round(done / total * n), n * 2, msg)

    img, frac = combine(paths, "median", sigma, subtract=bias_arr, scales=[1 / m for m in medians],
                        progress=sub_progress, label="Master flat")
    norm = float(np.nanmedian(img))
    img = img / norm
    low = int(np.sum(img < 0.5))
    if low > 0.01 * img.size:
        warnings.append(f"{100 * low / img.size:.1f}% of pixels are below half the typical level "
                        "(heavy vignetting or dust?)")
    out = _write(Path(out), img, headers[0], "MASTERFLAT", paths,
                 {"FLATNORM": (norm, "median level divided out")},
                 [f"fitskit flat: bias-subtracted, scaled to equal median, sigma-clipped ({sigma:g}) median "
                  f"of {len(paths)} frames, normalised to median 1"])
    return StepResult(
        step="flat", output=out, inputs=paths,
        settings={"sigma": sigma, "method": "median", "bias": None if bias is None or isinstance(bias, np.ndarray) else str(bias)},
        numbers={
            "frames": len(paths),
            "filter": ", ".join(sorted(filters)) or "unknown",
            "frame_levels": [round(m, 1) for m in medians],
            "min": float(np.nanmin(img)),
            "max": float(np.nanmax(img)),
            "corner_to_centre": _corner_ratio(img),
            "rejected_percent": 100 * frac,
        },
        warnings=warnings,
    )


def _corner_ratio(flat: np.ndarray) -> float:
    """Mean of the four corners / centre: how much darker the edges are (vignetting)."""
    ny, nx = flat.shape
    b = max(8, min(ny, nx) // 20)
    corners = [flat[:b, :b], flat[:b, -b:], flat[-b:, :b], flat[-b:, -b:]]
    centre = flat[ny // 2 - b // 2: ny // 2 + b // 2, nx // 2 - b // 2: nx // 2 + b // 2]
    return float(np.nanmean([np.nanmedian(c) for c in corners]) / np.nanmedian(centre))


def calibrate_frame(science: str | Path, out: str | Path, bias: str | Path | None = None,
                    flat: str | Path | None = None, min_flat: float = 0.05,
                    progress: Progress = None) -> StepResult:
    """(science - master bias) / master flat. Flat pixels below `min_flat` become NaN (not trusted)."""
    science = Path(science)
    if bias is None and flat is None:
        raise ValueError("give a master bias, a master flat, or both")
    _tick(progress, 0, 3, f"Calibrating {science.name}: reading")
    img, hdr = read_frame(science)
    warnings, history, extra = [], [], {}
    before = float(np.nanmedian(img))
    from .io import detect_saturation
    raw_sat = detect_saturation(img, hdr)
    saturated = img >= 0.98 * raw_sat if raw_sat else None
    if bias is not None:
        b, bh = read_frame(Path(bias))
        if b.shape != img.shape:
            raise ValueError(f"master bias is {b.shape[1]} x {b.shape[0]} but {science.name} is {img.shape[1]} x {img.shape[0]}")
        img = img - b
        history.append(f"bias subtracted: {Path(bias).name}")
        extra["FKBIAS"] = (Path(bias).name[:68], "master bias used")
    _tick(progress, 1, 3, f"Calibrating {science.name}: bias done")
    bad = 0
    if flat is not None:
        f, fh = read_frame(Path(flat))
        if f.shape != img.shape:
            raise ValueError(f"master flat is {f.shape[1]} x {f.shape[0]} but {science.name} is {img.shape[1]} x {img.shape[0]}")
        sf, ff = str(hdr.get("FILTER", "")).strip(), str(fh.get("FILTER", "")).strip()
        if sf and ff and sf != ff:
            warnings.append(f"the science frame is filter {sf} but the flat is filter {ff}")
        med = float(np.nanmedian(f))
        if not 0.8 < med < 1.25:
            f = f / med  # an un-normalised flat: normalise it here
            warnings.append(f"the flat was not normalised (median {med:.4g}); divided by its median")
        weak = ~(f > min_flat)
        bad = int(weak.sum())
        f = np.where(weak, np.nan, f)
        img = img / f
        history.append(f"flat divided: {Path(flat).name}")
        extra["FKFLAT"] = (Path(flat).name[:68], "master flat used")
        if bad:
            warnings.append(f"{bad} pixels where the flat is below {min_flat:g} were set to NaN (no usable signal)")
    if saturated is not None and saturated.any():
        vals = img[saturated & np.isfinite(img)]
        if vals.size:  # the calibrated value of the faintest saturated pixel: anything above is suspect
            extra["SATURATE"] = (round(float(vals.min()), 1), "calibrated level where the camera saturated")
    _tick(progress, 2, 3, f"Calibrating {science.name}: writing")
    extra["BUNIT"] = ("ADU", "counts, bias removed" if bias is not None else "counts")
    extra["FKDATE"] = (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"), "when fitskit wrote this (UTC)")
    out = write_like(out, img, hdr, ["fitskit calibrate: " + "; ".join(history)], extra)
    _tick(progress, 3, 3, f"Calibrated {science.name}")
    return StepResult(
        step="calibrate", output=out, inputs=[science],
        settings={"bias": str(bias) if bias else None, "flat": str(flat) if flat else None, "min_flat": min_flat},
        numbers={"median_before": before, "median_after": float(np.nanmedian(img)),
                 "sky_noise_after": _robust_noise(img), "nan_pixels": bad},
        warnings=warnings,
    )


def calibrated_name(science: Path, out_dir: Path | None = None) -> Path:
    """data.fits -> data_cal.fits (in out_dir if given)."""
    name = science.name
    for suf in sorted(FITS_SUFFIXES, key=len, reverse=True):
        if name.lower().endswith(suf):
            name = name[: -len(suf)]
            break
    return (out_dir or science.parent) / f"{name}_cal.fits"


def write_like(out: str | Path, data: np.ndarray, header: fits.Header, history: list[str],
               extra: dict | None = None) -> Path:
    """Write float32 data keeping the input's header (minus layout keywords), plus HISTORY and extras."""
    hdr = header.copy()
    for k in ("SIMPLE", "BITPIX", "NAXIS", "NAXIS1", "NAXIS2", "NAXIS3", "EXTEND", "BZERO", "BSCALE",
              "BLANK", "XTENSION", "PCOUNT", "GCOUNT", "CHECKSUM", "DATASUM"):
        hdr.remove(k, ignore_missing=True, remove_all=True)
    for k, (v, c) in (extra or {}).items():
        hdr[k] = (v, c)
    hdr["FKVERS"] = (__version__, "fitskit version")
    for line in history:
        hdr.add_history(line)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fits.PrimaryHDU(np.asarray(data, dtype=np.float32), hdr).writeto(out, overwrite=True)
    return out


def suffixed_name(path: Path, suffix: str, out_dir: Path | None = None) -> Path:
    """data_cal.fits + '_clean' -> data_cal_clean.fits (in out_dir if given)."""
    name = path.name
    for suf in sorted(FITS_SUFFIXES, key=len, reverse=True):
        if name.lower().endswith(suf):
            name = name[: -len(suf)]
            break
    return (out_dir or path.parent) / f"{name}{suffix}.fits"
