"""Window apps. `fitskit gui` opens the Qt app; the Tkinter viewer stays as `fitskit gui --classic`."""


def qt_available() -> bool:
    try:
        import PySide6  # noqa: F401
        return True
    except ImportError:
        return False


def run(paths=(), mode: str = "single", classic: bool = False, wizard: bool = False, tutorial: bool = False):
    """Open the window app. Imported lazily so the CLI works without a display or Qt/Tk."""
    if not classic and qt_available():
        from ..qt import run as run_qt

        return run_qt(paths, mode, wizard, tutorial)
    from .viewer import run as run_tk

    run_tk(paths, mode)


def main():
    """The fitskit-gui command and Start-menu shortcut: the window app, no terminal window."""
    import sys

    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    run(args[:2], "compare" if len(args) == 2 else "single", tutorial="--tutorial" in sys.argv)


__all__ = ["run", "qt_available", "main"]
