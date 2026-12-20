import json

from rich.console import Console
from typer.testing import CliRunner

from fitskit.cli import app
from fitskit.wizard import run_wizard

runner = CliRunner()


def run(*args, cwd=None):
    return runner.invoke(app, [str(a) for a in args], env={"COLUMNS": "200"})


def test_cli_steps_with_project(night, tmp_path, monkeypatch):
    proj = tmp_path / "p"
    r = run("bias", str(night / "Bias" / "*.fits"), "--project", proj)
    assert r.exit_code == 0, r.output
    assert "noise single frame" in r.output
    r = run("flat", night / "Flat", "--project", proj)
    assert r.exit_code == 0, r.output
    r = run("calibrate", night / "Data", "--project", proj)
    assert r.exit_code == 0, r.output
    assert (proj / "output" / "s0_cal.fits").exists() and (proj / "output" / "s1_cal.fits").exists()
    steps = json.loads((proj / "log.json").read_text())["steps"]
    assert [s["step"] for s in steps] == ["bias", "flat", "calibrate", "calibrate"]

    # the logged commands re-run from the project folder and give the same result
    monkeypatch.chdir(proj)
    import shlex
    for s in steps:
        args = [a.strip('"') for a in shlex.split(s["command"], posix=False)]
        r = runner.invoke(app, args[1:])
        assert r.exit_code == 0, s["command"] + "\n" + r.output


def test_cli_errors(night, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert run("calibrate", night / "Data" / "s0.fits").exit_code == 1   # no bias/flat anywhere
    assert run("bias", tmp_path / "missing").exit_code == 1
    r = run("bias", night / "Bias" / "b0.fits")
    assert r.exit_code == 1 and "at least 2" in r.output


class Scripted:
    def __init__(self, answers):
        self.answers = list(answers)
        self.asked = []

    def _next(self, message):
        self.asked.append(message)
        return self.answers.pop(0)

    def text(self, message, default=""):
        return self._next(message)

    path = text

    def confirm(self, message, default=True):
        return self._next(message)

    def select(self, message, choices, default=None):
        return self._next(message)


def test_wizard(night, tmp_path):
    proj = tmp_path / "wiz"
    ask = Scripted([
        str(proj),                    # project folder
        str(night / "nope"), str(night / "Bias"), True,   # a wrong path first, then the bias folder
        True, str(night / "Flat"), True,                   # have flats? where? use these?
        str(night / "Data"), True,                         # science
        False,                                             # don't open the viewer
    ])
    console = Console(record=True, width=150)
    cmds = run_wizard(ask, console, None)
    assert [c.split()[1] for c in cmds] == ["bias", "flat", "calibrate", "calibrate"]
    assert (proj / "output" / "s1_cal.fits").exists()
    assert "Try again" in console.export_text()
    steps = json.loads((proj / "log.json").read_text())["steps"]
    assert {s["source"] for s in steps} == {"wizard"}

    # second run: reuse the masters
    ask = Scripted(["Use it", "Use it", str(night / "Data" / "s0.fits"), True, False])
    cmds = run_wizard(ask, Console(record=True, width=150), proj)
    assert len(cmds) == 1 and cmds[0].startswith("fitskit calibrate")
