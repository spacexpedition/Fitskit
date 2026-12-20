"""A project is one working folder shared by the CLI and the GUI.

    my_night/
      raw/         put your own frames here if you like (fitskit never changes them)
      output/      everything fitskit makes: master_bias.fits, master_flat.fits, *_cal.fits
      log.json     every step run, with its inputs, settings, results and matching command

Either interface can open the same folder and carry on where the other stopped,
and `fitskit replay log.json` (phase 3) will re-run a session on new frames.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from . import __version__

LOG_NAME = "log.json"


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Project:
    def __init__(self, folder: str | Path):
        self.folder = Path(folder)
        self.raw = self.folder / "raw"
        self.output = self.folder / "output"
        self.log_path = self.folder / LOG_NAME

    # ---------------------------------------------------------------- open --
    @classmethod
    def create(cls, folder: str | Path) -> "Project":
        """Open a project folder, making it (and raw/, output/, log.json) if needed."""
        p = cls(folder)
        p.raw.mkdir(parents=True, exist_ok=True)
        p.output.mkdir(parents=True, exist_ok=True)
        if not p.log_path.exists():
            p._save({"fitskit": __version__, "created": _now(), "steps": []})
        return p

    @classmethod
    def find(cls, start: str | Path | None = None) -> "Project | None":
        """The project in `start` (default: the current folder), if it has a log.json."""
        folder = Path(start or os.getcwd())
        return cls(folder) if (folder / LOG_NAME).is_file() else None

    # ----------------------------------------------------------------- log --
    def load(self) -> dict:
        try:
            return json.loads(self.log_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"fitskit": __version__, "created": _now(), "steps": []}
        except json.JSONDecodeError as e:
            raise ValueError(f"{self.log_path} is damaged and can't be read ({e})") from e

    def _save(self, log: dict):
        self.folder.mkdir(parents=True, exist_ok=True)
        tmp = self.log_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(log, indent=2), encoding="utf-8")
        os.replace(tmp, self.log_path)  # never leave a half-written log behind

    @property
    def steps(self) -> list[dict]:
        return self.load().get("steps", [])

    def rel(self, path: str | Path) -> str:
        """A path relative to the project folder when inside it, so projects can be moved."""
        p = Path(os.path.abspath(path))  # abspath, not resolve: keep the path the learner knows
        try:
            return p.relative_to(os.path.abspath(self.folder)).as_posix()
        except ValueError:
            return str(p)

    def resolve(self, stored: str) -> Path:
        p = Path(stored)
        return p if p.is_absolute() else self.folder / p

    def add_step(self, result, command: str, seconds: float | None = None, source: str = "cli") -> dict:
        """Record a finished step (a core StepResult) with the command that reproduces it."""
        d = result.to_dict()
        entry = {
            "step": d["step"],
            "time": _now(),
            "source": source,  # "cli", "gui" or "wizard"
            "command": command,
            "inputs": [self.rel(p) for p in d["inputs"]],
            "output": self.rel(d["output"]),
            "settings": {k: (self.rel(v) if isinstance(v, str) and k in ("bias", "flat", "ref") else v)
                         for k, v in d["settings"].items()},
            "results": d["numbers"],
            "warnings": d["warnings"],
        }
        if seconds is not None:
            entry["seconds"] = round(seconds, 2)
        log = self.load()
        log.setdefault("steps", []).append(entry)
        log["fitskit"] = __version__
        self._save(log)
        return entry

    def latest(self, step: str) -> Path | None:
        """Output of the most recent step of this kind whose file still exists."""
        for entry in reversed(self.steps):
            if entry.get("step") == step:
                p = self.resolve(entry["output"])
                if p.exists():
                    return p
        return None
