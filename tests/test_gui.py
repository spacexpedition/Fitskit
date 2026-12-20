"""GUI smoke tests. They need a display (on Linux CI: run under xvfb-run) and skip without one."""

import os
import shlex
import sys
import tkinter as tk

import numpy as np
import pytest
from astropy.io import fits
from typer.testing import CliRunner

from fitskit import cli
from fitskit.commands import command


@pytest.fixture
def viewer():
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        pytest.skip("no display (run under xvfb-run)")
    from fitskit.gui.viewer import Viewer
    v = Viewer()  # any other Tk error is a real failure, not a skip
    v.withdraw()
    yield v
    v.close()


@pytest.fixture
def second(tmp_path):
    rng = np.random.default_rng(1)
    path = tmp_path / "other.fits"
    fits.PrimaryHDU(rng.normal(50, 5, (10, 10)).astype(np.float32)).writeto(path)
    return path


def pump(v):
    v.update_idletasks()
    v.update()


def check_commands_run(cmds, monkeypatch, tmp_path):
    """Every command the GUI printed must run in the CLI without error."""
    launched = []
    monkeypatch.setattr(cli, "_launch_gui", lambda paths, mode: launched.append((paths, mode)))
    runner = CliRunner()
    for c in cmds:
        # posix=False keeps Windows backslashes; then drop the double quotes we add around paths
        args = [a[1:-1] if len(a) > 1 and a[0] == a[-1] == '"' else a for a in shlex.split(c, posix=False)]
        assert args[0] == "fitskit"
        # write PNGs into tmp so tests don't litter
        if "-o" in args:
            args[args.index("-o") + 1] = str(tmp_path / "out.png")
        r = runner.invoke(cli.app, args[1:])
        assert r.exit_code == 0, f"{c}\n{r.output}"
    return launched


def test_open_and_display(viewer, tiny, monkeypatch, tmp_path):
    assert viewer.open_file(tiny)
    pump(viewer)
    assert viewer.commands[0] == command("info", tiny)
    assert viewer.commands[1] == command("stats", tiny)
    assert len(viewer.tree.get_children()) > 5

    viewer.set_display(scale="99.5%", stretch="asinh", cmap="magma")
    viewer.set_display(stretch="sqrt")  # display tweaks replace the previous line
    assert viewer.commands[-1].startswith("fitskit preview")
    assert "--scale 99.5%" in viewer.commands[-1] and "--stretch sqrt" in viewer.commands[-1]
    assert sum(c.startswith("fitskit preview") for c in viewer.commands) == 1

    viewer.search.set("EXP")
    viewer._log_search()
    assert viewer.commands[-1] == command("header", tiny, find="EXP")
    assert viewer._search_job is None  # the pending timer was cancelled
    n = len(viewer.commands)
    viewer.search.set("NOSUCHKEY")
    viewer._log_search()
    assert len(viewer.commands) == n  # searches with no match are not logged
    viewer.search.set("EXP")
    first = viewer.tree.get_children()[0]
    viewer.tree.selection_set(first)
    pump(viewer)
    assert "shutter" in viewer.meaning.get()
    assert viewer.commands[-1] == "fitskit explain EXPTIME"

    viewer.vmin.set("10")
    viewer.vmax.set("90")
    viewer.apply_manual()
    assert "--min 10 --max 90" in viewer.commands[-1]

    out = viewer.export_png(tmp_path / "view.png")
    assert out.exists()

    viewer.select_hdu(1)
    assert viewer.commands[-1] == command("stats", tiny, hdu=1)
    viewer.select_hdu(2)  # a table: no image, must not crash
    pump(viewer)

    check_commands_run(viewer.commands, monkeypatch, tmp_path)


def test_compare_and_blink(viewer, tiny, second, monkeypatch, tmp_path):
    viewer.open_file(tiny)
    assert viewer.open_comparison(second)
    pump(viewer)
    assert viewer.mode.get() == "compare" and len(viewer.fig.axes) == 2
    assert viewer.commands[-1] == command("gui", tiny, second, compare=True)

    viewer.set_mode("blink")
    assert viewer.commands[-1] == command("gui", tiny, second, blink=True)
    a, b = viewer._artists["a"], viewer._artists["b"]
    assert a.get_visible() and not b.get_visible()
    viewer.blink_step()
    assert b.get_visible() and not a.get_visible()
    viewer.blink_step()
    assert a.get_visible()

    launched = check_commands_run(viewer.commands, monkeypatch, tmp_path)
    assert (sorted(map(str, launched[-1][0])), launched[-1][1]) == (sorted([str(tiny), str(second)]), "blink")

    viewer.set_mode("single")
    assert len(viewer.fig.axes) == 2  # image + colour bar


def test_cube_planes(viewer, tmp_path):
    path = tmp_path / "cube.fits"
    fits.PrimaryHDU(np.arange(3 * 8 * 8, dtype=np.float32).reshape(3, 8, 8)).writeto(path)
    viewer.open_file(path)
    viewer.plane.set(2)
    viewer.on_plane_change()
    assert viewer.a.img[0, 0] == 128
    assert "--plane 2" in viewer.commands[-1]


def test_science_frame(viewer, science):
    viewer.open_file(science)
    pump(viewer)
    assert "NGC7469" in viewer.title() or viewer.a.header["OBJECT"].startswith("NGC7469")
    assert "saturated" in viewer.status.get()


def test_drag_and_drop(viewer, tiny, second):
    from fitskit.gui import viewer as vmod
    assert vmod.DND_FILES is not None, "tkinterdnd2 missing: drag-and-drop disabled"

    class Ev:
        data = "{%s} {%s}" % (tiny, second)  # tkdnd wraps each path in braces

    viewer._on_drop(Ev())
    assert viewer.a.path == tiny and viewer.b.path == second and viewer.mode.get() == "compare"
    Ev.data = "{%s}" % tiny
    viewer._on_drop(Ev())  # one file onto a comparison replaces the second image
    assert viewer.b.path == tiny
