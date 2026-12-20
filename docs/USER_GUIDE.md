# fitskit user guide

fitskit looks at, calibrates and measures astronomy images in FITS format. Everything
can be done two ways, and both give the same results:

- the **window app**: `fitskit gui`, or the "fitskit" Start-menu shortcut;
- the **command line**: `fitskit COMMAND`. `fitskit --help` lists the commands, and
  `fitskit COMMAND --help` explains one, with an example.

Every click in the window app shows the matching command at the bottom of the window (click it
to see them all, or use Edit > Copy last command), so you can learn the commands as you go.

## 1. Install

**Option A: the Windows installer.** Unzip `fitskit-windows.zip`, then right-click
`install.ps1` and choose *Run with PowerShell*. This adds two Start-menu shortcuts:

- **fitskit**: the window app;
- **fitskit terminal**: a terminal where the `fitskit` command works.

Nothing else is needed, Python included.

**Option B: with Python 3.10 or newer.**

```powershell
py -m venv fitskit-env
fitskit-env\Scripts\Activate.ps1
pip install fitskit            # or, from a downloaded wheel: pip install fitskit-0.4.0-py3-none-any.whl
```

Then check that everything works. This takes about 30 seconds and needs no internet:

```powershell
fitskit selftest
```

## 2. First steps with practice data

```powershell
fitskit sample practice        # a made-up night: bias, flats, 6 frames of a variable star
fitskit gui --tutorial         # 9 short lessons in the window app, using that data
```

`practice\README.txt` lists what to look for, with the right answers. The practice
data is invented, so it is safe to share at a workshop. If your organiser has put real
frames online as a zip file, use `fitskit sample real --url https://...` instead.

## 3. Looking at files

| Task | Command | In the window app |
|---|---|---|
| What's inside a file | `fitskit info file.fits` | File > Open |
| Read or search the header | `fitskit header file.fits --find EXP` | Header panel, search box |
| What a keyword means | `fitskit explain EXPTIME` | Click the keyword |
| Pixel statistics | `fitskit stats file.fits` | Status bar, Histogram panel |
| Save a picture | `fitskit preview file.fits -o file.png` | File > Export image as PNG |
| Compare two frames | `fitskit gui a.fits b.fits --blink` | Compare with…, then Side by side or Blink |

**Scale** chooses which pixel values are shown: `zscale` works for most images.
**Stretch** brightens faint parts: try `asinh` or `log` to see faint stars and nebulae.

## 4. Calibration

Raw frames carry the camera's own pattern. Calibration removes it:

1. **Master bias**: the camera's zero level, averaged from many 0-second frames.
2. **Master flat**: how sensitive each pixel is, from frames of an evenly lit screen or the twilight sky.
3. **Calibrate**: (science − bias) ÷ flat.

```powershell
fitskit bias Bias -p night
fitskit flat Flat -p night
fitskit calibrate Science -p night
```

In the window app, use Tools > Calibration wizard. For questions in the terminal instead, use `fitskit wizard`.

`-p night` puts everything in a **project folder**:

- `night\output\` holds every file fitskit makes;
- `night\log.json` records every step and the command that repeats it.

The window app and the command line can work on the same project.

## 5. Measuring

```powershell
fitskit clean night\output\*_cal.fits -p night        # remove cosmic rays and hot pixels
fitskit align night\output\*_clean.fits -p night      # line the frames up on the same stars
fitskit phot night\output\*_aligned.fits --xy "256,250" --xy "180,320" -p night
fitskit solve night\output\target_R_01_cal_clean.fits -p night   # sky coordinates (needs a free key)
```

- `phot` writes `photometry.csv`, with one row per star per frame. Several frames give a light curve.
- Magnitudes are *instrumental*: compare a star with a steady comparison star in the same frame, or turn them into real magnitudes (below).
- Read the `flag` column: "saturated" means the star is too bright to measure, and "no clear star" means nothing is there.
- In the window app, the Photometry panel works like this: open it with Tools > Photometry (Ctrl+M), turn on *Add stars*, click the stars, then press *Measure*. Less common actions (several frames, real magnitudes, aperture radius, save CSV) are under *More*. The table and the light curve appear in the panel.
- **Plate solving** sends only a list of star positions to astrometry.net, never the image. You need your own free key from <https://nova.astrometry.net> (on the API page). Set it once with `setx ASTROMETRY_NET_API_KEY yourkey`, then open a new terminal.

### Real magnitudes

```powershell
fitskit calmag night\output\*_aligned.fits --ref references.csv --xy "256,250" -p night
fitskit calmag my_night\output\data_cal_clean_wcs.fits --catalog --band R --xy "999.6,1104.3" -p my_night
```

- `calmag` compares your stars with stars of known brightness in the same frames. The offset is the **zero point**: real magnitude = instrumental magnitude + zero point. Each frame gets its own zero point, with an error bar from how well the reference stars agree.
- `--ref` takes your own CSV with columns `name, ra, dec, mag` (or `name, x, y, mag`) and optionally `mag_err`. The practice data comes with `references.csv`.
- `--catalog` looks the stars up in the APASS catalogue online. The frame needs sky coordinates (`fitskit solve` first). Only the field's centre and size are sent. The band comes from the FILTER keyword, or give `--band` (B, V, R, I, g, r or i; R and I are converted from APASS r and i). The stars it used are saved next to the CSV, so you can check or edit them and reuse them with `--ref`.
- Every star in a frame is measured with the same aperture, so references and targets lose the same share of their light.
- Reference stars that disagree with the others are left out, and the CSV's `used` column says why (variable, blended, saturated...).
- Not corrected yet: colour differences between stars and extinction differences across the field. Reference stars of similar colour near your target keep these small.
- In the window app: click your stars in the Photometry panel, then press *Real magnitudes…*.

## 6. Whole pipelines

```powershell
fitskit replay night\log.json --save pipeline.yaml    # write tonight's steps to a file
fitskit run pipeline.yaml                             # run them all again
fitskit replay night\log.json --science newnight\*.fits -p newnight   # same steps, new frames
```

The window app does the same with File > Export session as pipeline.yaml.
`pipeline.yaml` is a short text file that you can edit: paths, which steps to run, and which stars to measure.

## 7. The AI helper (optional, off by default, free)

The AI helper explains keywords, results and error messages in plain words. It sends
only text, never pixels, and it can be wrong. There are two free options:

- **Ollama** runs on your own computer and needs about 8 GB of memory. Install it from
  <https://ollama.com>, run `ollama pull llama3.2`, then `fitskit ai use ollama`.
- **Gemini** uses your own free key from <https://aistudio.google.com>. Set it with
  `setx GEMINI_API_KEY yourkey`, then run `fitskit ai use gemini`.

Then try `fitskit ai test`, `fitskit explain EXPTIME --ai`, `fitskit stats file.fits --explain`
or `fitskit explain --last-error`. In the window app, use Edit > AI helper settings, the
Results panel, and the Explain buttons. `fitskit ai use off` turns it off again.
fitskit never saves your keys.

## 8. When something goes wrong

- Every error ends with a tip. `fitskit explain --last-error` explains it, using the AI helper if it is on.
- Run `fitskit selftest` to check the installation. Set `FITSKIT_DEBUG=1` to see details of a failure.
- "no such file or folder": check the path. Put quotes around paths that contain spaces.
- If the window app does not start, the command line still works. Use `fitskit gui --classic` for the simple viewer.
