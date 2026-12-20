# fitskit

Look at, calibrate and measure FITS images, from a window app (GUI) or the
command line (CUI). Both use the same core code, so they always agree.

What it does: open and compare FITS images; read headers in plain words; calibrate (master bias,
master flat); remove cosmic rays; plate solve; align frames; measure stars (aperture photometry,
light curves) and turn them into real magnitudes; repeat whole nights from a recipe file. It comes
with practice data, a step-by-step tutorial, a self-test, workshop notebooks and an optional AI
"Explain" helper. Using fitskit needs a free fitskit account (Create account on first start).
See [roadmap.md](roadmap.md) for what is built, and the user manual for how to use it.

## Download (Windows)

Get `fitskit-setup-VERSION.exe` from the [Releases](../../releases) page and run it. It installs two
apps from one file, no Python or admin rights needed:

- **fitskit**: the window app (open, look, calibrate, measure);
- **fitskit terminal**: a command window where every `fitskit` command works;

plus the tutorial and the user manual (every menu item and command in plain words) in the Start menu.
Uninstall from Windows Settings > Apps. Code signing: see [CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md).

## Quick start

```powershell
fitskit signup               # create your account (or use the window app's Create account tab)
fitskit sample practice      # made-up practice data
fitskit gui --tutorial       # step-by-step lessons in the window app
fitskit selftest             # check the installation (about 30 s)
```

## Install from source (Windows, PowerShell)

For development:

```powershell
cd D:\FIST\fitskit
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .[dev]
```

Running from source needs the account settings: put `{"firebase_api_key": "..."}` in
`src\fitskit\auth_config.json` (see "Accounts" in RELEASING.md); it is never committed.

## Commands so far

```powershell
fitskit info ..\pranav\Filter\Data\data.fits              # HDUs + key header values with meanings
fitskit header ..\pranav\Filter\Data\data.fits --find EXP # search the header
fitskit stats ..\pranav\Filter\Data\data.fits             # min/max/mean/median/std, saturation
fitskit preview ..\pranav\Filter\Data\data.fits -o data.png
fitskit explain BITPIX                                    # offline keyword glossary
fitskit preview data.fits --scale 99.5% --stretch asinh --cmap magma -o data.png
fitskit gui ..\pranav\Filter\Data\data.fits             # open the viewer
fitskit gui data.fits flat.fits --blink                   # flick between two frames
fitskit --help
```

## Calibration (Phase 2)

```powershell
cd D:\FIST\fitskit
fitskit bias ..\pranav\Filter\Bias -p my_night       # master bias -> my_night\output\master_bias.fits
fitskit flat ..\pranav\Filter\Flat -p my_night       # master flat (uses the project's master bias)
fitskit calibrate ..\pranav\Filter\Data -p my_night  # -> my_night\output\data_cal.fits
fitskit wizard                                       # the same three steps, question by question
fitskit gui --wizard                                 # the same three steps in the window app
```

Folders and wildcards both work (fitskit expands `*.fits` itself, so PowerShell is fine).
A project folder holds `raw\`, `output\` and `log.json`; every step is recorded there
with the command that reproduces it, whichever interface ran it.

`teaching\PHOTOMETRY_fixed.py` is the workshop copy of `pranav\PHOTOMETRY.py` with its bugs fixed (see `teaching\README.md`).

## Measuring (Phase 3)

```powershell
fitskit clean my_night\output\data_cal.fits -p my_night          # cosmic rays -> data_cal_clean.fits
fitskit solve my_night\output\data_cal_clean.fits -p my_night    # sky coordinates (needs your key, below)
fitskit align my_night\output\*_clean.fits -p my_night           # line frames up -> *_aligned.fits
fitskit phot my_night\output\data_cal_clean.fits --xy "999.6,1104.3" -p my_night   # -> photometry.csv
fitskit phot frames\*.fits --radec "345.815,8.874" -p my_night    # by sky position (solved frames)
fitskit calmag frames\*_aligned.fits --ref stars.csv --xy "999.6,1104.3" -p my_night   # real magnitudes
fitskit calmag my_night\output\data_cal_clean_wcs.fits --catalog --band R --xy "999.6,1104.3"  # APASS online
fitskit replay my_night\log.json --save pipeline.yaml             # the session as a pipeline file
fitskit run pipeline.yaml                                         # bias -> flat -> calibrate -> clean -> phot
fitskit replay my_night\log.json --science other_night\*.fits    # same steps on new frames
```

`--xy` and `--radec` can be repeated for more stars; many frames give a light curve.
`phot` magnitudes are instrumental (-2.5 log10 counts per second): compare stars with each other.
`calmag` turns them into real magnitudes with a zero point from stars of known brightness
(your own CSV, or the APASS catalogue for a solved frame; only the field's centre and size are sent).

Plate solving sends only a list of star positions (never the image) to astrometry.net.
It needs your own free key from https://nova.astrometry.net (API page):
`setx ASTROMETRY_NET_API_KEY yourkey`, then open a new terminal. fitskit never saves it.

### The AI "Explain" helper (optional, off by default, free)

```powershell
fitskit ai use ollama            # free, runs on this computer: install https://ollama.com, then: ollama pull llama3.2
fitskit ai use gemini            # or your own free Gemini key: setx GEMINI_API_KEY yourkey
fitskit ai test
fitskit explain EXPTIME --ai     # glossary + AI
fitskit stats data.fits --explain
fitskit explain --last-error     # what went wrong with the last command, and what to try
fitskit ai use off
```

Only text is sent (header keywords, numbers, error messages), never pixels. Keys are read
from environment variables and never written to settings, logs or projects. Without the AI
the glossary still answers, so a workshop never depends on it.

## The window app (`fitskit gui`)

`fitskit gui` opens the Qt (PySide6) app in the fitskit star theme (dark, or light with
View > Light theme / Ctrl+Shift+L; the choice is remembered). It is kept quiet on purpose:

- **One toolbar**: Open, Display settings, Zoom to fit / Zoom / Pan, the Single / Side by side / Blink
  switches (only while comparing two files), and the Calibration wizard.
- **Popups for settings**: View > Display settings (Ctrl+D) holds scale, stretch, colours, min/max,
  extension, plane and blink speed. The Photometry panel's More menu holds the less common actions.
- **One sidebar** (Header, Histogram, Project tabs) that appears with the first file. Photometry,
  Results and Commands open when you need them (View > Panels; View > Reset layout puts them back).
- **Status bar**: the open file (hover for its statistics), a saturation warning, the pixel under the
  mouse, background jobs with a progress bar, the last terminal command (click it for all of them) and the
  theme switch.
- **Menus**: File (open, recent files, compare, project, export), Edit (copy commands, find keyword, AI
  helper settings), View (display, zoom, compare, panels, theme), Tools (calibration wizard, clean cosmic
  rays, plate solve, align, photometry, real magnitudes), Help (tutorial, keyboard shortcuts, about).
- Every action still has a matching `fitskit` command. The AI controls only appear once the optional AI
  helper is turned on.

`fitskit gui --classic` still opens the Phase 1 Tkinter viewer.

![window app, dark](docs/screenshots/gui_2_image_dark.png)
![window app, light](docs/screenshots/gui_4_photometry_light.png)

## The classic viewer (`fitskit gui --classic`)

- Header tab: every keyword with its plain-English meaning; click one for the full explanation. Search box filters.
- Histogram tab: pixel values, with the on-screen display range shaded.
- Scale / Stretch / Colours / Min / Max, the same options as `fitskit preview`.
- Compare with...: a second file side by side (zoom is linked) or blinking.
- Drag one FITS file onto the window to open it, or two to compare them.
- Show command panel: every click prints the matching `fitskit` command, ready to copy.

![viewer](docs/screenshots/1_single.png)

## Layout

```
src/fitskit/
  core/      pure functions (load, header lookup, stats, preview); no printing, no windows
  explain/   keyword glossary + the optional AI helper (ai.py: Ollama / Gemini, text only)
  cli.py     the fitskit command (Typer + Rich)
  core/calibrate.py  master bias, master flat, calibrate (with progress callbacks)
  project.py   project folder + log.json
  pipeline.py  runs a step and logs it (shared by CLI, wizard and GUI)
  core/clean.py, solve.py, align.py, phot.py   cosmic rays, plate solving, alignment, photometry
  core/zeropoint.py  real magnitudes: reference stars (CSV or APASS), zero point, fitskit calmag
  runner.py    fitskit run pipeline.yaml / fitskit replay log.json
  sample.py    fitskit sample (made-up practice night with known answers)
  selftest.py  fitskit selftest (end-to-end check, also the per-release smoke test)
  wizard.py    fitskit wizard (questionary)
  commands.py  builds the command shown for each GUI action
  qt/        the window app (PySide6): main window, calibration wizard, photometry + results panels, worker
  gui/       shared drawing code + the classic Tkinter viewer
  qt/tutorial.py  Help > Tutorial lessons
packaging/   PyInstaller recipe, Windows build script, install.ps1 / uninstall.ps1 (see RELEASING.md)
docs/        USER_GUIDE.md, screenshots
tests/       pytest; uses ../pranav/Filter sample frames when present
```

Run the tests with `pytest`. On a Linux machine with no screen, run `xvfb-run -a pytest` so the Tk tests run too (Qt tests run off-screen anyway). `pytest -m "not slow"` skips the full-size Hanle runs. Set `FITSKIT_SAMPLE_DATA` if the sample frames are
somewhere other than `..\pranav\Filter`.
