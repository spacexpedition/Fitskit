"""The design theme: dark and light, readable text, the choice is remembered, and the Qt/plot/CLI hooks load."""
import os

import pytest

from fitskit import theme


def _lum(h):
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def _contrast(a, b):
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("name", theme.THEMES)
def test_text_is_readable(name):
    c = theme.colors(name)
    for fg in ("ink", "muted", "star", "blue", "ok", "warn", "danger"):
        for bg in ("bg", "surface", "raised"):
            assert _contrast(c[fg], c[bg]) >= 4.5, (name, fg, bg)
    assert _contrast(c["on-star"], c["star"]) >= 4.5
    assert _contrast(c["control"], c["surface"]) >= 3
    assert abs(_lum(c["star"]) - _lum(c["blue"])) > 0.04  # A and B differ in lightness, not only hue


def test_saved_theme_is_remembered(monkeypatch, tmp_path):
    monkeypatch.setenv("FITSKIT_HOME", str(tmp_path))
    monkeypatch.delenv("FITSKIT_THEME", raising=False)
    assert theme.current() == "dark"
    theme.save("light")
    assert theme.current() == "light"
    assert (tmp_path / "theme.txt").read_text() == "light"
    theme.save("dark")
    assert theme.current() == "dark"
    monkeypatch.setenv("FITSKIT_THEME", "Light")
    assert theme.current() == "light"
    monkeypatch.setenv("FITSKIT_THEME", "nonsense")
    assert theme.current() == "dark"
    import matplotlib as mpl
    mpl.rcdefaults()


def test_hooks_load():
    import matplotlib as mpl
    from rich.console import Console

    for name in theme.THEMES:
        assert "{" not in theme.qss(name).replace("{ ", "").split("QWidget")[0]  # formatted, no leftover braces
        theme.apply_mpl(name)
    with open(os.devnull, "w") as f:
        Console(theme=theme.rich_theme(), file=f).print("[key]x[/] [star]*[/] [ok]PASS[/] [err]FAIL[/]")
    mpl.rcdefaults()


def test_apply_qt():
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    assert theme.apply_qt(app, "light") == "light"
    assert theme.colors("light")["bg"] in app.styleSheet()
    app.setStyleSheet("")
    import matplotlib as mpl
    mpl.rcdefaults()


def test_icon_ships_with_package():
    assert theme.icon_path("png").stat().st_size > 1000
    assert theme.icon_path("ico").read_bytes()[:4] == b"\x00\x00\x01\x00"  # a Windows .ico
