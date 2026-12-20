"""The user manual covers every terminal command and every menu item, in plain words."""

import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _builder():
    spec = importlib.util.spec_from_file_location("build_manual", ROOT / "tools" / "build_manual.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_command_is_explained():
    b = _builder()
    names = [n for _, n, _ in b.commands()]
    assert "phot" in names and "ai use" in names and "manual" in names
    missing = [n for n in names if not b.CMDS.get(n, ("",))[0]]
    assert not missing, f"add a plain explanation to CMDS in tools/build_manual.py for: {missing}"


def test_every_menu_item_is_explained():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    b = _builder()
    rows = b.menu_rows()
    texts = [t for d, t, _ in rows if d > 0 and t not in ("Open recent",) and not t.endswith(".fits")]
    missing = [t for t in texts if t not in b.MENU]
    assert not missing, f"add a plain explanation to MENU in tools/build_manual.py for: {missing}"


def test_built_manual_is_packaged_and_current():
    from fitskit import __version__, manual
    page = manual.path().read_text(encoding="utf-8")
    assert f"fitskit {__version__} user manual" in page
    b = _builder()
    for _, n, _ in b.commands():
        assert f'id="cmd-{n.replace(" ", "-")}"' in page, f"rebuild the manual: python tools/build_manual.py ({n})"
    for img in ("welcome.jpg", "image.jpg", "compare.jpg", "photometry.jpg", "fitskit.png"):
        assert (manual.path().parent / "img" / img).exists()
