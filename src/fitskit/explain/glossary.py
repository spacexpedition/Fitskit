"""Plain-language meanings of common FITS header keywords. Works offline, no AI."""

from __future__ import annotations

import re

GLOSSARY: dict[str, str] = {
    # Structure
    "SIMPLE": "T means the file follows the FITS standard. It is always the first keyword.",
    "BITPIX": "How each pixel is stored: 8, 16, 32 or 64 are whole numbers with that many bits; "
              "-32 and -64 are decimal (floating-point) numbers.",
    "NAXIS": "How many dimensions the data has: 2 for an image, 3 for a cube, 0 for no data.",
    "NAXIS1": "Image width in pixels (the length of the first axis, x).",
    "NAXIS2": "Image height in pixels (the length of the second axis, y).",
    "NAXIS3": "Number of planes in a data cube (the third axis).",
    "EXTEND": "T means more blocks of data (extensions) may follow this one in the file.",
    "BZERO": "An offset added to every stored value. 32768 with BITPIX 16 is the usual trick "
             "for storing 0 to 65535 camera counts.",
    "BSCALE": "A factor every stored value is multiplied by (true value = BZERO + BSCALE x stored).",
    "BUNIT": "The unit of the pixel values, for example ADU (camera counts) or electrons.",
    "XTENSION": "The type of this extension: IMAGE, TABLE or BINTABLE.",
    "EXTNAME": "The name of this extension, used to find it in the file.",
    "PCOUNT": "Size of extra data after a table (usually 0).",
    "GCOUNT": "Number of data groups (almost always 1).",
    "COMMENT": "A free-text note. It has no value.",
    "HISTORY": "A note recording a processing step done to the file.",
    # Exposure
    "EXPTIME": "How long the shutter was open, in seconds. Longer exposures collect more light.",
    "EXPOSURE": "How long the shutter was open, in seconds (same as EXPTIME).",
    "EXP_TYP": "The kind of frame: Light (sky), Bias, Dark or Flat.",
    "IMAGETYP": "The kind of frame: object/light, bias, dark or flat. Calibration code uses this to sort files.",
    "OBSTYPE": "The kind of frame: object, bias, dark or flat.",
    "OBJECT": "The name of the target the telescope was pointed at.",
    "FILTER": "The colour filter in front of the camera (for example R, V, B). "
              "Calibrate with flats taken through the same filter.",
    # Time
    "DATE-OBS": "The date (and sometimes time) the exposure started, in UTC.",
    "TIME-OBS": "The time the exposure started, in UTC.",
    "UT": "Universal Time at the start of the exposure (some observatories use TIME-OBS instead).",
    "MJD-OBS": "Modified Julian Date at the start of the exposure: a day count used for light curves.",
    "JD": "Julian Date of the observation: a continuous day count used in astronomy.",
    "DATE": "When this file was written, which can differ from when it was observed.",
    # Telescope and site
    "TELESCOP": "The telescope used.",
    "INSTRUME": "The camera or instrument used.",
    "DNAME": "The camera name.",
    "ORIGIN": "The observatory or organisation that made the file.",
    "OBSERVER": "Who took the observation.",
    "OBSERVAT": "The observatory where the data was taken.",
    "AIRMASS": "How much air the light passed through: 1.0 straight up, about 2 at 30 degrees "
               "above the horizon. Higher airmass dims and reddens stars.",
    "PID": "The proposal or programme ID the time was awarded to.",
    "FOCUSV": "The telescope focuser position.",
    # Pointing
    "RA": "Right ascension of the pointing (the sky's east-west coordinate).",
    "DEC": "Declination of the pointing (the sky's north-south coordinate).",
    "OBJCTRA": "Right ascension of the target.",
    "OBJCTDEC": "Declination of the target.",
    "CATRA": "Catalogue right ascension of the target (here in hours).",
    "CATDEC": "Catalogue declination of the target (in degrees).",
    "APRA": "Apparent right ascension, corrected for precession and refraction (in hours).",
    "APDEC": "Apparent declination, corrected for precession and refraction (in degrees).",
    "APHA": "Apparent hour angle: how far the target is from the meridian, in hours.",
    "TELRA": "Where the telescope reports it is pointing: right ascension.",
    "TELDEC": "Where the telescope reports it is pointing: declination.",
    "TELHA": "Telescope hour angle, in hours from the meridian.",
    "OFFRA": "Right ascension after any pointing offset.",
    "OFFDEC": "Declination after any pointing offset.",
    "EQUINOX": "The reference year of the coordinate system, usually 2000.",
    "EPOCH": "The reference year of the coordinates (older name for EQUINOX).",
    "RADESYS": "The celestial reference frame, usually ICRS or FK5.",
    # Camera
    "BINX": "Horizontal binning: how many sensor pixels are added into one image pixel.",
    "BINY": "Vertical binning: how many sensor pixels are added into one image pixel.",
    "XBINNING": "Horizontal binning factor.",
    "YBINNING": "Vertical binning factor.",
    "GAIN": "Electrons per count (e-/ADU). Converts pixel values to detected photons.",
    "EGAIN": "Electrons per count (e-/ADU).",
    "RDNOISE": "Read noise in electrons: the noise added each time the sensor is read out.",
    "SATURATE": "The pixel value at which the sensor saturates. Stars brighter than this cannot be measured.",
    "CCD-TEMP": "Sensor temperature in Celsius. Colder sensors have less dark current.",
    "C_TEMP": "Sensor temperature in Celsius. Colder sensors have less dark current.",
    "SET-TEMP": "The sensor temperature the cooler was asked to reach.",
    "C_POW": "How hard the camera cooler is working, in percent.",
    "H_TEMP": "Temperature of the camera's heat sink.",
    "AMBTEMP": "Air temperature near the telescope.",
    "XPIXSZ": "Pixel width in micrometres.",
    "YPIXSZ": "Pixel height in micrometres.",
    "FOCALLEN": "Telescope focal length in millimetres.",
    # WCS
    "WCSAXES": "Number of axes in the sky-coordinate (WCS) solution.",
    "CTYPE1": "Coordinate type of axis 1, e.g. RA---TAN (right ascension, tangent projection).",
    "CTYPE2": "Coordinate type of axis 2, e.g. DEC--TAN.",
    "CRVAL1": "Sky coordinate (RA, degrees) at the reference pixel.",
    "CRVAL2": "Sky coordinate (Dec, degrees) at the reference pixel.",
    "CRPIX1": "x position of the reference pixel.",
    "CRPIX2": "y position of the reference pixel.",
    "CDELT1": "Degrees per pixel along x.",
    "CDELT2": "Degrees per pixel along y.",
    "CUNIT1": "Unit of axis 1 coordinates, usually deg.",
    "CUNIT2": "Unit of axis 2 coordinates, usually deg.",
}

# Numbered families: (pattern, template). {n} is filled from the keyword.
_FAMILIES = [
    (r"NAXIS(\d+)", "Length of data axis {n} in pixels."),
    (r"CD(\d)_(\d)", "One entry of the CD matrix, which maps pixel steps to sky degrees (rotation and scale)."),
    (r"PC(\d)_(\d)", "One entry of the PC matrix, which rotates and skews pixel axes before scaling to the sky."),
    (r"CTYPE(\d+)", "Coordinate type of axis {n}."),
    (r"CRVAL(\d+)", "Coordinate value at the reference pixel, axis {n}."),
    (r"CRPIX(\d+)", "Reference pixel position along axis {n}."),
    (r"[AB]P?_\d+_\d+", "A distortion (SIP) coefficient from the plate solution."),
    (r"[AB]P?_ORDER", "The polynomial order of the SIP distortion correction."),
]


def explain_keyword(key: str, header_comment: str | None = None) -> str | None:
    """A plain-language meaning for a header keyword, or None if unknown.

    Falls back to the comment in the file's own header when the glossary has nothing.
    """
    k = key.strip().upper()
    if k in GLOSSARY:
        return GLOSSARY[k]
    for pattern, template in _FAMILIES:
        m = re.fullmatch(pattern, k)
        if m:
            return template.format(n=m.group(1) if m.groups() else "")
    if header_comment:
        return f"(from the file) {header_comment.strip()}"
    return None
