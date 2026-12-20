"""Reading FITS files: HDU lists, header lookups and image statistics."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.visualization import ZScaleInterval

# Header keywords worth showing first in a summary, in this order.
KEY_KEYWORDS = [
    "OBJECT", "IMAGETYP", "EXP_TYP", "FILTER", "EXPTIME", "DATE-OBS", "TIME-OBS",
    "TELESCOP", "INSTRUME", "DNAME", "ORIGIN", "OBSERVER", "AIRMASS",
    "BINX", "BINY", "XBINNING", "YBINNING", "CCD-TEMP", "C_TEMP", "GAIN", "RDNOISE",
]


@dataclass
class HDUInfo:
    """A short description of one HDU, read without loading its pixels."""

    index: int
    name: str
    kind: str          # "Primary", "Image", "Table", "BinTable", ...
    shape: tuple       # numpy order (rows, cols); empty when there is no data
    dtype: str         # e.g. "int16 (BITPIX 16, BZERO 32768 -> uint16)"
    header: fits.Header

    @property
    def has_image(self) -> bool:
        return self.kind in ("Primary", "Image", "CompImage") and len(self.shape) >= 2

    @property
    def size_text(self) -> str:
        """Width x height (FITS order), e.g. '2056 x 2048'."""
        return " x ".join(str(n) for n in self.shape[::-1]) if self.shape else "no data"


_KIND = {
    "PrimaryHDU": "Primary",
    "ImageHDU": "Image",
    "CompImageHDU": "CompImage",
    "TableHDU": "Table",
    "BinTableHDU": "BinTable",
}


def _dtype_text(header: fits.Header) -> str:
    bitpix = header.get("BITPIX")
    if bitpix is None:
        return ""
    base = {8: "uint8", 16: "int16", 32: "int32", 64: "int64", -32: "float32", -64: "float64"}.get(bitpix, "?")
    bzero, bscale = header.get("BZERO", 0), header.get("BSCALE", 1)
    if bitpix == 16 and bzero == 32768 and bscale == 1:
        return "uint16"
    if bitpix == 32 and bzero == 2**31 and bscale == 1:
        return "uint32"
    if bzero or bscale != 1:
        return f"{base} scaled (BZERO {bzero}, BSCALE {bscale})"
    return base


def list_hdus(path: str | Path) -> list[HDUInfo]:
    """Describe every HDU in a file without reading pixel data."""
    out = []
    with fits.open(path, ignore_missing_simple=True) as hdul:
        for i, hdu in enumerate(hdul):
            hdr = hdu.header.copy()
            naxis = hdr.get("NAXIS", 0) or 0
            shape = tuple(hdr.get(f"NAXIS{n}", 0) for n in range(naxis, 0, -1))
            out.append(HDUInfo(
                index=i,
                name=hdu.name or ("PRIMARY" if i == 0 else f"HDU{i}"),
                kind=_KIND.get(type(hdu).__name__, type(hdu).__name__),
                shape=shape,
                dtype=_dtype_text(hdr),
                header=hdr,
            ))
    return out


def _pick_image_hdu(hdus: list[HDUInfo], hdu: int | None) -> HDUInfo:
    if hdu is not None:
        if not 0 <= hdu < len(hdus):
            raise ValueError(f"HDU {hdu} does not exist (file has {len(hdus)} HDUs, numbered 0 to {len(hdus) - 1})")
        if not hdus[hdu].has_image:
            raise ValueError(f"HDU {hdu} has no image data")
        return hdus[hdu]
    for info in hdus:
        if info.has_image:
            return info
    raise ValueError("this file has no image data in any HDU")


def load_data(path: str | Path, hdu: int | None = None) -> tuple[np.ndarray, fits.Header, int]:
    """Return (full float64 array, header, hdu index) for an image HDU, cubes included.

    With hdu=None the first HDU holding an image is used.
    """
    info = _pick_image_hdu(list_hdus(path), hdu)
    with fits.open(path, ignore_missing_simple=True, memmap=False) as hdul:
        data = np.asarray(hdul[info.index].data, dtype=np.float64)
    return data, info.header, info.index


def load_image(path: str | Path, hdu: int | None = None, plane: int = 0) -> tuple[np.ndarray, fits.Header, int]:
    """Return (2-D float64 image, header, hdu index).

    With hdu=None the first HDU holding an image is used. Cubes are reduced to one
    2-D plane: `plane` counts through all planes of the extra axes.
    """
    from .display import image_plane

    data, header, idx = load_data(path, hdu)
    return image_plane(data, plane), header, idx


def key_values(header: fits.Header) -> list[tuple[str, object, str]]:
    """The commonly useful keywords present in a header, as (key, value, comment)."""
    return [(k, header[k], header.comments[k]) for k in KEY_KEYWORDS if k in header]


def find_keywords(header: fits.Header, pattern: str) -> list[tuple[str, object, str]]:
    """Header cards whose keyword matches `pattern` (case-insensitive).

    A plain word matches keywords containing it (EXP finds EXPTIME and EXP_TYP);
    wildcards * and ? are used as a glob (NAXIS? finds NAXIS1, NAXIS2).
    """
    pat = pattern.upper()
    glob = pat if any(c in pat for c in "*?[") else f"*{pat}*"
    out = []
    for card in header.cards:
        key = card.keyword
        if key and fnmatch.fnmatchcase(key, glob):
            out.append((key, card.value, card.comment))
    return out


def saturation_level(header: fits.Header) -> float | None:
    """The pixel value at which the detector saturates, if it can be known."""
    for key in ("SATURATE", "SATLEVEL", "MAXLIN"):
        if key in header:
            return float(header[key])
    bitpix, bzero = header.get("BITPIX"), header.get("BZERO", 0)
    if bitpix == 16:
        return 65535.0 if bzero == 32768 else 32767.0
    if bitpix == 8:
        return 255.0
    return None  # float images: unknown


def detect_saturation(data: np.ndarray, header: fits.Header | None = None) -> float | None:
    """The saturation level of this frame: the header's SATURATE if given, else a pile-up
    of 5 or more pixels on the maximum (e.g. 16383 for a 14-bit camera), else the format's limit."""
    if header is not None:
        for key in ("SATURATE", "SATLEVEL", "MAXLIN"):
            if key in header:
                return float(header[key])
    finite = data[np.isfinite(data)]
    if finite.size:
        vmax = float(finite.max())
        if int((finite == vmax).sum()) >= 5:
            return vmax
    if header is not None and header.get("BITPIX", -32) > 0:
        return saturation_level(header)
    return None


def image_stats(data: np.ndarray, header: fits.Header | None = None,
                saturation: float | None = None) -> dict:
    """Basic statistics of an image, ignoring NaN and infinite pixels.

    `saturation` overrides the level guessed from the header. `pixels_at_max` counts
    pixels sitting exactly on the maximum: many of them usually means the camera
    saturated there, even when that is below the format's limit (e.g. a 14-bit
    camera stored as 16-bit tops out near 16383, not 65535).
    """
    finite = data[np.isfinite(data)]
    if finite.size == 0:
        raise ValueError("image has no finite pixels")
    sat = saturation if saturation is not None else (saturation_level(header) if header is not None else None)
    vmax = float(finite.max())
    return {
        "pixels": int(data.size),
        "bad_pixels": int(data.size - finite.size),
        "min": float(finite.min()),
        "max": vmax,
        "mean": float(finite.mean()),
        "median": float(np.median(finite)),
        "std": float(finite.std()),
        "saturation_level": sat,
        "saturated_pixels": int((finite >= sat).sum()) if sat is not None else None,
        "pixels_at_max": int((finite == vmax).sum()),
    }


def zscale_limits(data: np.ndarray) -> tuple[float, float]:
    """The zscale display range (as used by DS9 and IRAF) for an image."""
    finite = data[np.isfinite(data)]
    return tuple(float(v) for v in ZScaleInterval().get_limits(finite))
