"""The Qt (PySide6) window app: viewer with docked panels and the calibration wizard."""


def run(paths=(), mode: str = "single", wizard: bool = False, tutorial: bool = False):
    from .main import run as _run

    _run(paths, mode, wizard, tutorial)


__all__ = ["run"]
