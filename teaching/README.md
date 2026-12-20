# Teaching copy of PHOTOMETRY.py

`PHOTOMETRY_fixed.py` is `pranav/PHOTOMETRY.py` with its bugs fixed. It keeps the
same functions and the same order, so it can be read side by side with the
original in the workshop. Every change is marked `FIX n` in the code, and the
list is at the top of the file. The original file is unchanged.

It reads the frames from `..\..\pranav\Filter\` and writes everything to
`teaching\output\`, so the raw data folders are never touched.

```powershell
pip install ccdproc photutils astroalign astroquery
python teaching\PHOTOMETRY_fixed.py
```

Tested on the Hanle frames (2026-12-18): master bias, master flat, cosmic-ray
cleaning (about 60,000 cosmic-ray and hot pixels replaced, in about 15 s) and
pixel photometry of a star at x=999.6, y=1104.3 (instrumental magnitude
-8.71 ± 0.015, time 2022-09-19T18:20:27 UTC from TIME-OBS). Plate solving was not
run, because it needs your own astrometry.net key in `ASTROMETRY_NET_API_KEY`.

The fitskit commands do the same steps: `fitskit bias`, `fitskit flat` and
`fitskit calibrate` now, and `clean`, `solve` and `phot` in phase 3.
