"""The user manual (index.html, built by tools/build_manual.py) and a helper to open it."""

from __future__ import annotations

from pathlib import Path


def path() -> Path:
    return Path(__file__).resolve().parent / "index.html"


def open_manual() -> Path:
    """Open the manual in the default web browser. Returns its path."""
    import webbrowser
    p = path()
    if not p.exists():
        raise FileNotFoundError(f"the user manual is missing ({p}); reinstall fitskit")
    webbrowser.open(p.as_uri())
    return p
