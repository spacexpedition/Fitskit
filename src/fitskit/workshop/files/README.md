# fitskit workshop: working with FITS images

Six modules of about an hour each: one full day, or three evenings of two modules.
Each module teaches one idea and ends with exercises that check themselves (✅ / ❌).

| # | Notebook | Idea | Exercise |
|---|---|---|---|
| 1 | `01_meet_a_fits_file` | HDUs, header cards, BITPIX, why FITS exists | Find object, filter, exposure and end time |
| 2 | `02_seeing_the_data` | Counts vs pictures, histogram, zscale, asinh/log | Saturation level, sky level, export a PNG |
| 3 | `03_fits_in_python` | Images as NumPy arrays, mean vs median | Bias level and read noise |
| 4 | `04_calibration` | Bias and flat, master frames, (science − bias) ÷ flat | How dark are the corners? (75 min) |
| 5 | `05_cleaning_and_coordinates` | Cosmic rays, alignment, WCS and plate solving | Measure the telescope's drift |
| 6 | `06_measuring_light` | Aperture photometry, magnitudes, errors, light curves | Amplitude of a variable star |

Wrap up with 15 minutes on where real FITS data lives (MAST, ESO, HEASARC) and on the
fitskit window app (`fitskit gui --tutorial`).

## Before the day

1. Learners install fitskit, using the Windows installer or `pip install fitskit jupyterlab`,
   then run `fitskit selftest`. Send this a week ahead, so install problems surface early.
2. Each learner runs `fitskit workshop my_workshop`, which copies the notebooks and makes the practice data.
3. Open them with `jupyter lab` in that folder.

The practice data is made up (`fitskit sample`), so it can be shared freely, and the exercises
know the right answers. To use your own frames instead, set `WORKSHOP_DATA` to a folder
with the same layout (`Bias/`, `Flat/`, `Science/`). Only share the Hanle frames once you
have written permission.

## Instructor checklist

- [ ] Run all six notebooks from the top on a clean Windows laptop. `solutions/` has the answers:
      `fitskit workshop my_workshop --solutions`.
- [ ] Print `cheatsheet.md`, one page per learner.
- [ ] Show the slides for modules 1 and 4 (`slides_module1.md`, `slides_module4.md`): open them
      in VS Code with the Marp extension, or just read them as notes. They use the fitskit look
      from `fitskit.css`: in VS Code add it under the setting `markdown.marp.themes`, or export with
      `npx @marp-team/marp-cli --theme-set fitskit.css slides_module1.md --pdf`.
- [ ] Plate solving (module 5) is optional. It needs internet and a free astrometry.net key.
- [ ] Every notebook starts from the original practice data, so a stuck learner can skip ahead.
