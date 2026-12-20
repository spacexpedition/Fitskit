"""Save a quick-look PNG of a FITS image."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .display import make_norm
from .io import load_image


def render_png(img: np.ndarray, out: str | Path, scale: str = "zscale", stretch: str = "linear",
               cmap: str = "gray", vmin: float | None = None, vmax: float | None = None,
               max_size: int = 1200) -> Path:
    """Write a 2-D array as a PNG using the same scale and stretch as the GUI."""
    import matplotlib.pyplot as plt  # imported here so `import fitskit` stays fast

    norm, _, _ = make_norm(img, scale, stretch, vmin, vmax)
    step = max(1, int(np.ceil(max(img.shape) / max_size)))
    if step > 1:
        h, w = (img.shape[0] // step) * step, (img.shape[1] // step) * step
        img = np.nanmean(img[:h, :w].reshape(h // step, step, w // step, step), axis=(1, 3))
    rgba = plt.get_cmap(cmap)(norm(img))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.imsave(out, rgba, origin="lower")
    return out


def save_preview(path: str | Path, out: str | Path, hdu: int | None = None, cmap: str = "gray",
                 scale: str = "zscale", stretch: str = "linear", vmin: float | None = None,
                 vmax: float | None = None, plane: int = 0, max_size: int = 1200) -> Path:
    """Write a PNG of the image in `path` to `out` and return `out`.

    The image is shown with the origin at the bottom left, like DS9. Big images
    are block-averaged so the longest side is at most `max_size` pixels.
    """
    img, _, _ = load_image(path, hdu, plane)
    return render_png(img, out, scale, stretch, cmap, vmin, vmax, max_size)
