"""Checks from the security review (2026-12-22): untrusted file content stays inert."""

import io
import zipfile

import numpy as np
import pytest
from astropy.io import fits

from fitskit import sample


def test_zip_bomb_is_refused(tmp_path, monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("big.fits", b"\0" * 2_000_000)  # compresses to a few kB
    monkeypatch.setattr(sample, "MAX_UNPACKED", 1_000_000)
    with pytest.raises(ValueError, match="unpack"):
        sample.extract_zip(zipfile.ZipFile(buf), tmp_path / "out")
    assert not (tmp_path / "out" / "big.fits").exists()


def test_header_html_is_shown_as_text(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from fitskit.qt.main import MainWindow, make_app

    app = make_app()
    path = tmp_path / "odd.fits"
    hdr = fits.Header()
    hdr["OBJECT"] = "<img src='http://example.invalid/x.png'><a href='http://x'>click</a>"
    fits.writeto(path, np.zeros((8, 8), dtype=np.float32), hdr)
    w = MainWindow()
    try:
        assert w.open_file(str(path))
        assert w.header_panel.select_keyword("OBJECT")
        shown = w.header_panel.meaning.text()
        assert "<img" not in shown and "&lt;img" in shown
        assert w.file_label.textFormat() == w.file_label.textFormat().PlainText
    finally:
        w.close()
        w.deleteLater()
        app.processEvents()
