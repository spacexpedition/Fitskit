"""The window app: `fitskit gui` opens it."""


def run(paths=(), mode: str = "single", wizard: bool = False, tutorial: bool = False):
    """Open the window app. Imported lazily so the CLI works without a display or Qt."""
    from ..qt import run as run_qt

    run_qt(paths, mode, wizard, tutorial)


def main():
    """The fitskit-gui command and Start-menu shortcut: the window app, no terminal window."""
    import sys

    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    run(args[:2], "compare" if len(args) == 2 else "single", tutorial="--tutorial" in sys.argv)


__all__ = ["run", "main"]
