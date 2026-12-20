"""Workshop helpers: answer checks for the six workshop notebooks, and `fitskit workshop` setup.

In a notebook:  from fitskit.workshop import check, practice_data
                DATA = practice_data()
                answer = ...            # the learner fills this in
                check("exptime", answer)

check() works the right answer out from the data itself, so it also works on other
frames (e.g. your own telescope's), not only on the made-up practice night.
"""

from __future__ import annotations

import math
import os
import shutil
from importlib import resources
from pathlib import Path

import numpy as np
from astropy.io import fits

_DATA: Path | None = None


def practice_data(folder: str | Path | None = None) -> Path:
    """The practice night used by every notebook (made once, then reused).

    Set WORKSHOP_DATA to use another folder with the same layout (Bias/, Flat/, Science/).
    """
    global _DATA
    folder = Path(folder or os.environ.get("WORKSHOP_DATA") or "practice")
    if not (folder / "Science").exists() and not folder.is_absolute() and (Path("..") / folder / "Science").exists():
        folder = Path("..") / folder  # the solutions/ notebooks share the learners' practice folder
    made_by_us = (folder / "README.txt").exists() and "fitskit practice night" in (folder / "README.txt").read_text(
        encoding="utf-8", errors="replace")
    if not (folder / "Science").exists() or (made_by_us and not (folder / "references.csv").exists()):
        from ..sample import make_sample_night
        make_sample_night(folder)  # (re)make it; older versions had no sky coordinates or references.csv
    _DATA = folder
    return folder


def _data() -> Path:
    return _DATA or practice_data()


def _science(i=1) -> Path:
    files = sorted((_data() / "Science").glob("*.fit*"))
    return files[i - 1]


def _biases():
    return sorted((_data() / "Bias").glob("*.fit*"))


def _flats():
    return sorted((_data() / "Flat").glob("*.fit*"))


def _close(value, truth, rel=0.05, abs_=None):
    tol = abs_ if abs_ is not None else abs(truth) * rel
    return abs(float(value) - float(truth)) <= tol


def _time_plus(t: str, seconds: float) -> str:
    h, m, s = (float(x) for x in t.split(":"))
    total = int(round(h * 3600 + m * 60 + s + seconds)) % 86400
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"


def _master_flat_ratio():
    """Corner (50x50 box) over centre of a median-combined, normalised master flat, as in module 4."""
    bias = np.median([fits.getdata(f).astype(float) for f in _biases()], axis=0)
    flats = []
    for f in _flats():
        d = fits.getdata(f).astype(float) - bias
        flats.append(d / np.median(d))
    m = np.median(flats, axis=0)
    ny, nx = m.shape
    return float(np.nanmean(m[5:55, 5:55]) / np.nanmean(m[ny // 2 - 25:ny // 2 + 25, nx // 2 - 25:nx // 2 + 25]))


def _light_curve(star_a, star_b):
    from ..sample import STARS
    from ..core.phot import measure
    out = []
    for i, f in enumerate(sorted((_data() / "Science").glob("*.fit*"))):
        pos = [(STARS[s][0] + 1.5 * i, STARS[s][1] - 1.0 * i) for s in (star_a, star_b)]
        a, b = measure(f, pos)
        out.append(a.mag - b.mag)
    return np.array(out)


def _v_real_mag():
    from ..sample import STARS, true_mag
    if not (_data() / "references.csv").exists():  # someone else's data: no known answer
        return float("nan")
    return true_mag(STARS["V"][2])


# name -> (how to work out the truth, how to compare, hint)
def _answers():
    h3 = lambda: fits.getheader(_science(3))  # noqa: E731
    return {
        "object": (lambda: str(h3()["OBJECT"]).strip(), lambda v, t: str(v).strip().upper() == t.upper(),
                   "look for the OBJECT keyword"),
        "filter": (lambda: str(h3()["FILTER"]).strip(), lambda v, t: str(v).strip().upper() == t.upper(),
                   "look for FILTER"),
        "exptime": (lambda: float(h3()["EXPTIME"]), lambda v, t: _close(v, t, abs_=1e-6),
                    "EXPTIME is in seconds"),
        "end_time": (lambda: _time_plus(str(h3()["TIME-OBS"]), float(h3()["EXPTIME"])),
                     lambda v, t: str(v).strip() == t, "start time (TIME-OBS) plus EXPTIME, as HH:MM:SS"),
        "bitpix": (lambda: int(h3()["BITPIX"]), lambda v, t: int(v) == t, "BITPIX is in the header"),
        "saturation": (lambda: float(fits.getdata(_science(1)).max()), lambda v, t: _close(v, t, abs_=0.5),
                       "the largest pixel value in the frame: data.max()"),
        "sky_level": (lambda: float(np.median(fits.getdata(_science(1)))), lambda v, t: _close(v, t, 0.05),
                      "most pixels are sky, so the median is a good sky estimate"),
        "bias_level": (lambda: float(np.median(fits.getdata(_biases()[0]))), lambda v, t: _close(v, t, 0.02),
                       "the median of one bias frame"),
        "read_noise": (lambda: float(np.std(fits.getdata(_biases()[0]).astype(float)
                                            - fits.getdata(_biases()[1]).astype(float)) / math.sqrt(2)),
                       lambda v, t: _close(v, t, 0.10),
                       "subtract two bias frames (as floats!), take the std, divide by sqrt(2)"),
        "flat_corner_ratio": (_master_flat_ratio, lambda v, t: _close(v, t, abs_=0.03),
                              "mean of a corner box divided by mean of a centre box, in the master flat"),
        "drift_x": (lambda: 1.5, lambda v, t: _close(v, t, abs_=0.3),
                    "how far the stars move in x from one frame to the next"),
        "v_amplitude": (lambda: float(np.ptp(_light_curve("V", "C1"))), lambda v, t: _close(v, t, abs_=0.04),
                        "max minus min of the V - C1 magnitudes"),
        "v_real_mag": (_v_real_mag, lambda v, t: _close(v, t, abs_=0.05),
                       "V's instrumental magnitude (same aperture as the reference stars) plus the zero point"),
        "c2_scatter": (lambda: float(np.std(_light_curve("C2", "C1"))), lambda v, t: float(v) < max(0.03, 2 * t),
                       "np.std of the C2 - C1 magnitudes: small means the comparison stars are steady"),
    }


def check(name: str, value) -> bool:
    """Print whether an exercise answer is right. Returns True when it is."""
    answers = _answers()
    if name not in answers:
        raise KeyError(f"no exercise called {name!r}; choose from {', '.join(answers)}")
    truth_fn, same, hint = answers[name]
    if value is ... or value is None:
        print(f"⏳ {name}: not done yet. Replace the ... above with your answer. Hint: {hint}.")
        return False
    truth = truth_fn()
    try:
        ok = bool(same(value, truth))
    except (TypeError, ValueError):
        ok = False
    if ok:
        print(f"✅ {name}: {value!r} is right.")
    else:
        print(f"❌ {name}: {value!r} is not quite right. Hint: {hint}.")
    return ok


# ------------------------------------------------------------------ setup --

def files() -> list[Path]:
    """The workshop files that ship inside fitskit."""
    root = resources.files(__package__) / "files"
    return sorted(Path(str(p)) for p in Path(str(root)).rglob("*") if p.is_file())


def setup(folder: str | Path, solutions: bool = False) -> list[Path]:
    """Copy the notebooks, cheat sheet and slides into folder, and make the practice data there."""
    folder = Path(folder)
    root = Path(str(resources.files(__package__) / "files"))
    written = []
    for src in files():
        rel = src.relative_to(root)
        if rel.parts[0] == "solutions" and not solutions:
            continue
        dest = folder / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        written.append(dest)
    from ..sample import make_sample_night
    make_sample_night(folder / "practice")
    return written
