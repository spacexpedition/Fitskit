from typer.testing import CliRunner

from fitskit.cli import app

runner = CliRunner()


def run(*args):
    return runner.invoke(app, [str(a) for a in args], env={"COLUMNS": "200"})


def test_info(tiny):
    r = run("info", tiny)
    assert r.exit_code == 0, r.output
    assert "BinTable" in r.output and "EXPTIME" in r.output and "No sky coordinates" in r.output


def test_header_find(tiny):
    r = run("header", tiny, "--find", "EXP")
    assert r.exit_code == 0 and "EXPTIME" in r.output and "shutter" in r.output
    assert run("header", tiny, "--find", "ZZZ").exit_code == 1


def test_stats(tiny):
    r = run("stats", tiny)
    assert r.exit_code == 0 and "Saturated" in r.output


def test_preview(tiny, tmp_path):
    r = run("preview", tiny, "-o", tmp_path / "x.png")
    assert r.exit_code == 0 and (tmp_path / "x.png").exists()


def test_explain():
    assert "bits" in run("explain", "bitpix").output
    assert run("explain", "nothing").exit_code == 1


def test_missing_file():
    assert run("info", "nope.fits").exit_code != 0


def test_science(science):
    r = run("info", science)
    assert r.exit_code == 0 and "NGC7469" in r.output and "2056 x 2048" in r.output


def test_preview_options(tiny, tmp_path):
    r = run("preview", tiny, "--scale", "99%", "--stretch", "asinh", "--cmap", "magma", "-o", tmp_path / "a.png")
    assert r.exit_code == 0, r.output
    r = run("preview", tiny, "--min", "10", "--max", "50", "-o", tmp_path / "b.png")
    assert r.exit_code == 0, r.output
    assert run("preview", tiny, "--stretch", "wobbly", "-o", tmp_path / "c.png").exit_code == 1


def test_preview_open_and_gui(tiny, monkeypatch, tmp_path):
    from fitskit import cli
    calls = []
    monkeypatch.setattr(cli, "_launch_gui", lambda paths, mode: calls.append((paths, mode)))
    assert run("preview", tiny, "-o", tmp_path / "a.png", "--open").exit_code == 0
    assert run("gui", tiny, tiny, "--blink").exit_code == 0
    assert run("gui", tiny, "--blink").exit_code == 1
    assert [m for _, m in calls] == ["single", "blink"]


def test_command_quoting(tmp_path):
    from fitskit.commands import command
    p = tmp_path / "my file.fits"
    assert command("info", p, cwd=tmp_path) == 'fitskit info "my file.fits"'
    assert command("preview", p, cwd=tmp_path, scale=None, open=True) == 'fitskit preview "my file.fits" --open'
