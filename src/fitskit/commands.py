"""Build the `fitskit ...` command line that matches a GUI action.

The GUI's "Show command" panel uses these so learners see the terminal
equivalent of every click. Tests feed each string back into the CLI to prove
the two stay in step.
"""

from __future__ import annotations

import os
from pathlib import Path


def _quote(arg: str) -> str:
    # Double quotes work in PowerShell, cmd.exe and bash alike.
    if arg == "" or any(c in arg for c in ' \t"&|<>^();\'$`'):
        return '"' + arg.replace('"', '\\"') + '"'
    return arg


def show_path(path: str | Path, cwd: str | Path | None = None) -> str:
    """A path as a learner would type it: relative to the working folder when it's
    inside it or close by (up to two ..), otherwise in full."""
    p = os.path.abspath(path)
    try:
        rel = os.path.relpath(p, os.path.abspath(cwd or os.getcwd()))
    except ValueError:  # different drive on Windows
        return p
    parts = Path(rel).parts
    return rel if parts.count("..") <= 2 else p


def command(*parts, cwd: str | Path | None = None, **options) -> str:
    """Join a fitskit command. Path arguments are shown relative to `cwd`.

    Options with value None or False are left out; True becomes a bare flag.
    Keys use underscores and become --dashed-names.
    """
    words = ["fitskit"]
    for p in parts:
        words.append(_quote(show_path(p, cwd) if isinstance(p, Path) else str(p)))
    for key, value in options.items():
        if value is None or value is False:
            continue
        flag = "-o" if key == "out" else "--" + key.replace("_", "-")
        values = value if isinstance(value, list) else [value]  # a list repeats the option
        for v in values:
            words.append(flag)
            if v is not True:
                words.append(_quote(show_path(v, cwd) if isinstance(v, Path) else str(v)))
    return " ".join(words)
