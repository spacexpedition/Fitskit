# Making a fitskit release

1. Bump the version in `pyproject.toml` and `src/fitskit/__init__.py`, and add a line to `roadmap.md`.
2. Run the tests (`pytest`) and the end-to-end check (`fitskit selftest`).
3. **pip package**: `python -m build`, then `twine check dist/*`. Install the wheel in a fresh venv
   and run `fitskit selftest` there.
4. **Windows build** (on Windows): `.\packaging\build_windows.ps1`. It makes `dist\fitskit\` and
   `dist\fitskit-windows-VERSION.zip`, and it fails if the built program fails its self-test.
5. Try the zip on a clean Windows machine or user account: unzip it, right-click `install.ps1` and choose
   *Run with PowerShell*, open the Start-menu shortcuts, then run *Uninstall fitskit*.
6. **Publish** (only when ready; this can't be undone, because a version number can never be reused on PyPI):
   `twine upload dist/fitskit-VERSION*` with a PyPI API token. Attach the Windows zip wherever learners download it.

`fitskit selftest` is the smoke test for every release: it makes the practice data, runs every
command-line step, then opens each sample file in the window app (hidden) and runs every
calibration-wizard step, cleaning, photometry and the tutorial.

## Accounts

Both apps require a fitskit account: email + password, with "Create account" for new users
(src/fitskit/auth.py). Accounts are kept by Firebase Authentication in your own free Firebase
project. Set it up once:

1. Go to <https://console.firebase.google.com>, **Create a project** (or add Firebase to your
   existing Google Cloud project "fitskit"). Google Analytics is not needed.
2. **Build > Authentication > Get started > Sign-in method > Email/Password > Enable** (leave
   "Email link" off) and **Save**.
3. **Project settings** (gear icon) **> General**: copy the **Web API key**. If none is shown yet,
   add a web app there (the </> button, any nickname) and the key appears.
4. Save it as `packaging\auth_config.json`:  `{"firebase_api_key": "AIza..."}`.
   `build_windows.ps1` copies it to `src\fitskit\auth_config.json`, which the built apps (and runs
   from source) read.

The key only names your Firebase project; it is not a password. In the Firebase console,
Authentication > Users lists every account; you can disable or delete one there.
Optional settings in auth_config.json: `"allowed_emails": [...]` and/or `"allowed_domains": ["school.edu"]`
(only those can sign up and sign in), `"session_days": 30` (0 = sign in at every start),
`"require_verified_email": true` (new users click the emailed link before their first sign-in).
For a quick try without a file: set FITSKIT_FIREBASE_API_KEY.
