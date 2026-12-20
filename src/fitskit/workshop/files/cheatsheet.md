# FITS cheat sheet

**A FITS file** is a list of HDUs. Each HDU is a header (80-character text cards,
`KEY = value / comment`) plus, optionally, an image or a table.

| Keyword | Meaning |
|---|---|
| `BITPIX` | pixel type: 16 = whole numbers, −32 = decimals |
| `NAXIS1`, `NAXIS2` | image width, height (pixels) |
| `BZERO`, `BSCALE` | stored value × BSCALE + BZERO = real value |
| `EXPTIME` | exposure time (s) |
| `DATE-OBS`, `TIME-OBS` | when the exposure started (UTC) |
| `FILTER`, `OBJECT`, `IMAGETYP` | filter, target, frame type (bias/flat/object) |
| `CRPIX`, `CRVAL`, `CD1_1`… | WCS: pixel ↔ sky coordinates |

## astropy

```python
from astropy.io import fits
hdul = fits.open("f.fits"); hdul.info()
hdr = fits.getheader("f.fits"); hdr["EXPTIME"]; hdr.comments["EXPTIME"]
data = fits.getdata("f.fits").astype(float)   # always float before maths
value = data[y, x]                              # row (y) first!
np.median(data); data.std(); data.max()
```

## Seeing the data

- **Scale** picks the range shown. `zscale` (around the sky) suits most images.
- **Stretch** brightens faint parts: `linear`, `sqrt`, `asinh`, `log`.
- **Histogram**: the tall peak is the sky, and stars are the long tail to the right.

## Calibration

`calibrated = (science − master bias) ÷ master flat`. A master is the median of many frames,
and a master flat is normalised so that its median is 1.

## fitskit commands

```
fitskit info f.fits          fitskit header f.fits --find EXP     fitskit explain BITPIX
fitskit stats f.fits         fitskit preview f.fits --stretch asinh -o f.png
fitskit bias Bias -p night   fitskit flat Flat -p night            fitskit calibrate Science -p night
fitskit clean night/output/*_cal.fits -p night                     fitskit align ... -p night
fitskit phot frames*.fits --xy "256,250" --xy "180,320" -p night   fitskit run pipeline.yaml
fitskit gui --tutorial       fitskit sample practice               fitskit selftest
```

## Photometry

- **Instrumental magnitude** = −2.5 log₁₀(counts / EXPTIME). Smaller means brighter, and 5 mag = ×100.
- Use an **aperture** about 2 × FWHM and a **sky ring** just outside it.
- **Differential photometry**: V − comparison cancels clouds and airmass.
- SNR 100 ≈ 1% (0.01 mag). Never measure **saturated** stars.
