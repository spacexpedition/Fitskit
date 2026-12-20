"""Entry point for the Windows installer build (PyInstaller).

The same program is built twice: fitskit.exe (with a terminal, the command line) and
fitskit-gui.exe (no terminal window, opens the window app). It looks at its own name.
"""

import os
import sys
from pathlib import Path


def main():
    if sys.stdout is None:  # a windowed exe has no terminal: send prints nowhere instead of crashing
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if Path(sys.executable).stem.lower().endswith("-gui"):
        from fitskit.gui import main as gui_main
        gui_main()
    else:
        from fitskit.cli import app
        app(prog_name="fitskit")


if __name__ == "__main__":
    main()
