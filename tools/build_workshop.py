"""Builds the workshop notebooks (learner + solution versions) from the lessons below.

    python tools/build_workshop.py

Writes src/fitskit/workshop/files/: 01..06 notebooks, solutions/, and copies the
cheat sheet, slides and instructor guide from workshop_src/. Edit the lessons here,
not the .ipynb files, then rebuild.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "fitskit" / "workshop" / "files"
SRC = ROOT / "workshop_src"

SETUP = """# Run this cell first (Shift+Enter). It makes the practice data the first time.
%matplotlib inline
import numpy as np
import matplotlib.pyplot as plt
from astropy.io import fits
from fitskit.workshop import check, practice_data

DATA = practice_data()          # a folder with Bias/, Flat/ and Science/
print("Practice data is in", DATA.resolve())"""


def md(text):
    return ("md", text.strip("\n"))


def code(text):
    return ("code", text.strip("\n"))


def ex(learner, solution):
    """An exercise: the learner sees `learner`, the solutions notebook shows `solution`."""
    return ("ex", learner.strip("\n"), solution.strip("\n"))


LESSONS = {}

LESSONS["01_meet_a_fits_file"] = ("Module 1: Meet a FITS file", "60 min", [
    md("""
**You will learn:** what a FITS file is, what HDUs and header cards are, and how to read
the facts of an observation (object, filter, exposure, time) from the header.

FITS (Flexible Image Transport System) has been astronomy's standard file format since 1981.
Every telescope, from a 50 cm school telescope to JWST, can write it, and a file written
in 1981 can still be read today. That is why it is so simple."""),
    code(SETUP),
    md("""
## 1. A FITS file starts with plain text

Let's look at the first bytes of a science frame. The header is made of **cards**: lines
of exactly 80 characters, `KEYWORD = value / comment`. It ends with `END`, and then the
pixel numbers follow as binary data."""),
    code("""
raw = (DATA / "Science" / "target_R_01.fits").read_bytes()
for i in range(0, 80 * 18, 80):
    print(raw[i:i + 80].decode("ascii"))"""),
    md("""
## 2. HDUs: the boxes inside a FITS file

A FITS file is a list of **HDUs** (Header Data Units). Each one is a header plus,
optionally, data: an image or a table. Our camera writes just one, the *primary* HDU."""),
    code("""
hdul = fits.open(DATA / "Science" / "target_R_01.fits")
hdul.info()"""),
    code("""
header = hdul[0].header
header"""),
    md("""
## 3. Reading single keywords

`header["KEY"]` gives a value and `header.comments["KEY"]` gives its comment. fitskit can
explain keywords in plain words, as `fitskit explain KEYWORD` does in a terminal."""),
    code("""
from fitskit.explain import explain_keyword
for key in ["BITPIX", "NAXIS1", "NAXIS2", "EXPTIME", "IMAGETYP"]:
    print(f"{key:9s} = {header[key]!s:12s} {explain_keyword(key)}")"""),
    md("""
**BITPIX = 16** means each pixel is a 16-bit whole number. Together with BZERO = 32768,
that gives values from 0 to 65535. Our camera only uses 14 bits, though (0 to 16383):
keep that in mind for module 2."""),
    md("## Exercises\n\nUse frame **3** (`Science/target_R_03.fits`) for these."),
    ex('''
h3 = fits.getheader(DATA / "Science" / "target_R_03.fits")
answer = ...   # the OBJECT name, as text
check("object", answer)''', '''
h3 = fits.getheader(DATA / "Science" / "target_R_03.fits")
answer = h3["OBJECT"]
check("object", answer)'''),
    ex('''
answer = ...   # which filter was used?
check("filter", answer)''', '''
answer = h3["FILTER"]
check("filter", answer)'''),
    ex('''
answer = ...   # exposure time in seconds
check("exptime", answer)''', '''
answer = h3["EXPTIME"]
check("exptime", answer)'''),
    ex('''
# When did the exposure END? Start time (TIME-OBS) + EXPTIME, written as "HH:MM:SS".
answer = ...
check("end_time", answer)''', '''
from datetime import datetime, timedelta
start = datetime.strptime(h3["TIME-OBS"], "%H:%M:%S")
answer = (start + timedelta(seconds=h3["EXPTIME"])).strftime("%H:%M:%S")
check("end_time", answer)'''),
    ex('''
answer = ...   # BITPIX of frame 3
check("bitpix", answer)''', '''
answer = h3["BITPIX"]
check("bitpix", answer)'''),
    md("""
**Try the same in the app:** `fitskit gui` opens the window app. Open `target_R_03.fits`,
use the Header panel's search box, and click a keyword to see what it means. In a terminal,
`fitskit info practice/Science/target_R_03.fits` prints the same summary."""),
])

LESSONS["02_seeing_the_data"] = ("Module 2: Seeing the data", "60 min", [
    md("""
**You will learn:** why a FITS image looks black at first, what a histogram tells you,
and how scale (zscale) and stretch (asinh, log) make faint things visible."""),
    code(SETUP),
    code("""
data = fits.getdata(DATA / "Science" / "target_R_01.fits").astype(float)
print(data.shape, data.dtype, "min", data.min(), "max", data.max())"""),
    md("""
## 1. Counts are not a picture

Each pixel holds a count of light. If we map the smallest count to black and the largest to
white (*min/max*), almost everything is black: a few bright stars use up the whole range."""),
    code("""
fig, ax = plt.subplots(1, 2, figsize=(11, 5))
ax[0].imshow(data, cmap="gray", origin="lower")
ax[0].set_title("min/max (linear)")
ax[1].hist(data.ravel(), bins=300, log=True)
ax[1].set_xlabel("pixel value"); ax[1].set_ylabel("number of pixels")
ax[1].set_title("histogram: the big peak is the sky")
plt.show()"""),
    md("""
## 2. zscale: show the range where the sky lives

`zscale` (from the IRAF software) picks limits just around the sky level, so stars stand out
against a grey sky. fitskit's viewer uses it by default."""),
    code("""
from astropy.visualization import ZScaleInterval, ImageNormalize, AsinhStretch, LogStretch, LinearStretch
fig, ax = plt.subplots(1, 3, figsize=(15, 5))
for a, (name, stretch) in zip(ax, [("linear", LinearStretch()), ("asinh", AsinhStretch()), ("log", LogStretch())]):
    norm = ImageNormalize(data, interval=ZScaleInterval(), stretch=stretch)
    a.imshow(data, cmap="gray", origin="lower", norm=norm)
    a.set_title(f"zscale + {name}")
plt.show()"""),
    md("""
## 3. Reading pixel values

Python indexes images as `data[y, x]`: **row first**. The app's status bar shows (x, y) as you
move the mouse. The practice star V is near x = 256, y = 250."""),
    code("""
x, y = 256, 250
print("V star peak:", data[y - 3:y + 4, x - 3:x + 4].max())
print("sky near it:", np.median(data[y + 20:y + 40, x - 10:x + 10]))"""),
    md("## Exercises"),
    ex('''
# 1. The brightest pixel in the frame. Star S at (400, 400) is so bright it hits the
#    camera's limit: every pixel there has the same, largest possible value.
answer = ...
check("saturation", answer)''', '''
answer = data.max()
check("saturation", answer)'''),
    ex('''
# 2. The sky level of frame 1 (most pixels are sky).
answer = ...
check("sky_level", answer)''', '''
answer = np.median(data)
check("sky_level", answer)'''),
    ex('''
# 3. Save a PNG of frame 1 with the stretch you like best. fitskit can do it in one line:
from fitskit.core import save_preview
# save_preview(DATA / "Science" / "target_R_01.fits", "frame1.png", scale="zscale", stretch=...)''', '''
from fitskit.core import save_preview
save_preview(DATA / "Science" / "target_R_01.fits", "frame1.png", scale="zscale", stretch="asinh")
print("wrote frame1.png")'''),
    md("""
**Why it matters:** a saturated star has lost light. Its true brightness is unknown, so it
must never be used for measurements. fitskit flags such stars as `saturated`.

**In the app:** change Scale and Stretch in the toolbar, then open the Histogram panel. The
command for each change appears in the Show command panel, for example
`fitskit preview target_R_01.fits --stretch asinh -o target_R_01.png`."""),
])

LESSONS["03_fits_in_python"] = ("Module 3: FITS in Python", "60 min", [
    md("""
**You will learn:** to treat an image as a NumPy array, and to use simple statistics to tell
a bias frame from a science frame and to measure the camera's read noise."""),
    code(SETUP),
    code("""
def stats(path):
    d = fits.getdata(path).astype(float)   # always convert to float before doing maths!
    return {"mean": d.mean(), "median": np.median(d), "std": d.std(), "min": d.min(), "max": d.max()}

bias = DATA / "Bias" / "bias_01.fits"
sci = DATA / "Science" / "target_R_01.fits"
for name, p in [("bias", bias), ("science", sci)]:
    print(name.ljust(8), {k: round(v, 1) for k, v in stats(p).items()})"""),
    md("""
## Why `.astype(float)`?

The pixels are stored as unsigned 16-bit integers. Subtracting two such arrays can "wrap
around": 5 − 7 becomes 65534 instead of −2. Converting to float first avoids that."""),
    code("""
a = np.array([5], dtype=np.uint16); b = np.array([7], dtype=np.uint16)
print("uint16:", a - b, "  float:", a.astype(float) - b.astype(float))"""),
    md("""
## Mean or median?

A bias frame has no light, so its mean and median are almost equal. A science frame has
stars: a few very bright pixels pull the mean up, but the median stays at the sky. That is
why we use medians for sky levels."""),
    md("## Exercises"),
    ex('''
# 1. The bias level: the median of bias_01.fits
answer = ...
check("bias_level", answer)''', '''
answer = np.median(fits.getdata(DATA / "Bias" / "bias_01.fits"))
check("bias_level", answer)'''),
    ex('''
# 2. The read noise. The std of a single bias frame also contains fixed patterns. Subtract two
#    bias frames to cancel them, take the std of the difference and divide by sqrt(2)
#    (the noise of two frames adds up).
b1 = fits.getdata(DATA / "Bias" / "bias_01.fits").astype(float)
b2 = fits.getdata(DATA / "Bias" / "bias_02.fits").astype(float)
answer = ...
check("read_noise", answer)''', '''
b1 = fits.getdata(DATA / "Bias" / "bias_01.fits").astype(float)
b2 = fits.getdata(DATA / "Bias" / "bias_02.fits").astype(float)
answer = np.std(b1 - b2) / np.sqrt(2)
check("read_noise", answer)'''),
    md("""
**The same with fitskit:** `fitskit stats practice/Bias/bias_01.fits`. In Python:"""),
    code("""
from fitskit.core import image_stats, load_image
img, hdr, _ = load_image(DATA / "Bias" / "bias_01.fits")
image_stats(img, hdr)"""),
])

LESSONS["04_calibration"] = ("Module 4: Calibration frames", "75 min", [
    md("""
**You will learn:** why raw frames need calibrating, how to build a master bias and a master
flat by median-combining frames, and how to calibrate a science frame.

`calibrated = (science − master bias) ÷ master flat`

- **Bias**: the camera adds a fixed offset to every pixel (about 380 counts here). Average
  many 0-second frames and subtract the result.
- **Flat**: the telescope and camera don't see evenly. Corners are darker (*vignetting*),
  and dust makes rings. Images of an evenly lit sky show this pattern, so divide it out.
- **Dark**: heat makes counts in long exposures. Cooled cameras like this one barely need
  darks, so we skip them."""),
    code(SETUP),
    md("## 1. Master bias by hand"),
    code("""
bias_files = sorted((DATA / "Bias").glob("*.fits"))
stack = np.array([fits.getdata(f).astype(float) for f in bias_files])
master_bias = np.median(stack, axis=0)
print(len(bias_files), "frames; master bias median", np.median(master_bias).round(1),
      "; noise in one frame", stack[0].std().round(2), "-> in the master", master_bias.std().round(2))"""),
    md("""
The master is much smoother than any single frame. That's the point of combining: random
noise shrinks, but the fixed pattern stays, and that pattern is what we want to subtract."""),
    md("## 2. Master flat by hand"),
    code("""
flat_files = sorted((DATA / "Flat").glob("*.fits"))
flats = []
for f in flat_files:
    d = fits.getdata(f).astype(float) - master_bias
    flats.append(d / np.median(d))            # normalise: each flat's median becomes 1
master_flat = np.median(flats, axis=0)
plt.imshow(master_flat, origin="lower", cmap="viridis"); plt.colorbar(label="relative sensitivity")
plt.title("master flat: dark corners = vignetting, a dead column on the right"); plt.show()"""),
    md("## 3. Calibrate a science frame"),
    code("""
raw = fits.getdata(DATA / "Science" / "target_R_01.fits").astype(float)
with np.errstate(divide="ignore", invalid="ignore"):
    cal = (raw - master_bias) / np.where(master_flat > 0.05, master_flat, np.nan)
from astropy.visualization import ZScaleInterval
fig, ax = plt.subplots(1, 2, figsize=(12, 5))
for a, img, t in [(ax[0], raw, "raw"), (ax[1], cal, "calibrated")]:
    lo, hi = ZScaleInterval().get_limits(img[np.isfinite(img)])
    a.imshow(img, origin="lower", cmap="gray", vmin=lo, vmax=hi); a.set_title(t)
plt.show()"""),
    md("## 4. The same with fitskit (and a project log)"),
    code("""
from fitskit.project import Project
from fitskit import pipeline
proj = Project.create("work04")
r_bias, cmd1 = pipeline.run_bias([DATA / "Bias"], project=proj)
r_flat, cmd2 = pipeline.run_flat([DATA / "Flat"], project=proj)
r_cal, cmd3 = pipeline.run_calibrate(DATA / "Science" / "target_R_01.fits", project=proj)
print("Same steps in a terminal:"); print(cmd1); print(cmd2); print(cmd3)
r_flat.numbers"""),
    md("## Exercises"),
    ex('''
# 1. How much darker are the corners? Mean of a 50x50 box in a corner of YOUR master flat,
#    divided by the mean of a 50x50 box in the centre.
ny, nx = master_flat.shape
corner = ...
centre = ...
answer = ...
check("flat_corner_ratio", answer)''', '''
ny, nx = master_flat.shape
corner = np.nanmean(master_flat[5:55, 5:55])
centre = np.nanmean(master_flat[ny // 2 - 25:ny // 2 + 25, nx // 2 - 25:nx // 2 + 25])
answer = corner / centre
check("flat_corner_ratio", answer)'''),
    md("""
2. **Discuss:** compare the sky in the corners of `raw` and `cal`. What would happen to a
   star's measured brightness in a corner if we skipped the flat?

**In the app:** Tools > Calibration wizard does these three steps with before/after views.
`fitskit wizard` asks the same questions in a terminal."""),
])

LESSONS["05_cleaning_and_coordinates"] = ("Module 5: Cleaning and sky coordinates", "60 min", [
    md("""
**You will learn:** to remove cosmic rays, to line frames up (alignment), and what a WCS is:
the map from pixels to sky coordinates that plate solving finds."""),
    code(SETUP),
    code("""
from fitskit.project import Project
from fitskit import pipeline
proj = Project.create("work05")
pipeline.run_bias([DATA / "Bias"], project=proj)
pipeline.run_flat([DATA / "Flat"], project=proj)
cal = [pipeline.run_calibrate(f, project=proj)[0].output for f in sorted((DATA / "Science").glob("*.fits"))]
print(len(cal), "calibrated frames in", proj.output)"""),
    md("""
## 1. Cosmic rays

Particles from space hit the detector and leave sharp, bright dots, much sharper than a star
(a star is blurred by the atmosphere). L.A.Cosmic finds pixels that are too sharp to be
starlight and replaces them."""),
    code("""
result, cmd = pipeline.run_clean(cal[0], project=proj)
print(cmd); print(result.numbers)
before = fits.getdata(cal[0]); after = fits.getdata(result.output)
changed = np.argwhere(np.abs(after - before) > 200)
y, x = changed[0]
fig, ax = plt.subplots(1, 2, figsize=(8, 4))
for a, img, t in [(ax[0], before, "before"), (ax[1], after, "after")]:
    a.imshow(img[y - 10:y + 11, x - 10:x + 11], origin="lower", cmap="gray"); a.set_title(t)
plt.show()"""),
    md("""
## 2. Alignment

The telescope drifted during the night, so the same star sits on different pixels in each
frame. Alignment finds matching triangles of stars and shifts every frame onto the first."""),
    code("""
cleaned = [result.output] + [pipeline.run_clean(c, project=proj)[0].output for c in cal[1:]]
results, cmd = pipeline.run_align(cleaned, project=proj)
print(cmd)
for r in results:
    print(r.output.name, {k: round(v, 2) if isinstance(v, float) else v for k, v in r.numbers.items()})"""),
    ex('''
# How far do the stars drift in x from one frame to the next? (Use the shifts above.
# Careful with the sign: alignment moves each frame BACK by the drift.)
answer = ...
check("drift_x", answer)''', '''
shifts = [r.numbers["shift_x"] for r in results]
answer = -np.mean(np.diff(shifts))
check("drift_x", answer)'''),
    md("""
## 3. Sky coordinates (WCS)

A **WCS** (World Coordinate System) is a set of header keywords (CRPIX, CRVAL, CD…) that
turns a pixel (x, y) into a sky position (RA, Dec). Plate solving finds them by matching the
star pattern with a catalogue. `fitskit solve` does that through astrometry.net. It needs your
own free key and an internet connection, and it sends only star positions, never the image.

The practice stars are made up, so they can't be solved for real. Instead each practice frame
comes with a made-up WCS already in its header (it follows the drift). Look at it:"""),
    code("""
from astropy.wcs import WCS
hdr = fits.getheader(DATA / "Science" / "target_R_01.fits")
print({k: hdr[k] for k in ("CTYPE1", "CTYPE2", "CRPIX1", "CRPIX2", "CRVAL1", "CRVAL2", "CD1_1", "CD2_2")})
w = WCS(hdr)                              # CRPIX (this pixel) points at CRVAL (RA, Dec in degrees);
sky = w.pixel_to_world(256, 250)          # CD says 0.6 arcsec per pixel, east to the left
print("star V is at", sky.to_string("hmsdms"))"""),
    md("""
Aligned frames take the reference frame's WCS, since their pixels now match it."""),
    md("""
**Optional, if you have a key:** set `ASTROMETRY_NET_API_KEY`, then run
`fitskit solve your_frame.fits` on a real frame (the Hanle NGC 7469 frame works).

**In the app:** Tools > Clean cosmic rays shows the frame before and after, Tools > Align
frames opens the result blinking, and Tools > Plate solve solves the open frame."""),
])

LESSONS["06_measuring_light"] = ("Module 6: Measuring light", "60 min", [
    md("""
**You will learn:** aperture photometry. Add up a star's light inside a circle, subtract
the sky measured in a ring around it, and turn the result into a magnitude with an error bar.
Then you'll make a light curve of a variable star."""),
    code(SETUP),
    code("""
from fitskit.project import Project
from fitskit import pipeline
proj = Project.create("work06")
pipeline.run_bias([DATA / "Bias"], project=proj)
pipeline.run_flat([DATA / "Flat"], project=proj)
frames = [pipeline.run_calibrate(f, project=proj)[0].output for f in sorted((DATA / "Science").glob("*.fits"))]
frame = frames[0]
img = fits.getdata(frame)"""),
    md("## 1. By hand, with photutils"),
    code("""
from photutils.aperture import CircularAperture, CircularAnnulus, aperture_photometry
xy = (256, 250)                                   # star V in frame 1
aperture = CircularAperture(xy, r=6)
annulus = CircularAnnulus(xy, r_in=10, r_out=16)
sky_per_pixel = np.median(annulus.to_mask().get_values(img))
total = aperture_photometry(img, aperture)["aperture_sum"][0]
flux = total - sky_per_pixel * aperture.area
exptime = fits.getheader(frame)["EXPTIME"]
mag = -2.5 * np.log10(flux / exptime)
print(f"sky {sky_per_pixel:.1f}/px, star counts {flux:.0f}, instrumental magnitude {mag:.3f}")"""),
    md("""
**Instrumental magnitude** = −2.5 log₁₀(counts per second). Smaller means brighter, and
5 magnitudes is a factor of 100. It depends on the telescope and the sky, so on its own it
isn't the star's catalogue magnitude. The *difference* between two stars in the same frame
is reliable, though: that is **differential photometry**."""),
    md("## 2. With fitskit (re-centring, width, errors and flags)"),
    code("""
from fitskit.core.phot import measure
for m in measure(frame, [(256, 250), (180, 320), (400, 400)]):
    print(f"star {m.star}: mag {m.mag:.3f} ± {m.mag_err:.3f}, SNR {m.snr:.0f}, FWHM {m.fwhm:.1f}px  {m.flag}")"""),
    md("""
Star 3 is the saturated star S: fitskit flags it, so don't use it.

## 3. A light curve

The telescope drifted 1.5 px right and 1 px down per frame. fitskit re-centres on each star,
so starting from roughly the right place is enough."""),
    code("""
rows = []
for i, f in enumerate(frames):
    v, c1, c2 = measure(f, [(256 + 1.5 * i, 250 - i), (180 + 1.5 * i, 320 - i), (340 + 1.5 * i, 190 - i)])
    rows.append((v.mjd, v.mag - c1.mag, c2.mag - c1.mag, np.hypot(v.mag_err, c1.mag_err)))
mjd, v_c1, c2_c1, err = map(np.array, zip(*rows))
plt.errorbar((mjd - mjd[0]) * 24 * 60, v_c1, yerr=err, fmt="o-", label="V − C1")
plt.errorbar((mjd - mjd[0]) * 24 * 60, c2_c1 - c2_c1.mean() + v_c1.mean(), fmt="s--", label="C2 − C1 (shifted)")
plt.gca().invert_yaxis(); plt.xlabel("minutes"); plt.ylabel("magnitude difference"); plt.legend(); plt.show()"""),
    md("## Exercises"),
    ex('''
# 1. By how many magnitudes does V change (max minus min of V − C1)?
answer = ...
check("v_amplitude", answer)''', '''
answer = v_c1.max() - v_c1.min()
check("v_amplitude", answer)'''),
    ex('''
# 2. Is the comparison star steady? The standard deviation of C2 − C1.
answer = ...
check("c2_scatter", answer)''', '''
answer = np.std(c2_c1)
check("c2_scatter", answer)'''),
    md("""
3. **Discuss:** what limits the accuracy? Think about photon noise (SNR), read noise, the sky,
   the flat, saturation and the size of the aperture. Try radius 3 and radius 12 in
   `measure(..., radius=...)` and watch the error bars.

**In the app:** the Photometry panel. Turn on *Add stars*, click V and C1, then choose
*More ▾ > Measure several frames…* to get the table and the light curve. In a terminal:
`fitskit phot work06/output/*_cal.fits --xy "256,250" --xy "180,320"`.

## 4. Real magnitudes

To turn instrumental magnitudes into catalogue ones you need stars whose magnitudes are
known. For a real field they come from a catalogue such as APASS. `practice/references.csv`
plays the catalogue here. The **zero point** is the offset between the two:
real mag = instrumental mag + zero point. Measure every star with the **same aperture**, so
they all lose the same share of their light."""),
    code("""
from fitskit.core.zeropoint import read_references, zero_point
refs = read_references(DATA / "references.csv")
print(len(refs), "reference stars, for example", refs[0])
ms = measure(frame, sky_positions=[(r.ra, r.dec) for r in refs], radius=6)
good = [(r, m) for r, m in zip(refs, ms) if m.mag is not None and not m.flag]
known = np.array([r.mag for r, m in good]); inst = np.array([m.mag for r, m in good])
zp, zp_err, used = zero_point(known, inst, [r.mag_err for r, m in good], [m.mag_err for r, m in good])
print(f"zero point {zp:.3f} ± {zp_err:.3f} from {used.sum()} of {len(good)} stars")
plt.errorbar(known, known - inst, yerr=[m.mag_err for r, m in good], fmt="o")
plt.axhline(zp, color="k"); plt.xlabel("catalogue mag"); plt.ylabel("catalogue − instrumental"); plt.show()"""),
    md("""
Faint stars scatter more: their error bars are bigger, so they count for less."""),
    ex('''
# 4. Star V's real R magnitude in frame 1: its instrumental magnitude (radius 6, like the
#    reference stars) plus the zero point.
answer = ...
check("v_real_mag", answer)''', '''
v = measure(frame, [(256, 250)], radius=6)[0]
answer = v.mag + zp
check("v_real_mag", answer)'''),
    md("""
**In the app:** click your stars in the Photometry panel and press *Real magnitudes…*, then
choose `references.csv` (or the APASS catalogue for a solved real frame). In a terminal:
`fitskit calmag work06/output/*_cal.fits --ref practice/references.csv --xy "256,250"`.

**Wrap-up:** real data lives in archives such as MAST (Hubble, TESS, JWST), ESO and HEASARC.
All of it is FITS, and everything you did today works on it."""),
])


def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "solutions").mkdir(parents=True)
    for name, (title, time, cells) in LESSONS.items():
        for version in ("learner", "solution"):
            nb = new_notebook()
            nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
            head = f"# {title}\n\n*About {time}. Run each cell with Shift+Enter, from the top.*"
            if version == "solution":
                head += "\n\n**Solutions version** (for instructors)."
            nb.cells.append(new_markdown_cell(head))
            for c in cells:
                if c[0] == "md":
                    nb.cells.append(new_markdown_cell(c[1]))
                elif c[0] == "code":
                    nb.cells.append(new_code_cell(c[1]))
                else:
                    nb.cells.append(new_code_cell(c[1] if version == "learner" else c[2]))
            target = OUT / (f"{name}.ipynb" if version == "learner" else f"solutions/{name}_solutions.ipynb")
            nbformat.write(nb, target)
    for f in SRC.glob("*"):
        if f.is_file():
            shutil.copyfile(f, OUT / f.name)
    print("wrote", len(list(OUT.rglob("*"))), "files to", OUT)


if __name__ == "__main__":
    build()
