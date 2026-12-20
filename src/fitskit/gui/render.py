"""Drawing helpers shared by the window apps (Qt now, Tk classic viewer).

They only touch matplotlib Figure/Axes objects, so they work with any toolkit.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .. import core

COLOR_A, COLOR_B = "#1f77b4", "#d62728"


@dataclass
class Display:
    scale: str = "zscale"
    stretch: str = "linear"
    cmap: str = "gray"
    vmin: float | None = None   # used when scale == "manual"
    vmax: float | None = None

    def norm(self, img, own_limits: bool = True):
        """(norm, lo, hi). own_limits=False ignores manual limits (for the second image)."""
        if self.scale == "manual" and own_limits and self.vmin is not None and self.vmax is not None:
            return core.make_norm(img, "manual", self.stretch, self.vmin, self.vmax)
        return core.make_norm(img, "zscale" if self.scale == "manual" else self.scale, self.stretch)


def draw_images(fig, a_img, display: Display, b_img=None, mode: str = "single",
                a_title: str = "", b_title: str = "", colorbar: bool = True, colors=None):
    """Draw one image, two side by side (linked zoom), or two stacked for blinking.

    Returns (artists, axes, (lo, hi)) where artists/axes are dicts with keys "a" and "b".
    """
    color_a, color_b = colors or (COLOR_A, COLOR_B)
    fig.clear()
    kw = dict(origin="lower", cmap=display.cmap, interpolation="nearest")
    norm_a, lo, hi = display.norm(a_img)
    artists, axes = {}, {}
    if b_img is not None and mode == "compare":
        ax1 = fig.add_subplot(121)
        ax2 = fig.add_subplot(122, sharex=ax1, sharey=ax1)
        artists["a"] = ax1.imshow(a_img, norm=norm_a, **kw)
        artists["b"] = ax2.imshow(b_img, norm=display.norm(b_img, False)[0], **kw)
        ax1.set_title(a_title, color=color_a, fontsize=10)
        ax2.set_title(b_title, color=color_b, fontsize=10)
        ax2.tick_params(labelleft=False)
        axes = {"a": ax1, "b": ax2}
    else:
        ax = fig.add_subplot(111)
        artists["a"] = ax.imshow(a_img, norm=norm_a, **kw)
        axes = {"a": ax}
        if b_img is not None and mode == "blink":
            artists["b"] = ax.imshow(b_img, norm=display.norm(b_img, False)[0], visible=False, **kw)
            axes["b"] = ax
            ax.set_title(f"A: {a_title}", color=color_a, fontsize=10)
        else:
            if a_title:
                ax.set_title(a_title, fontsize=10)
            if colorbar:
                fig.colorbar(artists["a"], ax=ax, fraction=0.046, pad=0.04)
    for ax in set(axes.values()):
        ax.set_xlabel("x (pixel)")
    axes["a"].set_ylabel("y (pixel)")
    try:
        fig.tight_layout()
    except Exception:
        pass
    return artists, axes, (lo, hi)


def draw_histogram(ax, images, lo: float, hi: float, scale: str = "zscale", band=("#ffcc00", "#aa8800")):
    """Log-scale histogram of one or two images with the on-screen range shaded.

    images: list of (img, label, colour).
    """
    ax.clear()
    width = hi - lo
    limits = (lo - 0.5 * width, hi + 0.5 * width)
    for img, _, _ in images[1:]:
        blo, bhi = core.display_limits(img, "zscale" if scale == "manual" else scale)
        limits = (min(limits[0], blo - 0.5 * (bhi - blo)), max(limits[1], bhi + 0.5 * (bhi - blo)))
    any_counts = False
    for img, label, color in images:
        counts, edges = core.histogram(img, bins=200, limits=limits)
        any_counts |= bool(np.any(counts > 0))
        ax.stairs(counts, edges, color=color, label=label, fill=len(images) == 1, alpha=0.8)
    ax.axvspan(lo, hi, color=band[0], alpha=0.2 if band[0] == "#ffcc00" else 0.10, label="shown on screen")
    ax.axvline(lo, color=band[1], lw=1)
    ax.axvline(hi, color=band[1], lw=1)
    if any_counts:
        ax.set_yscale("log")
    ax.set_xlabel("pixel value (counts)")
    ax.set_ylabel("number of pixels")
    ax.legend(fontsize=8, loc="upper right")


def status_text(name: str, s: dict) -> str:
    if not s:
        return name
    text = (f"{name}   min {s['min']:.6g}   max {s['max']:.6g}   mean {s['mean']:.6g}   "
            f"median {s['median']:.6g}   std {s['std']:.6g}")
    if s.get("pixels_at_max", 0) >= 5 and (s["saturation_level"] is None or s["max"] < s["saturation_level"]):
        text += f"   ⚠ {s['pixels_at_max']} pixels at the maximum (saturated?)"
    elif s.get("saturated_pixels"):
        text += f"   ⚠ {s['saturated_pixels']} saturated pixels"
    if s.get("bad_pixels"):
        text += f"   {s['bad_pixels']} NaN pixels"
    return text


def cursor_text(img, x: int, y: int, wcs=None, other=None) -> str:
    if not (0 <= y < img.shape[0] and 0 <= x < img.shape[1]):
        return ""
    text = f"x={x}  y={y}  value={img[y, x]:.6g}"
    if other is not None and 0 <= y < other.shape[0] and 0 <= x < other.shape[1]:
        text += f"  (other: {other[y, x]:.6g})"
    if wcs is not None:
        try:
            sky = wcs.pixel_to_world(x, y)
            text += (f"  RA={sky.ra.to_string('hour', sep=':', precision=2)}"
                     f"  Dec={sky.dec.to_string(sep=':', precision=1, alwayssign=True)}")
        except Exception:
            pass
    return text


def thumbnail(img: np.ndarray, max_size: int = 1024) -> np.ndarray:
    """Block-average a big image for quick before/after previews."""
    step = max(1, int(np.ceil(max(img.shape) / max_size)))
    if step == 1:
        return img
    h, w = (img.shape[0] // step) * step, (img.shape[1] // step) * step
    with np.errstate(invalid="ignore"):
        return np.nanmean(img[:h, :w].reshape(h // step, step, w // step, step), axis=(1, 3))


class Loaded:
    """One open file and the plane being shown (toolkit-independent)."""

    def __init__(self, path):
        from pathlib import Path

        self.path = Path(path)
        self.hdus = core.list_hdus(self.path)
        self.hdu = 0
        self.plane = 0
        self.data = None
        self.header = None
        self.wcs = None
        self.stats = {}
        self.select_hdu(next((h.index for h in self.hdus if h.has_image), 0))

    @property
    def img(self):
        return None if self.data is None else core.image_plane(self.data, self.plane)

    @property
    def name(self):
        return self.path.name

    @property
    def default_hdu(self):
        return next((h.index for h in self.hdus if h.has_image), 0)

    def select_hdu(self, k: int):
        self.hdu, self.plane = k, 0
        info = self.hdus[k]
        self.header = info.header
        self.wcs = core.safe_wcs(info.header)
        if info.has_image:
            self.data, _, _ = core.load_data(self.path, k)
            self.stats = core.image_stats(self.img, self.header)
        else:
            self.data, self.stats = None, {}

    def set_plane(self, p: int):
        self.plane = p
        if self.data is not None:
            self.stats = core.image_stats(self.img, self.header)
