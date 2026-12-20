# fitskit look and logo

Quiet greys and one star colour, in a Dark (default) and a Light theme. The full theme (colours, type,
spacing, logo rules, how it applies to the app, CLI and slides) is on the fitskit design theme page. The
values in code are in `src/fitskit/theme/__init__.py`; nothing else should hard-code a colour.

Switch themes with `theme.toggle(app)` (View > Light theme, Ctrl+Shift+L once wired in). The choice is saved
in ~/.fitskit/theme.txt; `FITSKIT_THEME=dark|light` overrides it.

| File | Use |
|---|---|
| fitskit-mark.svg | The four-point star alone (dark-theme star colour #f4c45a; #915c00 on light grounds) |
| fitskit-icon.svg / fitskit-mark-256.png | App and window icon: the star on a dark rounded tile |
| fitskit.ico | Windows icon (16 to 256 px) for PyInstaller and Start-menu shortcuts |
| fitskit-logo-dark.svg / fitskit-logo-light.svg | Star + wordmark for dark and light grounds |
| app-dark.jpg, app-light.jpg | The Qt app in each theme |
| ../../workshop_src/fitskit.css | Marp theme for the workshop slides |
