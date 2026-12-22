# fitskit roadmap

One package, `fitskit`, with a shared core used by a command line (CUI) and a
window app (GUI). Four phases, about 14 weeks part-time. In each phase the CUI
is built first, then the GUI wraps the same core calls.

This file is updated after every task.

Status key: ✅ built · 🔨 in progress · ⬜ remaining

Last updated: 2026-12-22 (Clean-up of unused code merged; the Windows build passes with it. Before that: Accounts (sign up / sign in, email + password) done for both apps; the installer is rebuilt with them. Windows installer done: D:\FIST\windows installer\fitskit-setup-0.6.0.exe installs the window app, the terminal app and the user manual. Hands-on Windows check done, two crashes found and fixed; 113 tests pass on Windows. Before that: Window app decluttered on your feedback: one toolbar, popups for settings, status bar, star theme in Dark and Light; 111 tests pass on Linux. Windows check done. Left for you: usability sessions 2.9/3.9, workshop dry run 5.6, PyPI upload, 6.8 a real-sky check.)

---

## Phase 1: Look at FITS (weeks 1–3) ✅

Done when: workshop modules 1–3 can be taught with either interface.

| # | Task | Status | Comment |
|---|------|--------|---------|
| 1.1 | Package skeleton | ✅ | `pip install -e .` gives the `fitskit` command. src layout: `core/`, `explain/`, `cli.py`, `gui/`. pytest tests use tiny test files plus the real Hanle frames. |
| 1.2 | `fitskit info`, `header --find`, `stats` | ✅ | Coloured Rich tables. `stats` reports saturation, has `--saturation`, and warns when many pixels pile up at the maximum (data.fits saturates near 16383, not 65535). |
| 1.3 | Keyword glossary + `fitskit explain KEYWORD` | ✅ | About 90 keywords plus numbered families (NAXISn, CDi_j, SIP). Falls back to the file's own comment. No AI, works offline. |
| 1.4 | `fitskit preview data.fits -o data.png` | ✅ | zscale PNG, origin at the bottom left like DS9, block-averaged to at most 1200 px. |
| 1.5 | Viewer moves into `fitskit.gui`, `fitskit gui` opens it | ✅ | `src/fitskit/gui/viewer.py`, rebuilt from `pranav/fits_viewer.py` (original untouched). All reading, scaling and stats go through `fitskit.core`, so the window and the commands draw images the same way. `fitskit gui [A] [B] [--compare/--blink]`. |
| 1.6 | Viewer: keyword meanings + histogram panel | ✅ | Header tab is a table of Keyword / Value / Meaning with search; clicking a keyword shows the full explanation. Histogram tab (log scale) shades the range shown on screen and explains how to read it. Status bar warns about saturated pixels. |
| 1.7 | Viewer: drag-and-drop, side-by-side compare, blink | ✅ | Drop one file to open it, two to compare (tkinterdnd2). Side by side has linked zoom and shows both pixel values under the cursor; blink speed is adjustable. Histogram overlays both images. |
| 1.8 | Viewer: "Show command" panel | ✅ | Prints `fitskit info/stats/header --find/explain/preview/gui` for each action, with Copy last / Copy all / Clear. Repeated display tweaks update one line instead of flooding the panel. Tests run every printed command through the CLI to prove they work. `fitskit preview` gained `--scale --stretch --cmap --min --max --plane` to match the viewer, and File > Export PNG writes exactly what `fitskit preview` would. |
| 1.9 | `fitskit preview --open` launches the GUI | ✅ | Clear error if Python was installed without Tkinter. |
| 1.10 | Windows install check, tag v0.1 | ✅ | On Anmol's laptop (Windows, Python 3.13): install clean, every command and the GUI run, 26 tests passed in 10 of 10 runs. That check found three test bugs, now fixed (Windows backslashes in copied commands, a search timer race, Tk failing to load under pytest's default capture). Version set to 0.1.0. Not yet tried by hand: dropping a file onto the window. |

## Phase 2: Core + calibration (weeks 4–8) 🔨

Done when: a learner calibrates the Hanle frame in under 5 minutes in either interface without help.

| # | Task | Status | Comment |
|---|------|--------|---------|
| 2.1 | Fixed teaching copy of PHOTOMETRY.py, split into `fitskit.core` | ✅ | Calibration moved into `core/calibrate.py` (no ccdproc needed). `teaching/PHOTOMETRY_fixed.py` keeps the original's functions with 9 marked fixes: cosmic-ray step now calibrates first, TIME-OBS/UT, *_wcs.fits written and read, one folder layout, pixel-coords crash, API key from ASTROMETRY_NET_API_KEY (old key not copied), photutils 3 imports, outputs in teaching/output/, RA/Dec as numbers. It also fixes read noise (10 ADU measured, not 7.5) and masks the 8 dead edge columns. Ran on Hanle data: star at (999.6, 1104.3) gives instrumental mag −8.71 ± 0.015. Plate solving untested (needs your key). |
| 2.2 | Progress callback for long steps | ✅ | Every long core function takes `progress(done, total, message)`; the CLI shows a Rich bar. |
| 2.3 | Project folder + `log.json` (`fitskit.project`) | ✅ | `fitskit.project`: folder with raw/, output/, log.json. Each step records inputs, output, settings, results, warnings, seconds, source (cli/wizard/gui) and the command that reproduces it. Paths stored relative to the project. Tests re-run every logged command. |
| 2.4 | `fitskit bias`, `fitskit flat` | ✅ | Accept folders, wildcards (expanded by fitskit, since PowerShell doesn't) or files. Bias: sigma-clipped average. Flat: bias-subtracted, scaled to equal level, median, normalised to 1. Hanle result: master bias median 374.8, read noise ~10 counts; flats R, corners 69% of centre (vignetting). Checks frame sizes, filters, exposure, saturation. |
| 2.5 | `fitskit calibrate` | ✅ | (science − bias) / flat, float32 output with HISTORY and FKBIAS/FKFLAT keywords; defaults to the project's latest masters; warns on filter mismatch. Hanle: sky 440 → 65 counts; 16,384 edge pixels with no flat signal become NaN. |
| 2.6 | `fitskit wizard` (bias → flat → calibrate) | ✅ | questionary prompts with folder guesses, file counts, retry on mistakes, reuse of existing masters, and the equivalent commands at the end. Tested with scripted answers. |
| 2.7 | Qt (PySide6) app shell | ✅ | `fitskit gui` now opens a PySide6 app: the image in the middle, movable/closable panels for Header (meanings + search), Histogram, Project (log.json steps; double-click opens an output) and Show command. Compare/blink, drag-and-drop (native Qt), export PNG, cursor readout, saturation warning all carried over; drawing code shared with the Tk viewer (`gui/render.py`). `fitskit gui --classic` keeps the Phase 1 Tk viewer. |
| 2.8 | Qt wizard: Bias → Flat → Calibrate with before/after views | ✅ | Tools > Calibration wizard (or `fitskit gui --wizard`): Project → Bias → Flat (skippable) → Calibrate → Done. Steps run in a background thread with a progress bar; each shows a results table with meanings, warnings, a linked-zoom before/after view and its terminal command, and writes the same log.json as the CLI (source "gui"). Offers existing masters on re-runs; Done page opens raw vs calibrated in the viewer. |
| 2.9 | Usability session 1 | ⬜ | Needs you: 3–5 people new to FITS, half on `fitskit wizard`, half on `fitskit gui --wizard`, each calibrating the Hanle frame. Target: under 5 minutes without help. Note where they get stuck. |

## Phase 3: Solve, measure, AI (weeks 9–12) ✅ (except 3.9, needs you)

Done when: workshop modules 4–6 can be taught entirely in either interface.

| # | Task | Status | Comment |
|---|------|--------|---------|
| 3.1 | `fitskit clean` (cosmic rays) | ✅ | core/clean.py (astroscrappy L.A.Cosmic; read noise from the project's bias step, else header RDNOISE, else 10 ADU; dead NaN columns masked). Hanle frame: 60k pixels (1.4%) in ~3 s. Test: 80%+ of injected cosmic rays removed, stars kept. |
| 3.2 | `fitskit solve` (plate solving) | ✅ | core/solve.py: finds stars, sends only their positions (never pixels) to astrometry.net via astroquery; writes NAME_wcs.fits. Key only from ASTROMETRY_NET_API_KEY; clear message when missing. Tested with a fake solver (no live solve yet: needs your key). |
| 3.3 | `fitskit align` | ✅ | core/align.py (astroalign): shift + rotation onto a reference, writes NAME_aligned.fits, drops stale WCS with a warning. Test recovers known shifts within 0.2 px. |
| 3.4 | `fitskit phot --ra .. --dec ..` | ✅ | core/phot.py: re-centre, FWHM, aperture (default 2xFWHM) + sky annulus, honest errors, flags (saturated / no clear star / near edge). --xy "x,y" or --radec "ra,dec" (repeatable) -> photometry.csv. Hanle star (999.6, 1104.3): mag -8.73, SNR 347, FWHM 4.7 px. Test: flux within 5%. |
| 3.5 | `fitskit run pipeline.yaml` + `fitskit replay output/log.json` | ✅ | runner.py: fitskit run pipeline.yaml (bias->flat->calibrate->clean->solve->align->phot); fitskit replay log.json [--science ..] [-p ..] [--save pipeline.yaml]. Hanle run: 5 steps in 9 s. Test: run, log->yaml round trip, replay on one frame, every logged command re-runs. |
| 3.6 | GUI: cosmic rays, solving, click-to-place apertures, photometry table, light curve | ✅ | Qt: Tools > Clean cosmic rays (before/after side by side), Plate solve (key help dialog when no key), Align frames (opens blinking). Photometry panel: click-to-add stars that snap to the centre, aperture + sky rings drawn, table (x, y, RA, Dec, mag, error, FWHM, SNR, flag), remove/clear, measure several frames, light curve, Save CSV. Each logs its fitskit command. All jobs run in a background thread. |
| 3.7 | GUI: export session as `pipeline.yaml` | ✅ | File > Export session as pipeline.yaml (same as fitskit replay log.json --save). Test: exported file loads and keeps the steps. |
| 3.8 | AI "Explain" helper (`--explain`, `explain --last-error`, GUI Explain buttons) | ✅ | CLI: explain KEY --ai, explain --last-error, --explain on every step, fitskit ai status|use|test. GUI: Results panel (numbers explained offline, 'Explain last step with AI', 'Ask about this image'), Explain button in the Header panel and on error boxes, Tools > AI helper settings. Off by default; Ollama or your own GEMINI_API_KEY; text only (tested); keys never saved; runs in a background thread. |
| 3.9 | Usability session 2 | ⬜ | Needs you: a learner runs clean -> phot -> light curve in the window app while you watch; note where they get stuck. |

## Phase 4: Ship it (weeks 13–14) ✅

Done when: both interfaces install and run on a fresh Windows laptop.

| # | Task | Status | Comment |
|---|------|--------|---------|
| 4.1 | `pip install fitskit` release | ✅ | pyproject metadata + fitskit-gui entry point; python -m build makes fitskit-0.4.0 wheel + sdist, twine check passes, selftest passes in a fresh venv. Name 'fitskit' is free on PyPI. Not uploaded: publishing needs your PyPI account and can't be undone (steps in RELEASING.md). |
| 4.2 | Full `--help` text and docs | ✅ | Every command's --help has a one-line summary, option help and an Example line; fitskit --help groups commands (Look at files, Calibrate, Measure, Whole pipelines, Help and setup) with examples. docs/USER_GUIDE.md for learners (install, practice data, each task in both interfaces, AI helper, troubleshooting). Test checks every command has help. |
| 4.3 | PyInstaller Windows installer with Start-menu shortcuts | ✅ | packaging/: PyInstaller spec (fitskit.exe + windowless fitskit-gui.exe, workshop files included), build_windows.ps1 (stops on any failure, checks the built version, self-tests, zips), install.ps1 / uninstall.ps1 (per user, no admin: Start-menu fitskit / fitskit tutorial / fitskit terminal / Uninstall; PATH kept exactly as written). Windows: build 155 s, zip 192 MB (v0.5.0), built exe selftest 11/11, install/uninstall leaves PATH identical. Not yet tried: installing the final 0.5.0 zip, and a clean machine. |
| 4.4 | Sample-data download | ✅ | fitskit sample [FOLDER]: a made-up practice night, offline and safe to share (8 bias, 5 vignetted R flats, 6 science frames: variable star of 0.3 mag, comparison stars, saturated star at 16383, cosmic rays, hot pixels, dead column, drift), plus README.txt with the known answers and a ready pipeline.yaml. --url downloads a workshop zip (unsafe paths refused). Pipeline on it recovers the light curve within 0.015 mag. |
| 4.5 | GUI tutorial mode | ✅ | Help > Tutorial or fitskit gui --tutorial: 9 lessons (practice data, open, header, stretch + histogram, blink, calibrate, clean, measure, terminal commands). Each ticks itself off when done and has a Show me button. Test: Show me completes every lesson. |
| 4.6 | GUI smoke test per release | ✅ | fitskit selftest [--no-gui] [--keep DIR]: 11 checks in ~15 s, no network or keys: makes the practice night, reads every file, bias/flat/calibrate, clean/align/phot vs the known answer, run pipeline.yaml, plate-solving library loads, then hidden window app: opens each sample file, runs every wizard step, clean + photometry + export, tutorial loads. Also a pytest test; build_windows.ps1 runs it on the built exe. |

## Phase 5: Workshop materials 🔨

Done when: an instructor can run the six-module workshop from the plan with nothing but fitskit installed.
(Phase 5 was not in the original plan; workshop materials were chosen as the recommended next step.)

| # | Task | Status | Comment |
|---|------|--------|---------|
| 5.1 | Six module notebooks (meet a FITS file, seeing the data, FITS in Python, calibration, cleaning + coordinates, measuring light) | ✅ | Built from tools/build_workshop.py; use the practice data (or WORKSHOP_DATA for your own frames). All run top to bottom. |
| 5.2 | Self-checking exercises + solutions versions | ✅ | 13 exercises; check() works the answer out from the data and prints ✅ / ❌ with a hint. Solutions notebooks pass every check (tested). |
| 5.3 | One-page cheat sheet | ✅ | cheatsheet.md: keywords, astropy calls, stretches, calibration, fitskit commands, photometry. |
| 5.4 | Slides for modules 1 and 4 | ✅ | Markdown (Marp) slides: slides_module1.md, slides_module4.md. |
| 5.5 | Instructor guide + `fitskit workshop DIR [--solutions]` | ✅ | Copies notebooks, cheat sheet, slides, guide and makes the practice data; notebooks ship inside the package. |
| 5.6 | Dry run of the workshop with a few learners | ⬜ | Needs you. Also: written permission before sharing the Hanle frames. |

## Phase 6: Real magnitudes 🔨

Done when: a learner gets catalogue-scale magnitudes with honest error bars, from their own list of known stars or from a catalogue, in the GUI and the CLI.
(Phase 6 was not in the original plan; "Real magnitudes" was picked on the card.)

| # | Task | Status | Comment |
|---|------|--------|---------|
| 6.1 | Zero point from reference stars | ✅ | core/zeropoint.py: error-weighted, outlier-clipped (rejected stars say why in the CSV), 0.01 mag systematic floor, one aperture per frame for references and targets. |
| 6.2 | Your own list of known stars (CSV) | ✅ | Columns name, ra, dec (or x, y), mag, optional mag_err. |
| 6.3 | APASS catalogue online | ✅ | VizieR II/336 around the solved frame (only centre + size sent); B, V, g, r, i, with R and I from r, i (Lupton 2005). Stars used are saved as NAME_references.csv. Live query not reachable from the cloud: tested with a fake catalogue here, live on Windows. |
| 6.4 | `fitskit calmag` + pipeline.yaml `calmag:` step + replay | ✅ | Per-frame zero point table and target magnitudes; logged command reproduces it. |
| 6.5 | Practice data with sky coordinates + references.csv | ✅ | Made-up WCS that follows the drift; 27 known stars. Star V comes out within 0.01–0.02 mag of the truth. Aligned frames now take the reference frame's WCS. |
| 6.6 | GUI: "Real magnitudes…" in the Photometry panel | ✅ | Choose frames and your CSV or APASS + band; runs in the background; table + light curve show real magnitudes. |
| 6.7 | Self-test, workshop module 6 section, user guide | ✅ | Self-test now 7 checks (12 with the window); module 6 has a zero-point section and a self-checking exercise. |
| 6.8 | Check on a real night against catalogue values | ⬜ | Needs a solved real frame (your astrometry.net key) and, ideally, a standard field. |
| 6.9 | Windows check | ✅ | 2026-12-20 on the laptop: 111 tests pass (twice), self-test 12/12, practice night target within 0.02 mag. Live APASS: main VizieR server gave a 404, the Harvard mirror worked. Fixed: fitskit tries mirrors in turn (FITSKIT_VIZIER adds your own). |

Not handled yet (for a later phase): colour terms and extinction differences between stars.

## Design theme ✅

Done when: the Qt app, plots, CLI, slides and docs all take their look from one minimal, star-based theme, with a Dark/Light toggle. Left to try: a Windows installer build with the star icon.

| # | Task | Status | Comment |
|---|------|--------|---------|
| T.1 | Theme tokens + design page | ✅ | Redone simpler on your feedback: src/fitskit/theme/ has 13 colour tokens in Dark and Light, quiet greys plus one star colour. Qt stylesheet + palette, plot colours, CLI styles, toggle() that remembers the choice (~/.fitskit/theme.txt, FITSKIT_THEME overrides). All text 4.5:1 or better (tests/test_theme.py, 5 tests). Design theme page: https://claude.ai/artifact/3iBBUahGNBPj21ANEpAAgQ |
| T.2 | Logo, app icon, slide theme | ✅ | docs/brand/: four-point star mark, star + wordmark logos, fitskit.ico, screenshots in Dark and Light. workshop_src/fitskit.css Marp theme. Not yet used by the slides, installer or app window. |
| T.3 | Wire the theme into the window app | ✅ | Done with the window-app declutter: theme at startup, View > Light theme (Ctrl+Shift+L) and a status-bar switch, colours from theme roles, star window icon. |
| T.4 | Theme for the command line, installer and slides | ✅ | CLI and calibration wizard print with the theme's styles (mostly plain; star for files and commands, green/yellow/red for results). App icon ships in the package (theme.icon_path()) and is built into fitskit.exe and fitskit-gui.exe; the terminal shortcut uses it too. Slides use theme: fitskit with a dark title slide. CLI, wizard and theme tests pass (19). Not yet tried: a Windows installer build with the icon. |

## Window app declutter ✅

Done when: the window app feels calm: one toolbar, settings in popups, one sidebar, a useful status bar, in the star theme.
(Asked for on 2026-12-20: "Design looks very cluttered".)

| # | Task | Status | Comment |
|---|------|--------|---------|
| D.1 | One quiet toolbar | ✅ | Was two toolbars of boxes plus matplotlib's icon bar. Now: Open, Display settings, Zoom to fit / Zoom / Pan, Calibration wizard (star button). Single / Side by side / Blink only appear while comparing. |
| D.2 | Menus grouped by task | ✅ | File (open, recent files, compare, project, export), Edit (copy commands, find keyword, AI helper settings), View (display, zoom, compare, panels, reset layout, light theme), Tools (wizard, clean, solve, align, photometry, real magnitudes), Help (tutorial, keyboard shortcuts, about). Shortcuts for the common ones. |
| D.3 | Popups for secondary options | ✅ | View > Display settings (Ctrl+D): scale, stretch, colours, range, extension/plane (only when the file has several), blink speed. Photometry's rarer actions and the aperture radius moved into a More menu and a small dialog. Keyboard shortcuts and About are popups. |
| D.4 | Status bar | ✅ | Open file (hover: statistics), saturation warning, pixel under the mouse, background jobs with a progress bar (no more blocking progress popups), the last terminal command (click: all commands), theme switch. |
| D.5 | Fewer panels at once | ✅ | Welcome page (open, wizard, tutorial, recent files) instead of an empty plot. One tabbed sidebar that arrives with the first file; Photometry, Results and Commands open when used. AI buttons only show when the AI helper is on. |
| D.6 | Star theme wired in (roadmap T.3, app part) | ✅ | Dark/Light from src/fitskit/theme, remembered; hard-coded colours in the app, wizard, tutorial and plots replaced by theme colours; window icon. |
| D.7 | Tests + screenshots | ✅ | tests/test_layout.py (10 tests); 111 pass. Screenshots: docs/screenshots/gui_*_dark/light.png and declutter/overview_dark/light.jpg. |
| D.8 | Windows check | ✅ | 2026-12-20: app runs, Dark and Light screenshots taken (docs/screenshots/declutter/windows_*.png). At 125% scaling the x-axis label was cut off; fixed (layout redone on every resize). |
| D.9 | Hands-on Windows check (real window, clicks and keys) | ✅ | 2026-12-20: two crashes found and fixed: the end of every background job (Measure, Clean, Align, Real magnitudes) and switching theme after opening the wizard. Also: the window fits the screen, the cursor readout resets when a file opens, tests use their own settings folder. Still open: crowded status bar in side-by-side at 125%, Project panel widening after measuring, missing radio circle in Real magnitudes, histogram label clipped at first show. |

---

## Windows installer ✅
(Asked for on 2026-12-20: one installer file with two apps, a window app and a terminal app, plus an easy user manual with all the commands, in a "windows installer" folder.)

| # | Task | Status | Comment |
|---|---|---|---|
| I.1 | One setup .exe (Inno Setup) | ✅ | packaging/installer/fitskit.iss: per user, no admin rights; choose the window app, the terminal app or both; desktop icons; PATH option; post-install self-test; proper uninstall (Settings > Apps). |
| I.2 | Two apps | ✅ | "fitskit" (fitskit-gui.exe) and "fitskit terminal" (a ready command window with a short how-to). Also "fitskit tutorial" and the manual in the Start menu. |
| I.3 | User manual with every command | ✅ | tools/build_manual.py makes src/fitskit/manual/index.html and docs/fitskit-user-manual.pdf. Menus and commands (with every option) are read from the code; tests/test_manual.py fails if one has no plain explanation. Opened by Help > User manual and `fitskit manual`. |
| I.4 | Build on the laptop into D:\FIST\windows installer | ✅ | 2026-12-20: fitskit-setup-0.6.0.exe (138 MB) + the PDF manual, built with packaging/build_installer.ps1 and Inno Setup 6.7.1. The first build failed its self-test (real magnitude off by 0.077): scipy's metadata was missing, so the star-width fit failed silently. Fixed in fitskit.spec (copy_metadata("scipy")); all 12 self-test checks then pass. 117 tests pass on Windows. |
| I.5 | Try it: install, both apps, manual, uninstall | ✅ | Silent install on the laptop: files, 6 Start-menu entries, desktop icon, PATH, `fitskit --version`, self-test 7/7, fitskit terminal, window app, `fitskit manual` all pass. Uninstall removes everything and restores PATH; then reinstalled. Not yet done: clicking through the wizard pages by hand, a PC without Python, code signing (Windows shows "protected your PC"). |

## Accounts (sign up / sign in) ✅
(Asked for on 2026-12-20: first "a mandatory google signin", then changed to "email id password sign with new user as sign up and old user as sign in". You chose: accounts kept online in a free Firebase project, remembered on each computer so fitskit works offline after signing in.)

| # | Task | Status | Comment |
|---|---|---|---|
| A.1 | Google sign-in | ❌ | Built, then replaced at your request (Google wanted a public home page and privacy policy before opening it to everyone). |
| A.2 | Account core (src/fitskit/auth.py) | ✅ | Firebase Authentication (email/password): create account, confirm email by link, sign in, forgot password. fitskit never stores the password or tokens; only name, email and account id in ~/.fitskit/account.json, remembered 30 days. Optional allow-list of emails/domains, session length, email check on/off in auth_config.json. |
| A.3 | Window app | ✅ | "Welcome to fitskit" window first, with Sign in / Create account tabs and Forgot password; Help > Account… shows who is signed in and signs out. |
| A.4 | Terminal app | ✅ | `fitskit signup`, `login`, `logout`, `account`, `reset-password`. Every other command asks for the sign-in first; `--help`, `manual` and `selftest` work without it. |
| A.5 | Tests, manual, release notes | ✅ | tests/test_auth.py (6 tests, fake Firebase); manual section "Your account" and the new commands; RELEASING.md "Accounts". 123 tests pass on Linux. |
| A.6 | Firebase project | ✅ | 2026-12-20, set up from the laptop: project fitskit-4359a, web app "fitskit", Email/Password on, key in packaging\auth_config.json; billing off. |
| A.7 | Live check + rebuilt installer | ✅ | Real sign-up, "confirm your email first", wrong password, duplicate email all behave; throwaway account deleted. Fixed: signing in right after sign-up showed "too many tries" (Firebase refuses a second confirmation email that soon); now it says to confirm the email. 124 tests on Windows. New installer (138 MB) opens the sign-in window; self-test passes. Still to do: your own real sign-up with the emailed link. |

Limits: the check runs on the user's own computer, so a technical user could get around it by editing the code; it keeps use to people with an account, it is not copy protection.

## Code signing (SignPath, free for open source) 🔨
(Asked for on 2026-12-20: "how to get installer signed?"; you picked option 1, SignPath Foundation, and the MIT licence.)

| # | Task | Status | Comment |
|---|---|---|---|
| C.1 | Public repository | ✅ | github.com/spacexpedition/Fitskit, MIT. Left out: your FITS data, the pranav folder, the Firebase key (.gitignore). README has a Download section; CODE_SIGNING_POLICY.md has the roles and privacy notes SignPath asks for. |
| C.2 | Automatic build on GitHub | ✅ | .github/workflows/release.yml: on a push to the release branch (or a v* tag), GitHub's Windows machine runs the tests, builds the installer (self-test included) and makes a draft release. The SignPath step switches on when its token is set. |
| C.3 | Firebase key as a repository secret | ✅ | Added by you as repository secret FITSKIT_FIREBASE_API_KEY (the workflow also accepts a variable of that name). |
| C.4 | First release v0.6.0 | ✅ | Published 2026-12-22: github.com/spacexpedition/Fitskit/releases/tag/v0.6.0 (unsigned installer 136 MB + PDF manual). |
| C.5 | Apply to SignPath Foundation | 🔨 | Form submitted 2026-12-22 (build system: GitHub Actions). Waiting for SignPath's reply by email. |
| C.6 | Signed releases | ⬜ | After acceptance: SIGNPATH_API_TOKEN secret + SIGNPATH_ORGANIZATION_ID variable, project "fitskit", policy "release-signing", artifact configuration "installer". |

## Security review (2026-12-22)

| # | Task | Status | Comment |
|---|------|--------|---------|
| S.1 | Automated scans | ✅ | bandit (no high findings), secrets in git history (none), pip-audit (1 Pillow CVE in ImageMath, a part fitskit doesn't use). |
| S.2 | Hand review | ✅ | Sign-in, AI helper, pipeline/log replay, downloads, FITS loading, installer, GitHub workflow and release. |
| S.3 | Fixes | ✅ | FITS header text and file names shown as plain text (no HTML injection); sample downloads capped (1 GB, 4 GB unpacked, zip-bomb guard); workflow actions pinned to exact commits. tests/test_security.py. 126 tests pass. |
| S.4 | Your settings | ⬜ | Restrict the Firebase key to the Identity Toolkit API, turn on email enumeration protection, Dependabot alerts, protect the release branch and v* tags. |
| S.5 | Release 0.6.1 with the fixes | 🔨 | Version 0.6.1 (security fixes + clean-up), manual regenerated, 122 tests pass on Linux. Draft release being built on GitHub; you publish it. |

## Clean-up of unused code (2026-12-22) ✅
(Asked for on 2026-12-22: an audit for over-engineering, then "go for those four".)

| # | Task | Status | Comment |
|---|------|--------|---------|
| U.1 | Remove the classic Tkinter viewer | ✅ | `gui/viewer.py`, its tests, `fitskit gui --classic` and the tkinterdnd2 dependency are gone (replaces 1.5–1.8; the Qt app does the same). If the window app won't start, the terminal commands still work. |
| U.2 | Remove the zip install scripts | ✅ | install.ps1, uninstall.ps1 and the Windows zip are gone; the Inno Setup installer is the one way to install on Windows. |
| U.3 | Remove unused names | ✅ | thumbnail, STEP_ORDER, MONO, panels_menu, theme.image_cmap/toggle/other, the practice data's unused "truth" list. |
| U.4 | Remove the progress pop-up that never appeared | ✅ | Jobs show in the status bar, as before. |
| U.5 | Windows build and merge | ✅ | GitHub's Windows build passed on the branch: 117 tests (5 skipped, they need the real frames), self-test 12/12, installer 135 MB. Pull request 1 merged; no release made. |

## Change log

- 2026-12-18: Tasks 1.1–1.4 built (18 tests passing).
- 2026-12-18: Tasks 1.5–1.9 built (26 tests passing, GUI included). Found: the camera saturates near 16383, not 65535. 1.10 Windows check in progress.
- 2026-12-18: 1.10 done. Phase 1 complete, v0.1.0. 26 tests pass on Linux and Windows.
- 2026-12-18: Phase 2 started. 2.2–2.6 built (36 tests passing): bias, flat, calibrate, project log, wizard.
- 2026-12-18: 2.1 teaching copy done; 2.7–2.8 Qt app and calibration wizard built (40 tests passing on Linux). Windows check next.
- 2026-12-18: Windows check on Anmol's laptop: install clean (PySide6 6.12, Python 3.13), 40 tests pass in 3 of 3 runs after a path-separator fix in one test, real-data CLI calibration matches Linux (bias 7 s, flat 2 s, calibrate 1.4 s), Qt app and wizard open and close cleanly. pranav untouched.
- 2026-12-18: Phase 3 command line: `fitskit clean`, `solve`, `align`, `phot`, `run`, `replay`, `ai`, and `--explain` / `explain --last-error`. 59 tests pass on Linux.
- 2026-12-18: Phase 3 GUI: clean/solve/align tools, photometry panel with click-to-place apertures and light curve, Results + AI panel, AI settings, export session as pipeline.yaml. 65 tests pass on Linux.
- 2026-12-18: Windows check of Phase 3 on Anmol's laptop: 65 tests pass in 3 of 3 runs; real data clean 3.0 s (60,229 px), phot mag -8.726 SNR 347, run pipe.yaml 8.6 s with identical photometry; Qt window opens with the new Tools menu. Install needed a stale fitskit-*.dist-info folder moved out of .venv. pranav unchanged (hash check).
- 2026-12-19: Phase 4 built: fitskit sample, fitskit selftest, tutorial mode, help text + user guide, pip wheel (0.4.0), PyInstaller packaging and installer scripts. 74 tests pass on Linux; frozen Linux build passes selftest.
- 2026-12-19: Windows check of Phase 4: 74 tests pass twice, selftest 11/11, installer build 164 s (zip 182 MB), installed exe passes its checks, window opens, uninstall clean. Found and fixed: install/uninstall scripts flattened %VAR% entries in the user PATH (now keep the raw registry value).
- 2026-12-19: Phase 5 (workshop materials) built, v0.5.0: 6 notebooks + solutions with self-checking exercises, cheat sheet, slides, instructor guide, `fitskit workshop`. Fixed on the way: saturated stars were not flagged after calibration (calibrate now writes SATURATE). 82 tests pass on Linux.
- 2026-12-19: Windows check of Phase 5: 82 tests pass twice, all 12 workshop notebooks run (13 ✅ in solutions), PATH fix confirmed (install adds only fitskit; uninstall restores the exact raw PATH). Windows zip rebuilt as 0.5.0 with the workshop files; build_windows.ps1 now stops on any failure and checks the built version.
- 2026-12-19: Phase 6 (real magnitudes) built, v0.6.0: `fitskit calmag` (your CSV or APASS), zero point with errors, GUI button, practice references, workshop section, self-test check. Also: aligned frames keep the reference frame's sky coordinates. 95 tests pass on Linux; fresh-venv wheel passes selftest.
- 2026-12-19: Design theme T.1–T.2: theme tokens (Night, Day, Red light), Qt stylesheet, plot and CLI styles, logo and icon, Marp slide theme, design page with screenshots. Nothing wired into the app yet (T.3 waits for your OK). 6 new tests pass.
- 2026-12-19: Design theme redone on your feedback: simpler, minimalist and star-based, just Dark and Light with a toggle that remembers your choice, new four-point star logo and icon. Still not wired into the app (T.3). 5 theme tests pass.
- 2026-12-20: Design theme T.4: command line and wizard colours from the theme, star icon in the Windows build and shortcuts, workshop slides use the fitskit Marp theme. T.3 (window app) is being done with the declutter work.
- 2026-12-20: Window app decluttered (D.1–D.7): one toolbar, menus grouped by task, Display settings popup, status bar with jobs and the last command, welcome page, sidebar on demand, star theme (Dark/Light) wired in. 111 tests pass on Linux.
- 2026-12-20: Design theme done (T.3 with the window-app declutter). Workshop module 6 now names the new photometry buttons (Add stars, More ▾ > Measure several frames…); plots no longer ask matplotlib for fonts that aren't installed. Theme and workshop tests pass (14).
- 2026-12-20: Windows check of Phase 6 and the declutter on Anmol's laptop, with two fixes: APASS lookups try VizieR mirrors in turn (main server gave a 404, Harvard answered; FITSKIT_VIZIER adds your own), and the image layout is redone on every resize so the x-axis label is no longer cut off. 111 tests pass on Windows after the fixes. Watch out: desktop.ini files (they point to Google Drive) in .venv stop the notebook tests from loading.
- 2026-12-20: Hands-on Windows check (D.9): fixed the crash when a background job ends (callbacks now run on the GUI thread) and the crash on switching theme after the wizard (Qt style set only once). Window fits the screen, cursor readout resets, tests no longer write to ~/.fitskit. 113 tests pass on Windows; Measure, Real magnitudes, Clean, Align and theme switches repeated in the real window without a crash.
- 2026-12-20: Windows installer started: Inno Setup script (two apps from one setup .exe), user manual (HTML + PDF, every menu item and command, generated and tested), Help > User manual, `fitskit manual`. 117 tests pass on Linux.
- 2026-12-20: Windows installer built and tested on the laptop (I.4, I.5): fitskit-setup-0.6.0.exe, install/uninstall checks pass. Packaging fix: bundle scipy metadata, or photutils' FWHM fit fails in the packaged app (self-test caught it).
- 2026-12-20: Mandatory Google sign-in (S.1–S.4): sign-in window in the window app, `fitskit login/logout/account`, remembered 30 days, optional allow-list. Manual and RELEASING.md updated. 123 tests pass on Linux.
- 2026-12-20: Google sign-in replaced by email + password accounts (A.2–A.5): Create account / Sign in / Forgot password in both apps, kept in a free Firebase project, remembered 30 days. 123 tests pass on Linux.
- 2026-12-20: Accounts live (A.6, A.7): Firebase project fitskit-4359a set up, live check passed, "too many tries" after sign-up fixed, installer rebuilt (sign-in window first). 124 tests on Windows.
- 2026-12-20: fitskit is public on GitHub (MIT) with an automatic Windows build and a SignPath-ready signing step (C.1, C.2).
- 2026-12-20: First GitHub build passed (C.3, C.4): draft release fitskit 0.6.0 with the unsigned installer and the manual, waiting for you to Publish.
- 2026-12-22: SignPath Foundation application submitted (C.5); waiting for their answer.
- 2026-12-22: fitskit 0.6.0 published on GitHub (C.4).
- 2026-12-22: Security review (S.1–S.3): three fixes, no critical issues; settings for you listed in S.4.
- 2026-12-22: Clean-up (U.1–U.4): classic Tkinter viewer, zip install scripts, unused names and an unused progress pop-up removed; one dependency fewer (tkinterdnd2). All 122 tests pass on Linux, real Hanle frames included, and selftest is 12/12. The Windows build on GitHub passes too, and pull request 1 is merged (U.5).
- 2026-12-22: Version 0.6.1 prepared (S.5): security fixes and clean-up, manual regenerated, 122 tests pass; draft release built on GitHub.
