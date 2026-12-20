"""How an image is turned into something to look at: scale, stretch, planes, histogram, WCS.

Shared by `fitskit preview` and the GUI so both draw an image the same way.
"""

from __future__ import annotations

import numpy as np
from astropy.visualization import (
    AsinhStretch, ImageNormalize, LinearStretch, LogStretch, ManualInterval, MinMaxInterval,
    PercentileInterval, SqrtStretch, SquaredStretch, ZScaleInterval,
)
from astropy.wcs import WCS

# Names as typed on the command line (lower case) and shown in the GUI.
SCALES = ["zscale", "minmax", "99.5%", "99%", "98%", "95%", "90%", "manual"]
STRETCHES = {
    "linear": LinearStretch,
    "log": LogStretch,
    "sqrt": SqrtStretch,
    "asinh": AsinhStretch,
    "squared": SquaredStretch,
}
COLORMAPS = ["gray", "gray_r", "viridis", "magma", "inferno", "cividis", "hot", "coolwarm"]


def n_planes(data: np.ndarray) -> int:
    """How many 2-D planes an array holds (1 for a plain image)."""
    return 1 if data.ndim <= 2 else int(np.prod(data.shape[:-2]))


def image_plane(data: np.ndarray, plane: int = 0) -> np.ndarray:
    """The 2-D plane to display. Cubes are flattened over their extra axes."""
    if data.ndim == 2:
        return data
    if data.ndim == 1:
        return data[np.newaxis, :]
    flat = data.reshape((-1,) + data.shape[-2:])
    return flat[min(max(plane, 0), flat.shape[0] - 1)]


def display_limits(img: np.ndarray, scale: str = "zscale",
                   vmin: float | None = None, vmax: float | None = None) -> tuple[float, float]:
    """The (low, high) pixel values mapped to black and white for a scale name."""
    finite = img[np.isfinite(img)]
    if finite.size == 0:
        finite = np.array([0.0, 1.0])
    s = scale.lower()
    if s == "zscale":
        lo, hi = ZScaleInterval().get_limits(finite)
    elif s == "minmax":
        lo, hi = MinMaxInterval().get_limits(finite)
    elif s == "manual":
        if vmin is None or vmax is None:
            raise ValueError("manual scale needs both a minimum and a maximum")
        lo, hi = ManualInterval(vmin, vmax).get_limits(finite)
    elif s.endswith("%"):
        lo, hi = PercentileInterval(float(s.rstrip("%"))).get_limits(finite)
    else:
        raise ValueError(f"unknown scale '{scale}'; choose from {', '.join(SCALES)}")
    lo, hi = float(lo), float(hi)
    if hi <= lo:
        hi = lo + 1.0
    return lo, hi


def make_norm(img: np.ndarray, scale: str = "zscale", stretch: str = "linear",
              vmin: float | None = None, vmax: float | None = None) -> tuple[ImageNormalize, float, float]:
    """A matplotlib normalisation for the chosen scale and stretch. Returns (norm, low, high)."""
    if stretch.lower() not in STRETCHES:
        raise ValueError(f"unknown stretch '{stretch}'; choose from {', '.join(STRETCHES)}")
    lo, hi = display_limits(img, scale, vmin, vmax)
    norm = ImageNormalize(vmin=lo, vmax=hi, stretch=STRETCHES[stretch.lower()](), clip=True)
    return norm, lo, hi


def histogram(img: np.ndarray, bins: int = 256, limits: tuple[float, float] | None = None):
    """Pixel-value histogram of the finite pixels: (counts, bin_edges).

    `limits` restricts the range (e.g. a little wider than the display range);
    by default the 0.1 to 99.9 percentile range is used so a few hot pixels
    don't squash everything into one bar.
    """
    finite = img[np.isfinite(img)]
    if finite.size == 0:
        return np.zeros(bins), np.linspace(0, 1, bins + 1)
    if limits is None:
        limits = tuple(np.percentile(finite, [0.1, 99.9]))
    lo, hi = limits
    if hi <= lo:
        hi = lo + 1
    return np.histogram(finite, bins=bins, range=(lo, hi))


def safe_wcs(header) -> WCS | None:
    """The celestial WCS in a header, or None if it has none."""
    import warnings

    from astropy.wcs import FITSFixedWarning

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FITSFixedWarning)
            w = WCS(header).celestial
        return w if w.has_celestial else None
    except Exception:
        return None
