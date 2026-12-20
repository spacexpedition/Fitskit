"""Phase 5: workshop notebooks run from top to bottom; solutions pass every check."""

import os

import pytest
from typer.testing import CliRunner

from fitskit.cli import app

nbformat = pytest.importorskip("nbformat")
nbclient = pytest.importorskip("nbclient")
pytest.importorskip("ipykernel")


@pytest.fixture(scope="module")
def workshop(tmp_path_factory):
    root = tmp_path_factory.mktemp("ws") / "my_workshop"
    res = CliRunner().invoke(app, ["workshop", str(root), "--solutions"])
    assert res.exit_code == 0, res.output
    return root


def _run(path):
    nb = nbformat.read(path, as_version=4)
    env_backend = os.environ.get("MPLBACKEND")
    os.environ["MPLBACKEND"] = "Agg"
    try:
        nbclient.NotebookClient(nb, timeout=300, kernel_name="python3",
                                resources={"metadata": {"path": str(path.parent)}}).execute()
    finally:
        if env_backend is None:
            os.environ.pop("MPLBACKEND", None)
    return "\n".join(o.get("text", "") for c in nb.cells if c.cell_type == "code"
                     for o in c.get("outputs", []) if o.get("output_type") == "stream")


def test_workshop_files(workshop):
    names = sorted(p.name for p in workshop.glob("*.ipynb"))
    assert len(names) == 6 and names[0].startswith("01_")
    assert len(list((workshop / "solutions").glob("*.ipynb"))) == 6
    for f in ("cheatsheet.md", "README.md", "slides_module1.md", "slides_module4.md"):
        assert (workshop / f).exists()
    assert (workshop / "practice" / "Science").is_dir()


@pytest.mark.slow
@pytest.mark.parametrize("n", range(1, 7))
def test_notebooks_run(workshop, n):
    learner = next(workshop.glob(f"0{n}_*.ipynb"))
    out = _run(learner)
    assert "⏳" in out and "❌" not in out  # exercises left for the learner, nothing broken
    solution = next((workshop / "solutions").glob(f"0{n}_*.ipynb"))
    out = _run(solution)
    assert "✅" in out and "❌" not in out and "⏳" not in out


def test_check_messages(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    from fitskit import workshop as w
    w.practice_data(tmp_path / "p")
    assert w.check("exptime", ...) is False and "not done yet" in capsys.readouterr().out
    assert w.check("exptime", 60) is True
    assert w.check("exptime", 30) is False and "Hint" in capsys.readouterr().out
    with pytest.raises(KeyError):
        w.check("nonsense", 1)
