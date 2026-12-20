"""Real (calibrated) magnitudes: find the zero point from reference stars of known brightness.

Instrumental magnitudes, -2.5 log10(counts/s), depend on the telescope, the filter and the
sky that night. Stars whose true magnitudes are known (from a catalogue, or a list you
trust) give the offset for each frame:

    zero point = known mag - instrumental mag      (median of all good reference stars)
    real mag   = instrumental mag + zero point

The reference stars can come from:
  - a CSV file you write: name, ra, dec (or x, y), mag [, mag_err]
  - the APASS catalogue online (needs a solved frame and internet; only the field's
    centre and size are sent). APASS has B, V, g, r, i; R and I are converted from r and i
    (Lupton 2005).

Not handled (yet): colour terms and extinction differences between stars. With reference
stars of similar colour near the target, they mostly cancel.
"""

from __future__ import annotations

import csv
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from .calibrate import Progress, StepResult, _tick, read_frame
from .display import safe_wcs
from .phot import measure

BANDS = ("B", "V", "R", "I", "g", "r", "i")


@dataclass
class RefStar:
    name: str
    mag: float
    mag_err: float = 0.0
    ra: float | None = None
    dec: float | None = None
    x: float | None = None
    y: float | None = None


def read_references(path: str | Path) -> list[RefStar]:
    """A CSV with columns name, mag and either ra, dec (degrees) or x, y (pixels); mag_err optional."""
    path = Path(path)
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"{path.name} has no stars")
    cols = {c.strip().lower(): c for c in rows[0]}
    if "mag" not in cols or not ({"ra", "dec"} <= set(cols) or {"x", "y"} <= set(cols)):
        raise ValueError(f"{path.name} needs columns: name, mag, and ra, dec (or x, y)")

    def num(row, key):
        v = row.get(cols[key], "") if key in cols else ""
        return float(v) if str(v).strip() not in ("", "nan") else None

    refs = []
    for i, row in enumerate(rows, 1):
        mag = num(row, "mag")
        if mag is None:
            continue
        refs.append(RefStar(name=(row.get(cols.get("name", ""), "") or f"ref{i}").strip(), mag=mag,
                            mag_err=num(row, "mag_err") or 0.0, ra=num(row, "ra"), dec=num(row, "dec"),
                            x=num(row, "x"), y=num(row, "y")))
    return refs


def write_references(refs: list[RefStar], path: str | Path) -> Path:
    path = Path(path)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["name", "ra", "dec", "x", "y", "mag", "mag_err"])
        w.writeheader()
        for r in refs:
            w.writerow({k: ("" if v is None else (f"{v:.6f}" if isinstance(v, float) else v))
                        for k, v in asdict(r).items()})
    return path


# ------------------------------------------------------------- catalogue --

def _lupton(r, i):
    """SDSS r, i -> Johnson-Cousins R, I (Lupton 2005)."""
    return r - 0.2936 * (r - i) - 0.1439, r - 1.2444 * (r - i) - 0.3820


# VizieR mirrors, tried in order. FITSKIT_VIZIER (comma separated) goes first.
VIZIER_MIRRORS = ("vizier.cds.unistra.fr", "vizier.cfa.harvard.edu", "vizier.iucaa.in")


def vizier_servers() -> list[str]:
    import os
    extra = [s.strip() for s in os.environ.get("FITSKIT_VIZIER", "").split(",") if s.strip()]
    out = []
    for s in extra + list(VIZIER_MIRRORS):
        if s not in out:
            out.append(s)
    return out


def apass_query(ra: float, dec: float, radius_deg: float, band: str, limit: int = 200,
                timeout: int = 60) -> list[RefStar]:
    """APASS DR9 stars around (ra, dec) via VizieR, as RefStars in the given band."""
    from astropy import units as u
    from astropy.coordinates import SkyCoord
    from astroquery.vizier import Vizier

    res, errors = None, []
    for server in vizier_servers():
        v = Vizier(columns=["*"], row_limit=limit, timeout=timeout)
        v.VIZIER_SERVER = server
        try:
            res = v.query_region(SkyCoord(ra, dec, unit="deg"), radius=radius_deg * u.deg, catalog="II/336/apass9")
            break
        except Exception as e:
            errors.append(f"{server}: {e}")
    else:
        raise ValueError("couldn't reach the APASS catalogue (VizieR): " + "; ".join(errors))
    if not res:
        return []
    t = res[0]

    def col(*names):
        for n in names:
            if n in t.colnames:
                return np.asarray(t[n].filled(np.nan) if hasattr(t[n], "filled") else t[n], dtype=float)
        return np.full(len(t), np.nan)

    ra_c, de_c = col("RAJ2000", "_RAJ2000", "RA_ICRS"), col("DEJ2000", "_DEJ2000", "DE_ICRS")
    mags = {"B": (col("Bmag"), col("e_Bmag")), "V": (col("Vmag"), col("e_Vmag")),
            "g": (col("g'mag", "gmag"), col("e_g'mag", "e_gmag")),
            "r": (col("r'mag", "rmag"), col("e_r'mag", "e_rmag")),
            "i": (col("i'mag", "imag"), col("e_i'mag", "e_imag"))}
    if band in ("R", "I"):
        (r, er), (i, ei) = mags["r"], mags["i"]
        R, I_ = _lupton(r, i)
        m = R if band == "R" else I_
        e = np.hypot(np.nan_to_num(er), np.nan_to_num(ei)) + 0.01
    else:
        m, e = mags[band]
    refs = []
    for k in range(len(t)):
        if np.isfinite(m[k]) and np.isfinite(ra_c[k]) and (not np.isfinite(e[k]) or e[k] < 0.15):
            refs.append(RefStar(name=f"APASS{k + 1}", mag=float(m[k]), mag_err=float(np.nan_to_num(e[k], nan=0.05)),
                                ra=float(ra_c[k]), dec=float(de_c[k])))
    return refs


def band_from_filter(filt: str) -> str | None:
    f = (filt or "").strip()
    for b in ("B", "V", "R", "I"):
        if f.upper() in (b, b + "C", b + "J", "JOHNSON " + b, "BESSELL " + b):
            return b
    if f.lower() in ("g", "r", "i", "g'", "r'", "i'", "sdss g", "sdss r", "sdss i"):
        return f.lower()[-1] if f[-1] != "'" else f.lower()[-2]
    return None


def catalogue_references(path: str | Path, band: str | None = None, query: Callable | None = None) -> list[RefStar]:
    """Reference stars for a solved frame from APASS (query is injectable for tests)."""
    img, hdr = read_frame(Path(path))
    wcs = safe_wcs(hdr)
    if wcs is None:
        raise ValueError(f"{Path(path).name} has no sky coordinates: run 'fitskit solve' first, "
                         "or give your own reference list with --ref")
    band = band or band_from_filter(str(hdr.get("FILTER", "")))
    if band not in BANDS:
        raise ValueError(f"which band is filter '{hdr.get('FILTER', '?')}'? Give --band (one of {', '.join(BANDS)})")
    ny, nx = img.shape
    centre = wcs.pixel_to_world((nx - 1) / 2, (ny - 1) / 2)
    corner = wcs.pixel_to_world(0, 0)
    radius = float(centre.separation(corner).deg)
    refs = (query or apass_query)(float(centre.ra.deg), float(centre.dec.deg), radius, band)
    # keep stars inside the frame, away from the edges
    keep = []
    for r in refs:
        x, y = wcs.world_to_pixel_values(r.ra, r.dec)
        if 20 <= x < nx - 20 and 20 <= y < ny - 20:
            keep.append(r)
    return keep


# ------------------------------------------------------------ zero point --

def zero_point(known, inst, known_err=None, inst_err=None, clip: float = 3.0):
    """Weighted, outlier-clipped zero point. Returns (zp, zp_err, used_mask).

    Each star counts by its error bar (catalogue and measurement combined), so bright stars
    count most. Stars more than `clip` error bars (scaled up when the stars scatter more
    than their errors say) from the result are left out, and the fit repeated.
    """
    known, inst = np.asarray(known, float), np.asarray(inst, float)
    n_all = len(known)
    ke = np.full(n_all, 0.02) if known_err is None else np.nan_to_num(np.asarray(known_err, float), nan=0.05)
    ie = np.zeros(n_all) if inst_err is None else np.nan_to_num(np.asarray(inst_err, float), nan=0.05)
    d = known - inst
    e = np.maximum(np.hypot(ke, ie), 0.005)
    ok = np.isfinite(d)
    if ok.sum() == 0:
        raise ValueError("no usable reference stars")
    # first guess: the error-weighted median, so neither one wild star nor many faint ones can pull it
    order = np.argsort(d[ok])
    cw = np.cumsum((1 / e[ok] ** 2)[order])
    zp = float(d[ok][order][np.searchsorted(cw, cw[-1] / 2)])
    e = np.hypot(e, 0.01)  # 0.01 mag for flat-field and catalogue systematics
    scale = 1.0
    for _ in range(10):
        if ok.sum() >= 3:
            scale = max(1.0, 1.4826 * float(np.median(np.abs(d[ok] - zp) / e[ok])))
        new = np.isfinite(d) & (np.abs(d - zp) <= clip * e * scale)
        if new.sum() == 0:
            break
        w = 1 / e[new] ** 2
        zp_new = float(np.sum(w * d[new]) / np.sum(w))
        done = (new == ok).all() and abs(zp_new - zp) < 1e-6
        ok, zp = new, zp_new
        if done:
            break
    w = 1 / e[ok] ** 2
    zp = float(np.sum(w * d[ok]) / np.sum(w))
    err = float(np.sqrt(1 / np.sum(w)) * scale)
    return zp, err, ok


@dataclass
class CalMag:
    file: str
    star: str
    role: str          # "target" or "reference"
    x: float
    y: float
    inst_mag: float | None
    inst_err: float | None
    known_mag: float | None
    mag: float | None  # calibrated
    mag_err: float | None
    zero_point: float | None
    zp_err: float | None
    n_ref: int
    used: str          # for references: "yes" / "no: reason"
    flag: str


def calibrate_magnitudes(paths: list[Path], out_csv: str | Path, refs: list[RefStar],
                         targets_xy=None, targets_radec=None, radius: float | None = None, gain: float = 1.0,
                         progress: Progress = None) -> StepResult:
    """Measure reference stars and targets in each frame, fit the zero point, write calibrated magnitudes."""
    if len(refs) == 0:
        raise ValueError("no reference stars: give a list with --ref, or use --catalog on a solved frame")
    rows: list[CalMag] = []
    zps = []
    warnings = []
    for k, p in enumerate(paths):
        p = Path(p)
        _tick(progress, k, len(paths), f"Calibrating magnitudes in {p.name}")
        sky = [r for r in refs if r.ra is not None and r.dec is not None]
        pix = [r for r in refs if not (r.ra is not None and r.dec is not None) and r.x is not None]

        def measure_refs(rad):
            m = []
            if sky:
                m += list(zip(sky, measure(p, sky_positions=[(r.ra, r.dec) for r in sky], radius=rad, gain=gain)))
            if pix:
                m += list(zip(pix, measure(p, positions=[(r.x, r.y) for r in pix], radius=rad, gain=gain)))
            return m

        meas = measure_refs(radius)
        r_frame = radius
        if r_frame is None:
            # One aperture for every star in the frame, so references and targets lose the same
            # share of their light: 2 x the FWHM of the best-measured reference stars.
            best = sorted((m for _, m in meas if m.mag is not None and not m.flag), key=lambda m: -m.snr)[:5]
            if best:
                r_frame = 2 * float(np.median([m.fwhm for m in best]))
                meas = measure_refs(r_frame)
        good = [(r, m) for r, m in meas if m.mag is not None and not m.flag]
        if not good:
            warnings.append(f"{p.name}: no usable reference stars (all saturated, too faint or off the frame)")
            zp = zp_err = None
            used = np.zeros(0, bool)
        else:
            zp, zp_err, used = zero_point([r.mag for r, _ in good], [m.mag for _, m in good],
                                          [r.mag_err for r, _ in good], [m.mag_err for _, m in good])
            zps.append((zp, zp_err, int(used.sum())))
            if used.sum() < 3:
                warnings.append(f"{p.name}: only {int(used.sum())} reference star(s); the zero point is uncertain")
        good_ids = {id(m): bool(u) for (r, m), u in zip(good, used)}
        for r, m in meas:
            if m.flag:
                why = f"no: {m.flag}"
            elif id(m) in good_ids and not good_ids[id(m)]:
                why = "no: disagrees with the others (variable, blended or wrong catalogue value?)"
            else:
                why = "yes"
            cal = m.mag + zp if (zp is not None and m.mag is not None) else None
            rows.append(CalMag(p.name, r.name, "reference", m.x, m.y, m.mag, m.mag_err, r.mag, cal,
                               math.hypot(m.mag_err or 0, zp_err) if cal is not None else None,
                               zp, zp_err, int(used.sum()), why, m.flag))
        if targets_xy or targets_radec:
            tm = measure(p, positions=targets_xy, sky_positions=targets_radec, radius=r_frame, gain=gain)
            for i, m in enumerate(tm, 1):
                cal = m.mag + zp if (zp is not None and m.mag is not None) else None
                rows.append(CalMag(p.name, f"target{i}", "target", m.x, m.y, m.mag, m.mag_err, None, cal,
                                   math.hypot(m.mag_err or 0, zp_err) if cal is not None else None,
                                   zp, zp_err, int(used.sum()), "", m.flag))
    _tick(progress, len(paths), len(paths), "Magnitudes calibrated")
    out = Path(out_csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = list(CalMag.__dataclass_fields__)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.5f}" if isinstance(v, float) else ("" if v is None else v))
                        for k, v in asdict(r).items()})
    numbers = {"frames": len(paths), "reference_stars": len(refs)}
    if zps:
        numbers.update({"zero_point": float(np.median([z[0] for z in zps])),
                        "zero_point_err": float(np.median([z[1] for z in zps])),
                        "references_used": int(np.median([z[2] for z in zps]))})
    first_t = next((r for r in rows if r.role == "target" and r.mag is not None), None)
    if first_t:
        numbers.update({"target1_mag": first_t.mag, "target1_mag_err": first_t.mag_err})
    return StepResult(step="calmag", output=out, inputs=[Path(p) for p in paths],
                      settings={"references": len(refs),
                                "xy": [list(map(float, t)) for t in targets_xy] if targets_xy else None,
                                "radec": [list(map(float, t)) for t in targets_radec] if targets_radec else None,
                                "radius": radius, "gain": gain},
                      numbers=numbers, warnings=sorted(set(warnings)))
