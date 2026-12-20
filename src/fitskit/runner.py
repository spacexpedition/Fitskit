"""Whole pipelines from one file: `fitskit run pipeline.yaml` and `fitskit replay log.json`.

pipeline.yaml (paths are relative to the yaml file):

    project: my_night              # where output/ and log.json go
    bias: ../pranav/Filter/Bias    # a folder, a wildcard, a file, or a list of them
    flat: ../pranav/Filter/Flat
    science: ../pranav/Filter/Data
    clean: true                    # or: {readnoise: 10}
    solve: false                   # needs your ASTROMETRY_NET_API_KEY
    align: false
    phot:
      xy: [[999.6, 1104.3]]        # pixel positions, or
      radec: []                    # sky positions in degrees (needs solve)
      radius: null                 # aperture radius in pixels; null = 2 x FWHM
    calmag:                        # real magnitudes (optional)
      ref: references.csv          # stars with known magnitudes, or
      catalog: false               # true = APASS online (needs solved frames), with
      band: R                      # the catalogue band (default: from the FILTER keyword)
      xy: [[999.6, 1104.3]]        # target stars, or radec: [...]
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Optional

import yaml

from . import pipeline
from .project import Project

STEP_ORDER = ["bias", "flat", "calibrate", "clean", "solve", "align", "phot", "calmag"]
HEADER = ("# fitskit pipeline. Run it with:  fitskit run {name}\n"
          "# Paths are relative to this file. Set a step to false to skip it.\n")


def _as_list(v) -> list[str]:
    if v in (None, False, ""):
        return []
    return [str(x) for x in (v if isinstance(v, list) else [v])]


def load_config(path: str | Path) -> dict:
    path = Path(path)
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise ValueError(f"{path.name} is not valid YAML: {e}") from e
    if not isinstance(cfg, dict):
        raise ValueError(f"{path.name} should be a list of settings like 'bias: Bias/'")
    unknown = set(cfg) - {"project", "bias", "flat", "science", "clean", "solve", "align", "phot", "calmag"}
    if unknown:
        raise ValueError(f"{path.name}: unknown setting(s) {', '.join(sorted(unknown))}")
    return cfg


def run_config(cfg: dict, base: Path, run_step: Optional[Callable] = None, science_override=None,
               project_override: Path | None = None, source: str = "run", solver=None,
               query=None):
    """Run every step the config asks for, in order. Returns [(result, command)].

    run_step(label, fn) runs fn(progress) and returns its value; the CLI passes one that
    draws a progress bar. Each step is logged in the project like a single command would be.
    """
    run_step = run_step or (lambda label, fn: fn(None))
    base = Path(base)

    def rel(p):
        q = Path(p)
        return str(q if q.is_absolute() else base / q)

    project = Project.create(project_override or base / str(cfg.get("project", "fitskit_project")))
    done = []

    def record(out):
        pairs = out if isinstance(out, list) else [out]
        done.extend(pairs)
        return pairs

    bias = [rel(p) for p in _as_list(cfg.get("bias"))]
    flat = [rel(p) for p in _as_list(cfg.get("flat"))]
    science = science_override or [rel(p) for p in _as_list(cfg.get("science"))]
    if not science:
        raise ValueError("the pipeline needs 'science:' frames")

    if bias:
        record(run_step("Master bias", lambda pr: pipeline.run_bias(bias, project=project, progress=pr, source=source)))
    if flat:
        record(run_step("Master flat", lambda pr: pipeline.run_flat(flat, project=project, progress=pr, source=source)))

    from .core.calibrate import expand_inputs
    frames = expand_inputs(science)
    if project.latest("bias") or project.latest("flat"):
        frames = [record(run_step(f"Calibrating {f.name}", lambda pr, f=f: pipeline.run_calibrate(
            f, project=project, progress=pr, source=source)))[0][0].output for f in frames]

    clean = cfg.get("clean")
    if clean:
        rn = clean.get("readnoise") if isinstance(clean, dict) else None
        frames = [record(run_step(f"Cleaning {f.name}", lambda pr, f=f: pipeline.run_clean(
            f, project=project, readnoise=rn, progress=pr, source=source)))[0][0].output for f in frames]

    if cfg.get("solve"):
        frames = [record(run_step(f"Solving {f.name}", lambda pr, f=f: pipeline.run_solve(
            f, project=project, solver=solver, progress=pr, source=source)))[0][0].output for f in frames]

    if cfg.get("align") and len(frames) > 1:
        results, cmd = run_step("Aligning", lambda pr: pipeline.run_align(frames, project=project, progress=pr,
                                                                          source=source))
        done.extend((r, cmd) for r in results)
        frames = [r.output for r in results]

    phot = cfg.get("phot")
    if phot:
        xy = [tuple(map(float, p)) for p in phot.get("xy") or []]
        radec = [tuple(map(float, p)) for p in phot.get("radec") or []]
        if not xy and not radec:
            raise ValueError("phot: give 'xy' (pixel positions) or 'radec' (sky positions)")
        record(run_step("Photometry", lambda pr: pipeline.run_phot(
            frames, xy=xy or None, radec=radec or None, radius=phot.get("radius"), gain=float(phot.get("gain", 1.0)),
            out=project.output / str(phot.get("out", "photometry.csv")), project=project, progress=pr,
            source=source)))

    cm = cfg.get("calmag")
    if cm:
        xy = [tuple(map(float, p)) for p in cm.get("xy") or []]
        radec = [tuple(map(float, p)) for p in cm.get("radec") or []]
        record(run_step("Real magnitudes", lambda pr: pipeline.run_calmag(
            frames, ref=rel(cm["ref"]) if cm.get("ref") else None, catalog=bool(cm.get("catalog")),
            band=cm.get("band"), xy=xy or None, radec=radec or None, radius=cm.get("radius"),
            gain=float(cm.get("gain", 1.0)), out=project.output / str(cm.get("out", "magnitudes.csv")),
            project=project, progress=pr, source=source, query=query)))
    return done, project


def config_from_log(project: Project, relative_to: Path | None = None) -> dict:
    """Turn a project's log.json into a pipeline config that repeats the same steps."""
    relative_to = Path(relative_to or project.folder)
    steps = project.steps
    if not steps:
        raise ValueError(f"{project.log_path} has no steps yet")

    def rel(stored: str) -> str:
        p = project.resolve(stored)
        try:
            return Path(os.path.relpath(os.path.abspath(p), os.path.abspath(relative_to))).as_posix()
        except ValueError:
            return str(p)

    def last(kind):
        return next((s for s in reversed(steps) if s.get("step") == kind), None)

    def rel_dir(p: Path) -> str:
        try:
            return Path(os.path.relpath(os.path.abspath(p), os.path.abspath(relative_to))).as_posix()
        except ValueError:
            return str(Path(os.path.abspath(p)))

    def folder_or_files(stored: list[str]):
        """A folder when the step used every frame in it, else the list of files."""
        files = [project.resolve(p) for p in stored]
        parents = {os.path.abspath(f.parent) for f in files}
        if len(parents) == 1:
            from .core.calibrate import expand_inputs
            parent = files[0].parent
            try:
                same = {os.path.abspath(f) for f in expand_inputs([parent])} == {os.path.abspath(f) for f in files}
            except (FileNotFoundError, ValueError):
                same = False
            if same:
                return rel_dir(parent)
        return [rel(p) for p in stored]

    cfg: dict = {"project": rel_dir(project.folder)}
    for kind in ("bias", "flat"):
        s = last(kind)
        if s:
            cfg[kind] = folder_or_files(s["inputs"])
    cal = [s for s in steps if s.get("step") == "calibrate"]
    first_inputs = [p for s in cal for p in s["inputs"]]
    if not first_inputs:
        first = next((s for s in steps if s.get("step") in ("clean", "solve", "phot")), None)
        first_inputs = first["inputs"] if first else []
    seen = []
    for p in first_inputs:
        if p not in seen:
            seen.append(p)
    cfg["science"] = [rel(p) for p in seen]
    s = last("clean")
    cfg["clean"] = {"readnoise": s["settings"].get("readnoise")} if s else False
    cfg["solve"] = bool(last("solve"))
    cfg["align"] = bool(last("align"))
    s = last("phot")
    if s:
        st = s["settings"]
        cfg["phot"] = {k: v for k, v in (("xy", st.get("xy")), ("radec", st.get("radec")),
                                          ("radius", st.get("radius")), ("gain", st.get("gain", 1.0))) if v}
    else:
        cfg["phot"] = False
    s = last("calmag")
    if s:
        st = s["settings"]
        cfg["calmag"] = {k: v for k, v in (("ref", rel(st["ref"]) if st.get("ref") else None),
                                            ("catalog", st.get("catalog")), ("band", st.get("band")),
                                            ("xy", st.get("xy")), ("radec", st.get("radec")),
                                            ("radius", st.get("radius")), ("gain", st.get("gain", 1.0))) if v}
    return cfg


def write_config(cfg: dict, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = HEADER.format(name=path.name) + yaml.safe_dump(cfg, sort_keys=False, default_flow_style=None)
    path.write_text(text, encoding="utf-8")
    return path
