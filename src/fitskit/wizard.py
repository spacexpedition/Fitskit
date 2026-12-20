"""`fitskit wizard`: question-by-question calibration for learners who prefer the terminal.

The questions go through an "asker" object so tests can script the answers;
the real one uses questionary (arrow keys, tab-completion of paths).
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Protocol

from rich.console import Console
from rich.panel import Panel

from .core.calibrate import expand_inputs
from .project import Project


class Asker(Protocol):
    def text(self, message: str, default: str = "") -> str: ...
    def path(self, message: str, default: str = "") -> str: ...
    def confirm(self, message: str, default: bool = True) -> bool: ...
    def select(self, message: str, choices: list[str], default: Optional[str] = None) -> str: ...


class QuestionaryAsker:
    """Asks in the terminal with questionary. Ctrl+C stops the wizard."""

    def _ask(self, q):
        answer = q.ask()
        if answer is None:  # questionary returns None on Ctrl+C
            raise KeyboardInterrupt
        return answer

    def text(self, message, default=""):
        import questionary
        return self._ask(questionary.text(message, default=default))

    def path(self, message, default=""):
        import questionary
        return self._ask(questionary.path(message, default=default))

    def confirm(self, message, default=True):
        import questionary
        return self._ask(questionary.confirm(message, default=default))

    def select(self, message, choices, default=None):
        import questionary
        return self._ask(questionary.select(message, choices=choices, default=default))


def _ask_files(ask: Asker, console: Console, what: str, hint: str, default: str = "") -> list[Path]:
    """Keep asking until the answer names at least one FITS file."""
    while True:
        answer = ask.path(f"Where are your {what}? {hint}", default=default).strip().strip('"')
        try:
            files = expand_inputs([answer])
        except FileNotFoundError as e:
            console.print(f"[warn]{e}. Try again (a folder, a wildcard like Bias/*.fits, or a file).[/]")
            continue
        console.print(f"Found [bold]{len(files)}[/] file{'s' if len(files) != 1 else ''}: "
                      + ", ".join(f.name for f in files[:4]) + (" ..." if len(files) > 4 else ""))
        if ask.confirm("Use these?", default=True):
            return files


def _guess(project_dir: Path, *names: str) -> str:
    """Suggest a likely folder near the project (e.g. ../pranav/Filter/Bias)."""
    for base in (project_dir, project_dir.parent, Path.cwd()):
        for name in names:
            for hit in sorted(base.glob(f"**/{name}"))[:1]:
                if hit.is_dir():
                    return str(hit)
    return ""


def run_wizard(ask: Asker, console: Console, project_dir: Optional[Path] = None) -> list[str]:
    """Run the calibration wizard. Returns the equivalent commands."""
    from . import theme

    console.push_theme(theme.rich_theme())
    try:
        return _run_wizard(ask, console, project_dir)
    finally:
        console.pop_theme()


def _run_wizard(ask: Asker, console: Console, project_dir: Optional[Path] = None) -> list[str]:
    from .cli import _with_progress, print_result
    from .pipeline import run_bias, run_calibrate, run_flat

    console.print(Panel.fit(
        "This wizard turns raw frames into calibrated ones in three steps:\n"
        "  1. [bold]Master bias[/]: the camera's zero level, averaged from many 0-second frames\n"
        "  2. [bold]Master flat[/]: how sensitive each pixel is, from frames of an evenly lit screen or sky\n"
        "  3. [bold]Calibrate[/]: (science - bias) / flat\n"
        "Everything is saved in a project folder, and each step shows the command that does the same thing.",
        title="fitskit wizard"))

    if project_dir is None:
        project_dir = Path(ask.path("Project folder (it will be created if needed):",
                                    default=str(Path.cwd() / "fitskit_project")).strip().strip('"'))
    project = Project.create(project_dir)
    console.print(f"Project: [bold]{project.folder.resolve()}[/] (results go in output/, the record in log.json)\n")
    commands: list[str] = []

    def run(label, fn):
        result, cmd = _with_progress(label, fn)
        print_result(result, cmd, project)
        console.print(f"[muted]Same step in the terminal:[/] [cmd]{cmd}[/]\n")
        commands.append(cmd)
        return result

    def guarded(label, fn):
        while True:
            try:
                return run(label, fn)
            except (ValueError, FileNotFoundError) as e:
                console.print(f"[err]That didn't work:[/] {e}")
                if not ask.confirm("Try again with different files?", default=True):
                    return None

    # Step 1: bias
    console.rule("Step 1 of 3: master bias")
    existing = project.latest("bias")
    if existing and ask.select(f"This project already has a master bias ({existing.name}).",
                               ["Use it", "Make a new one"], default="Use it") == "Use it":
        bias_path = existing
    else:
        result = guarded("Master bias", lambda pr: run_bias(
            _ask_files(ask, console, "bias frames", "(0 s exposures with the shutter closed)",
                       _guess(project.folder, "Bias", "bias")), project=project, progress=pr, source="wizard"))
        bias_path = result.output if result else None

    # Step 2: flat
    console.rule("Step 2 of 3: master flat")
    existing = project.latest("flat")
    if existing and ask.select(f"This project already has a master flat ({existing.name}).",
                               ["Use it", "Make a new one"], default="Use it") == "Use it":
        flat_path = existing
    elif ask.confirm("Do you have flat frames?", default=True):
        result = guarded("Master flat", lambda pr: run_flat(
            _ask_files(ask, console, "flat frames", "(same filter as your science frames)",
                       _guess(project.folder, "Flat", "flat", "Flats")),
            bias=bias_path, project=project, progress=pr, source="wizard"))
        flat_path = result.output if result else None
    else:
        flat_path = None

    # Step 3: calibrate
    console.rule("Step 3 of 3: calibrate")
    if bias_path is None and flat_path is None:
        console.print("[warn]No master bias or flat, so there is nothing to calibrate with. Stopping here.[/]")
        return commands
    science = _ask_files(ask, console, "science frames", "(the pictures of your target)",
                         _guess(project.folder, "Data", "Light", "Science"))
    outputs = []
    for s in science:
        result = guarded(f"Calibrating {s.name}", lambda pr, s=s: run_calibrate(
            s, bias_path, flat_path, project=project, progress=pr, source="wizard"))
        if result:
            outputs.append(result.output)

    console.rule("Done")
    console.print(f"Calibrated {len(outputs)} frame{'s' if len(outputs) != 1 else ''} into "
                  f"[bold]{project.output.resolve()}[/].")
    if commands:
        console.print("\nThe same work as terminal commands (run them from the project folder):")
        for c in commands:
            console.print(f"  [cmd]{c}[/]")
    if outputs and ask.confirm("Open the first calibrated frame next to the original in the viewer?", default=False):
        from .gui import run as run_gui
        run_gui([science[0], outputs[0]], "compare")
    return commands
