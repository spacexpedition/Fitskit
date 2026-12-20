"""The fitskit command line (CUI). Each command is a thin wrapper over fitskit.core."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from . import __version__, core, theme
from .explain import explain_keyword
from .project import Project

app = typer.Typer(
    help="Look at, calibrate and measure FITS images. Run 'fitskit COMMAND --help' for details.",
    epilog=("Examples:  fitskit sample  (practice data)  |  fitskit gui --tutorial  |  "
            "fitskit info data.fits  |  fitskit run pipeline.yaml  |  fitskit selftest"),
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)
console = Console(theme=theme.rich_theme())
err = Console(stderr=True, theme=theme.rich_theme())

FileArg = typer.Argument(..., exists=True, dir_okay=False, readable=True, help="A FITS file.")
HduOpt = typer.Option(None, "--hdu", help="Which HDU to use (0 is the first). Default: the first one with an image.")


ExplainOpt = typer.Option(False, "--explain", help="Ask the AI helper (if on) to explain the result.")


def _fail(msg: str) -> None:
    import sys

    err.print(f"[err]Error:[/] {msg}")
    try:
        from .explain.ai import save_last_error
        save_last_error("fitskit " + " ".join(sys.argv[1:]), msg)
    except Exception:
        pass
    err.print("[dim]Tip: 'fitskit explain --last-error' explains this error.[/]")
    raise typer.Exit(1)


def _fmt(v) -> str:
    if isinstance(v, bool):
        return "T" if v else "F"
    if isinstance(v, float):
        return f"{v:.6g}"
    return str(v).strip()


def _version(value: bool):
    if value:
        console.print(f"fitskit {__version__}")
        raise typer.Exit()


# Commands that work without signing in: the sign-in commands themselves, the installer's
# self-test and the manual.
NO_SIGN_IN = {"login", "signup", "logout", "account", "reset-password", "selftest", "manual"}


@app.callback()
def main(version: bool = typer.Option(False, "--version", callback=_version, is_eager=True,
                                      help="Show the version and exit.")):
    pass


def _require_sign_in():
    """fitskit needs an account. Asks for the sign-in when a person is at the terminal."""
    import sys
    from . import auth
    if auth.current_user() is not None:
        return
    if not (sys.stdin and sys.stdin.isatty()):
        _fail("please sign in first: run 'fitskit login' (or 'fitskit signup' to create an account).")
    console.print("fitskit needs you to sign in (once; it is remembered). "
                  "No account yet? Press Ctrl+C and run [b]fitskit signup[/].")
    _do_login()


def _do_login(email: str = ""):
    from . import auth
    email = email or typer.prompt("Email")
    password = typer.prompt("Password", hide_input=True)
    try:
        user = auth.sign_in(email, password)
    except auth.AuthError as e:
        _fail(f"sign-in failed: {e}")
    console.print(f"[ok]Signed in as {user.name} ({user.email}).[/]")
    return user


@app.command(rich_help_panel="Look at files")
def info(path: Path = FileArg):
    """List the HDUs in a file and its most useful header values.

    Example: fitskit info Science/target_R_01.fits
    """
    try:
        hdus = core.list_hdus(path)
    except Exception as e:  # astropy raises many kinds for broken files
        _fail(f"could not read {path}: {e}")

    t = Table(title=f"{path.name}  ({path.stat().st_size / 1e6:.1f} MB)", title_justify="left")
    for col in ("HDU", "Name", "Type", "Size (W x H)", "Pixel type", "Cards"):
        t.add_column(col)
    for h in hdus:
        t.add_row(str(h.index), h.name, h.kind, h.size_text, h.dtype, str(len(h.header)))
    console.print(t)

    img = next((h for h in hdus if h.has_image), None)
    if img is None:
        console.print("[warn]No image data in this file.[/]")
        return
    kv = core.key_values(img.header)
    if kv:
        t = Table(title=f"Key values (HDU {img.index})", title_justify="left")
        t.add_column("Keyword", style="key")
        t.add_column("Value", style="bold")
        t.add_column("Meaning", style="dim")
        for key, value, comment in kv:
            t.add_row(key, _fmt(value), explain_keyword(key, comment) or "")
        console.print(t)
    if not any(k.startswith(("CTYPE", "CD1_", "CDELT")) for k in img.header):
        console.print("[dim]No sky coordinates (WCS) in this header yet: it has not been plate-solved.[/]")


@app.command(rich_help_panel="Look at files")
def header(
    path: Path = FileArg,
    find: Optional[str] = typer.Option(None, "--find", "-f",
                                       help="Only keywords matching this, e.g. EXP or NAXIS?"),
    hdu: Optional[int] = typer.Option(None, "--hdu", help="Which HDU (default 0)."),
    meanings: bool = typer.Option(True, "--meanings/--no-meanings", help="Show what each keyword means."),
):
    """Print the header, or search it with --find, with a meaning for each keyword.

    Example: fitskit header data.fits --find EXP
    """
    try:
        hdus = core.list_hdus(path)
    except Exception as e:
        _fail(f"could not read {path}: {e}")
    idx = hdu or 0
    if not 0 <= idx < len(hdus):
        _fail(f"HDU {idx} does not exist (file has {len(hdus)} HDUs, numbered 0 to {len(hdus) - 1})")
    hdr = hdus[idx].header

    cards = core.find_keywords(hdr, find) if find else [(c.keyword, c.value, c.comment) for c in hdr.cards]
    if find and not cards:
        _fail(f"no keyword matching '{find}' in HDU {idx}")

    t = Table(title=f"{path.name}  HDU {idx}" + (f"  matching '{find}'" if find else ""), title_justify="left")
    t.add_column("Keyword", style="key", no_wrap=True)
    t.add_column("Value", style="bold")
    t.add_column("Meaning" if meanings else "Comment", style="dim")
    for key, value, comment in cards:
        if key in ("COMMENT", "HISTORY", ""):
            t.add_row(key, "", str(value))
            continue
        note = (explain_keyword(key, comment) or "") if meanings else comment
        t.add_row(key, _fmt(value), note)
    console.print(t)


@app.command(rich_help_panel="Look at files")
def stats(
    path: Path = FileArg,
    hdu: Optional[int] = HduOpt,
    saturation: Optional[float] = typer.Option(None, "--saturation",
                                               help="Saturation level in counts. Default: from the header or pixel type."),
    explain: bool = ExplainOpt,
):
    """Min, max, mean, median, standard deviation and saturated pixels.

    Example: fitskit stats data.fits --saturation 16383
    """
    try:
        data, hdr, idx = core.load_image(path, hdu)
        s = core.image_stats(data, hdr, saturation)
        lo, hi = core.zscale_limits(data)
    except Exception as e:
        _fail(f"{path}: {e}")

    t = Table(title=f"{path.name}  HDU {idx}  ({data.shape[1]} x {data.shape[0]})", title_justify="left")
    t.add_column("Statistic", style="key")
    t.add_column("Value", style="bold", justify="right")
    t.add_row("Minimum", f"{s['min']:.6g}")
    t.add_row("Maximum", f"{s['max']:.6g}")
    t.add_row("Mean", f"{s['mean']:.6g}")
    t.add_row("Median", f"{s['median']:.6g}")
    t.add_row("Std deviation", f"{s['std']:.6g}")
    t.add_row("zscale display range", f"{lo:.6g} to {hi:.6g}")
    if s["bad_pixels"]:
        t.add_row("NaN / infinite pixels", f"{s['bad_pixels']:,}")
    if s["saturation_level"] is not None:
        pct = 100 * s["saturated_pixels"] / s["pixels"]
        style = "red" if s["saturated_pixels"] else "green"
        t.add_row(f"Saturated (>= {s['saturation_level']:.0f})",
                  f"[{style}]{s['saturated_pixels']:,} ({pct:.3f}%)[/]")
    console.print(t)
    sat = s["saturation_level"]
    if s["pixels_at_max"] >= 5 and (sat is None or s["max"] < sat):
        console.print(f"[warn]{s['pixels_at_max']:,} pixels sit exactly at the maximum ({s['max']:.6g}).[/] "
                      "That usually means the camera saturated there. "
                      f"Try 'fitskit stats {path.name} --saturation {s['max']:.6g}'.")
    if explain:
        from .explain.ai import header_summary, question_prompt
        _ai_say(question_prompt("What do these statistics say about this image? Is anything wrong?",
                                header_summary(hdr, 25), {k: v for k, v in s.items() if v is not None}))


@app.command(rich_help_panel="Look at files")
def preview(
    path: Path = FileArg,
    out: Optional[Path] = typer.Option(None, "-o", "--out", help="PNG to write. Default: next to the FITS file."),
    hdu: Optional[int] = HduOpt,
    plane: int = typer.Option(0, "--plane", help="For data cubes: which plane to show (0 is the first)."),
    scale: str = typer.Option("zscale", "--scale",
                              help="Which values map to black and white: " + ", ".join(core.SCALES) + "."),
    stretch: str = typer.Option("linear", "--stretch", help="Brightness curve: " + ", ".join(core.STRETCHES) + "."),
    cmap: str = typer.Option("gray", "--cmap", help="Colour map, e.g. " + ", ".join(core.COLORMAPS[:5]) + "."),
    vmin: Optional[float] = typer.Option(None, "--min", help="Black level, with --scale manual."),
    vmax: Optional[float] = typer.Option(None, "--max", help="White level, with --scale manual."),
    open_gui: bool = typer.Option(False, "--open", help="Also open the file in the fitskit viewer."),
):
    """Save a PNG of the image (zscale by default), the same way the viewer draws it.

    Example: fitskit preview data.fits --scale 99.5% --stretch asinh -o data.png
    """
    out = out or path.with_suffix(".png")
    if (vmin is not None or vmax is not None) and scale == "zscale":
        scale = "manual"
    try:
        written = core.save_preview(path, out, hdu=hdu, plane=plane, cmap=cmap, scale=scale,
                                    stretch=stretch, vmin=vmin, vmax=vmax)
    except Exception as e:
        _fail(f"{path}: {e}")
    console.print(f"Saved [bold]{written}[/]")
    if open_gui:
        _launch_gui([path], "single")


def _launch_gui(paths, mode, classic=False, wizard=False, tutorial=False):
    try:
        from .gui import run
    except ImportError as e:  # pragma: no cover
        _fail(f"the window app can't start: {e}")
    try:
        run(paths, mode, classic=classic, wizard=wizard, **({"tutorial": True} if tutorial else {}))
    except ImportError as e:  # e.g. a Python built without Tkinter, for --classic
        _fail(f"the window app can't start: {e}. On Windows, reinstall Python from python.org "
              "with 'tcl/tk and IDLE' ticked.")
    except Exception as e:
        if type(e).__name__ == "TclError":
            _fail(f"the viewer can't open a window here ({e}). The fitskit commands still work.")
        raise


@app.command(rich_help_panel="Look at files")
def gui(
    paths: list[Path] = typer.Argument(None, exists=True, dir_okay=False,
                                       help="FITS files to open. Give two to compare them."),
    compare: bool = typer.Option(False, "--compare", help="Show two files side by side (the default for two files)."),
    blink: bool = typer.Option(False, "--blink", help="Flick between two files to spot differences."),
    wizard: bool = typer.Option(False, "--wizard", help="Start the calibration wizard (Bias -> Flat -> Calibrate)."),
    classic: bool = typer.Option(False, "--classic", help="Use the simple Tkinter viewer from phase 1."),
    tutorial: bool = typer.Option(False, "--tutorial", help="Start the step-by-step tutorial (uses practice data)."),
):
    """Open the fitskit window app (drag FITS files onto it, or use File > Open).

    Example: fitskit gui data.fits   |   fitskit gui frame1.fits frame2.fits --blink   |   fitskit gui --tutorial
    """
    paths = paths or []
    if len(paths) > 2:
        _fail("give at most two files (the second is shown for comparison)")
    if (compare or blink) and len(paths) != 2:
        _fail("--compare and --blink need two files")
    if compare and blink:
        _fail("choose --compare or --blink, not both")
    if (wizard or tutorial) and classic:
        _fail("the wizard and tutorial are only in the new window app; leave out --classic")
    mode = "blink" if blink else "compare" if len(paths) == 2 else "single"
    if tutorial:
        _launch_gui(paths, mode, tutorial=True)
    elif wizard or classic:
        _launch_gui(paths, mode, classic=classic, wizard=wizard)
    else:
        _launch_gui(paths, mode)


@app.command(rich_help_panel="Help and setup")
def explain(
    keyword: Optional[str] = typer.Argument(None, help="A header keyword, e.g. BITPIX or EXPTIME."),
    last_error: bool = typer.Option(False, "--last-error", help="Explain the last fitskit error (needs the AI helper)."),
    ai: bool = typer.Option(False, "--ai", help="Also ask the AI helper for a longer explanation."),
):
    """Explain a header keyword (offline glossary), or the last error.

    Example: fitskit explain EXPTIME   |   fitskit explain --last-error
    """
    from .explain import ai as aimod

    if last_error:
        e = aimod.load_last_error()
        if not e:
            _fail("no fitskit error has been recorded yet")
        console.print(f"[bold]Last error[/] from [cmd]{e['command']}[/]:\n  {e['error']}")
        _ai_say(aimod.error_prompt(e["command"], e["error"]))
        return
    if not keyword:
        _fail("give a keyword (e.g. fitskit explain BITPIX) or --last-error")
    text = explain_keyword(keyword)
    if text is None and not ai:
        _fail(f"'{keyword.upper()}' is not in the glossary yet. Try 'fitskit explain {keyword.upper()} --ai', or "
              f"'fitskit header FILE --find {keyword.upper()}' to see the file's own comment for it.")
    if text:
        console.print(f"[star]{keyword.upper()}[/]: {text}")
    if ai:
        _ai_say(aimod.keyword_prompt(keyword.upper(), glossary=text))


def _ai_say(prompt: str):
    """Print the AI helper's answer, or why there isn't one. Never fails the command."""
    from .explain import ai as aimod

    settings = aimod.load_settings()
    if not aimod.enabled(settings):
        console.print("[dim]The AI helper is off. Turn it on with 'fitskit ai use ollama' (free, runs on this "
                      "computer) or 'fitskit ai use gemini' (your own free key).[/]")
        return
    with console.status(f"Asking {settings['ai']}..."):
        try:
            answer = aimod.ask(prompt, settings)
        except aimod.AIError as e:
            console.print(f"[warn]AI helper unavailable:[/] {e}")
            return
    from rich.panel import Panel
    console.print(Panel(answer, title=f"AI explanation ({settings['ai']})", subtitle="may be wrong: check it",
                        border_style="muted"))


ai_app = typer.Typer(help="The optional AI explain helper (off by default; free options only).",
                     no_args_is_help=True)
app.add_typer(ai_app, name="ai", rich_help_panel="Help and setup")


@ai_app.command("status")
def ai_status():
    """Show whether the AI helper is on and which model it uses."""
    import os

    from .explain import ai as aimod

    s = aimod.load_settings()
    console.print(f"AI helper: [bold]{s['ai']}[/]")
    console.print(f"  ollama: model {s['ollama_model']} at {s['ollama_host']}")
    console.print(f"  gemini: model {s['gemini_model']}, key in GEMINI_API_KEY: "
                  f"{'[ok]set[/]' if os.environ.get('GEMINI_API_KEY') else '[warn]not set[/]'}")
    console.print("[dim]Only text is sent (header keywords, numbers, error messages), never pixels. "
                  f"Settings file: {aimod.config_file()}[/]")


@ai_app.command("use")
def ai_use(
    provider: str = typer.Argument(..., help="off, ollama or gemini"),
    model: Optional[str] = typer.Option(None, "--model", help="Model name, e.g. llama3.2 or gemini-3.6-flash."),
    host: Optional[str] = typer.Option(None, "--host", help="Ollama address (default http://localhost:11434)."),
):
    """Turn the AI helper on (ollama or gemini) or off."""
    from .explain import ai as aimod

    provider = provider.lower()
    if provider not in aimod.PROVIDERS:
        _fail(f"choose one of: {', '.join(p for p in aimod.PROVIDERS if p != 'fake')}")
    changes = {"ai": provider}
    if model and provider == "ollama":
        changes["ollama_model"] = model
    if model and provider == "gemini":
        changes["gemini_model"] = model
    if host:
        changes["ollama_host"] = host
    aimod.save_settings(**changes)
    console.print(f"AI helper: [bold]{provider}[/]. Try it with 'fitskit ai test'.")


@ai_app.command("test")
def ai_test():
    """Send a tiny question to check the AI helper works."""
    _ai_say("In one sentence, what is a FITS file?")

# ------------------------------------------------------------- calibration --

ProjectOpt = typer.Option(None, "--project", "-p", file_okay=False,
                          help="Project folder: outputs go to its output/ folder and every step is logged "
                               "in its log.json. Default: the current folder if it has a log.json.")
SigmaOpt = typer.Option(3.0, "--sigma", help="Reject values this many standard deviations from the median.")


def _project(folder: Optional[Path]) -> Optional[Project]:
    if folder is not None:
        return Project.create(folder)
    return Project.find()


def _with_progress(label: str, fn):
    """Run fn(progress) with a Rich progress bar."""
    from rich.progress import BarColumn, Progress, TextColumn, TimeElapsedColumn

    with Progress(TextColumn("[bold]{task.description}"), BarColumn(), TextColumn("{task.percentage:>3.0f}%"),
                  TimeElapsedColumn(), console=console, transient=True) as bar:
        task = bar.add_task(label, total=1)

        def progress(done, total, msg):
            bar.update(task, completed=done, total=total, description=msg)

        return fn(progress)


def print_result(result, cmd: Optional[str] = None, project: Optional[Project] = None, explain: bool = False):
    from .pipeline import EXPLAIN

    t = Table(title=f"{result.step}: wrote {result.output}", title_justify="left")
    t.add_column("Result", style="key")
    t.add_column("Value", style="bold", justify="right")
    t.add_column("What it means", style="dim")
    for k, v in result.numbers.items():
        if isinstance(v, float):
            v = f"{v:.4g}"
        elif isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        t.add_row(k.replace("_", " "), str(v), EXPLAIN.get(k, ""))
    console.print(t)
    for w in result.warnings:
        console.print(f"[warn]Warning:[/] {w}")
    if project:
        console.print(f"[dim]Logged in {project.log_path}[/]")
    if explain:
        from .explain.ai import result_prompt
        _ai_say(result_prompt(result.step, result.numbers, result.warnings, EXPLAIN))


def _step(label, fn):
    try:
        return _with_progress(label, fn)
    except (ValueError, FileNotFoundError) as e:
        _fail(str(e))


@app.command(rich_help_panel="Calibrate")
def bias(
    inputs: list[str] = typer.Argument(..., help="Bias frames: a folder, a wildcard like Bias/*.fits, or files."),
    out: Optional[Path] = typer.Option(None, "-o", "--out", help="Master bias to write. Default: master_bias.fits "
                                       "(in the project's output/ folder if there is a project)."),
    sigma: float = SigmaOpt,
    project: Optional[Path] = ProjectOpt,
    explain: bool = ExplainOpt,
):
    """Combine bias frames into a master bias.

    Example: fitskit bias Bias -p night
    """
    from .pipeline import run_bias

    proj = _project(project)
    result, cmd = _step("Master bias", lambda pr: run_bias(inputs, out, proj, sigma, pr))
    print_result(result, cmd, proj, explain)


@app.command(rich_help_panel="Calibrate")
def flat(
    inputs: list[str] = typer.Argument(..., help="Flat frames: a folder, a wildcard like Flat/*.fits, or files."),
    bias_file: Optional[Path] = typer.Option(None, "--bias", exists=True, dir_okay=False,
                                             help="Master bias to subtract. Default: the project's latest."),
    out: Optional[Path] = typer.Option(None, "-o", "--out", help="Master flat to write. Default: master_flat.fits."),
    sigma: float = SigmaOpt,
    project: Optional[Path] = ProjectOpt,
    explain: bool = ExplainOpt,
):
    """Combine flat frames into a master flat (normalised so its median is 1).

    Example: fitskit flat Flat -p night
    """
    from .pipeline import run_flat

    proj = _project(project)
    if bias_file is None and (proj is None or proj.latest("bias") is None):
        console.print("[warn]No master bias given (--bias) and none in a project: the flat will keep the bias level.[/]")
    result, cmd = _step("Master flat", lambda pr: run_flat(inputs, bias_file, out, proj, sigma, pr))
    print_result(result, cmd, proj, explain)


@app.command(rich_help_panel="Calibrate")
def calibrate(
    inputs: list[str] = typer.Argument(..., help="Science frames: files, a wildcard or a folder."),
    bias_file: Optional[Path] = typer.Option(None, "--bias", exists=True, dir_okay=False,
                                             help="Master bias. Default: the project's latest."),
    flat_file: Optional[Path] = typer.Option(None, "--flat", exists=True, dir_okay=False,
                                             help="Master flat. Default: the project's latest."),
    out: Optional[Path] = typer.Option(None, "-o", "--out", help="Output file (one input only). "
                                       "Default: NAME_cal.fits, in the project's output/ folder if there is one."),
    project: Optional[Path] = ProjectOpt,
    explain: bool = ExplainOpt,
):
    """Remove the bias and divide by the flat: science frame -> calibrated frame.

    Example: fitskit calibrate Science -p night
    """
    from .core.calibrate import expand_inputs
    from .pipeline import run_calibrate

    proj = _project(project)
    try:
        files = expand_inputs(inputs)
    except FileNotFoundError as e:
        _fail(str(e))
    if out and len(files) > 1:
        _fail("-o works with one input file; leave it out to name each NAME_cal.fits")
    b = bias_file or (proj.latest("bias") if proj else None)
    f = flat_file or (proj.latest("flat") if proj else None)
    if b is None and f is None:
        _fail("no master bias or flat: give --bias and/or --flat, or run 'fitskit bias' and 'fitskit flat' "
              "in a project first")
    for science in files:
        result, cmd = _step(f"Calibrating {science.name}",
                            lambda pr, s=science: run_calibrate(s, b, f, out, proj, pr))
        print_result(result, cmd, proj, explain)


@app.command(rich_help_panel="Calibrate")
def wizard(project: Optional[Path] = typer.Option(None, "--project", "-p", file_okay=False,
                                                  help="Project folder to use (asked if not given).")):
    """Step-by-step questions that take you from raw frames to calibrated ones.

    Example: fitskit wizard -p night
    """
    from .wizard import QuestionaryAsker, run_wizard

    try:
        run_wizard(QuestionaryAsker(), console, project)
    except KeyboardInterrupt:
        console.print("\n[warn]Wizard stopped. Anything finished so far is saved.[/]")
        raise typer.Exit(1)


if __name__ == "__main__":
    app()


# ------------------------------------------------------------- Phase 3 --

def _parse_pairs(values: Optional[list[str]], what: str) -> Optional[list[tuple[float, float]]]:
    """'x,y' strings -> [(x, y)]."""
    if not values:
        return None
    pairs = []
    for v in values:
        try:
            a, b = (float(t) for t in v.replace(" ", "").split(","))
        except ValueError:
            _fail(f"{what} should look like \"12.5,40\" (two numbers with a comma), not \"{v}\"")
        pairs.append((a, b))
    return pairs


@app.command(rich_help_panel="Measure")
def clean(
    inputs: list[str] = typer.Argument(..., help="Calibrated frames: files, a wildcard or a folder."),
    out: Optional[Path] = typer.Option(None, "-o", "--out", help="Output file (one input only). "
                                       "Default: NAME_clean.fits."),
    readnoise: Optional[float] = typer.Option(None, "--readnoise", help="Read noise in ADU. Default: what "
                                              "'fitskit bias' measured in this project, else the header, else 10."),
    project: Optional[Path] = ProjectOpt,
    explain: bool = ExplainOpt,
):
    """Remove cosmic rays and hot pixels (L.A.Cosmic): calibrated frame -> NAME_clean.fits.

    Example: fitskit clean night/output/*_cal.fits -p night
    """
    from .core.calibrate import expand_inputs
    from .pipeline import run_clean

    proj = _project(project)
    try:
        files = expand_inputs(inputs)
    except FileNotFoundError as e:
        _fail(str(e))
    if out and len(files) > 1:
        _fail("-o works with one input file; leave it out to name each NAME_clean.fits")
    for science in files:
        result, cmd = _step(f"Cleaning {science.name}",
                            lambda pr, s=science: run_clean(s, out, proj, readnoise, pr))
        print_result(result, cmd, proj, explain)


@app.command(rich_help_panel="Measure")
def solve(
    inputs: list[str] = typer.Argument(..., help="Frames to plate solve: files, a wildcard or a folder."),
    out: Optional[Path] = typer.Option(None, "-o", "--out", help="Output file (one input only). "
                                       "Default: NAME_wcs.fits."),
    project: Optional[Path] = ProjectOpt,
    explain: bool = ExplainOpt,
):
    """Work out where the frame points on the sky (astrometry.net). Writes NAME_wcs.fits.

    Only a list of star positions is sent, never the image. Needs your own free key from
    nova.astrometry.net in the ASTROMETRY_NET_API_KEY environment variable.

    Example: fitskit solve night/output/target_R_01_cal_clean.fits -p night
    """
    from .core.calibrate import expand_inputs
    from .core.solve import KEY_ENV
    from .pipeline import run_solve
    import os

    if not os.environ.get(KEY_ENV):
        _fail(f"plate solving needs your own free astrometry.net key. Get one at "
              f"https://nova.astrometry.net (sign in, then 'API'), then set it, e.g. on Windows: "
              f"setx {KEY_ENV} yourkey  (open a new terminal afterwards). The key is never saved by fitskit.")
    proj = _project(project)
    try:
        files = expand_inputs(inputs)
    except FileNotFoundError as e:
        _fail(str(e))
    if out and len(files) > 1:
        _fail("-o works with one input file; leave it out to name each NAME_wcs.fits")
    for science in files:
        result, cmd = _step(f"Solving {science.name}", lambda pr, s=science: run_solve(s, out, proj, progress=pr))
        print_result(result, cmd, proj, explain)


@app.command(rich_help_panel="Measure")
def align(
    inputs: list[str] = typer.Argument(..., help="Two or more frames: files, a wildcard or a folder."),
    reference: Optional[Path] = typer.Option(None, "--reference", "--ref", exists=True, dir_okay=False,
                                             help="Frame to line the others up with. Default: the first."),
    project: Optional[Path] = ProjectOpt,
    explain: bool = ExplainOpt,
):
    """Line frames up on the same stars (shift + rotate). Writes NAME_aligned.fits for each.

    Example: fitskit align night/output/*_clean.fits -p night
    """
    from .pipeline import run_align

    proj = _project(project)
    results, cmd = _step("Aligning", lambda pr: run_align(inputs, reference, proj, pr))
    for r in results:
        print_result(r, cmd, proj, explain)


@app.command(rich_help_panel="Measure")
def phot(
    inputs: list[str] = typer.Argument(..., help="Frames to measure: files, a wildcard or a folder."),
    xy: Optional[list[str]] = typer.Option(None, "--xy", help="Star pixel position \"x,y\" (as shown in the "
                                           "viewer's status bar). Repeat for more stars."),
    radec: Optional[list[str]] = typer.Option(None, "--radec", help="Star sky position \"ra,dec\" in degrees "
                                              "(needs a solved frame). Repeat for more stars."),
    radius: Optional[float] = typer.Option(None, "--radius", help="Aperture radius in pixels. Default: 2 x FWHM."),
    gain: float = typer.Option(1.0, "--gain", help="Electrons per ADU (for the error bars)."),
    out: Optional[Path] = typer.Option(None, "-o", "--out", help="CSV to write. Default: photometry.csv."),
    project: Optional[Path] = ProjectOpt,
    explain: bool = ExplainOpt,
):
    """Measure star brightness (aperture photometry) and write a CSV; many frames = a light curve.

    Example: fitskit phot night/output/*_aligned.fits --xy "256,250" --xy "180,320" -p night
    """
    from .pipeline import run_phot

    pos = _parse_pairs(xy, "--xy")
    sky = _parse_pairs(radec, "--radec")
    if not pos and not sky:
        _fail("say which stars to measure with --xy \"x,y\" (pixels) or --radec \"ra,dec\" (degrees)")
    if pos and sky:
        _fail("use either --xy or --radec, not both")
    proj = _project(project)
    result, cmd = _step("Photometry", lambda pr: run_phot(inputs, pos, sky, out, radius, gain, proj, pr))
    print_result(result, cmd, proj, explain)
    from .core.phot import read_csv

    t = Table(title="Measurements (first 20 rows; all are in the CSV)", title_justify="left")
    cols = [("file", None), ("star", None), ("x", 1), ("y", 1), ("mag", 3), ("mag_err", 3), ("snr", 1),
            ("fwhm", 2), ("flag", None)]
    for c, _ in cols:
        t.add_column(c, no_wrap=c not in ("file", "flag"), min_width=10 if c in ("file", "flag") else None,
                     overflow="fold")
    for row in read_csv(result.output)[:20]:
        t.add_row(*(row[c] if d is None else (f"{float(row[c]):.{d}f}" if row[c] not in ("", None) else "")
                    for c, d in cols))
    console.print(t)


@app.command(rich_help_panel="Measure")
def calmag(
    inputs: list[str] = typer.Argument(..., help="Frames to measure: files, a wildcard or a folder."),
    ref: Optional[Path] = typer.Option(None, "--ref", help="CSV of stars with known magnitudes: columns "
                                       "name, ra, dec (or x, y), mag, and optionally mag_err."),
    catalog: bool = typer.Option(False, "--catalog", help="Use the APASS catalogue online instead "
                                 "(needs a solved frame; only the field's centre and size are sent)."),
    band: Optional[str] = typer.Option(None, "--band", help="Catalogue band: B, V, R, I, g, r or i. "
                                       "Default: from the FILTER keyword."),
    xy: Optional[list[str]] = typer.Option(None, "--xy", help="Target star pixel position \"x,y\". Repeat for more."),
    radec: Optional[list[str]] = typer.Option(None, "--radec", help="Target star sky position \"ra,dec\" "
                                              "in degrees. Repeat for more."),
    radius: Optional[float] = typer.Option(None, "--radius", help="Aperture radius in pixels. Default: 2 x FWHM."),
    gain: float = typer.Option(1.0, "--gain", help="Electrons per ADU (for the error bars)."),
    out: Optional[Path] = typer.Option(None, "-o", "--out", help="CSV to write. Default: magnitudes.csv."),
    project: Optional[Path] = ProjectOpt,
    explain: bool = ExplainOpt,
):
    """Real magnitudes: compare with stars of known brightness to find the zero point.

    Reference stars come from your own list (--ref) or the APASS catalogue (--catalog).
    Stars that disagree with the others are left out, and each magnitude gets an error bar.

    Example: fitskit calmag night/output/*_aligned.fits --ref references.csv --xy "256,250" -p night
    """
    from .pipeline import run_calmag

    if bool(ref) == bool(catalog):
        _fail("give either --ref stars.csv (your own list of known stars) or --catalog (APASS online)")
    if band and band not in ("B", "V", "R", "I", "g", "r", "i"):
        _fail("--band must be one of B, V, R, I, g, r, i")
    pos = _parse_pairs(xy, "--xy")
    sky = _parse_pairs(radec, "--radec")
    if pos and sky:
        _fail("use either --xy or --radec, not both")
    if ref and not ref.exists():
        _fail(f"{ref} not found")
    proj = _project(project)
    result, cmd = _step("Real magnitudes", lambda pr: run_calmag(inputs, ref, catalog, band, pos, sky, out, radius,
                                                                 gain, proj, pr))
    print_result(result, cmd, proj, explain)
    from .core.phot import read_csv

    rows = read_csv(result.output)
    t = Table(title="Zero point per frame", title_justify="left")
    for c in ("file", "zero point", "error", "stars used"):
        t.add_column(c, overflow="fold")
    seen = set()
    for r in rows:
        if r["file"] not in seen:
            seen.add(r["file"])
            t.add_row(r["file"], *( (f"{float(r[c]):.3f}" if r[c] else "-") for c in ("zero_point", "zp_err")),
                      r["n_ref"])
    console.print(t)
    targets = [r for r in rows if r["role"] == "target"]
    if targets:
        t = Table(title="Targets (all rows are in the CSV)", title_justify="left")
        for c in ("file", "star", "x", "y", "mag", "mag_err", "flag"):
            t.add_column(c, overflow="fold")
        for r in targets[:30]:
            t.add_row(r["file"], r["star"], f"{float(r['x']):.1f}", f"{float(r['y']):.1f}",
                      f"{float(r['mag']):.3f}" if r["mag"] else "-", f"{float(r['mag_err']):.3f}" if r["mag_err"] else "-",
                      r["flag"])
        console.print(t)


def _run_progress(label, fn):
    return _step(label, fn)


@app.command(rich_help_panel="Whole pipelines")
def run(
    config: Path = typer.Argument(..., exists=True, dir_okay=False, help="A pipeline.yaml file."),
    science: Optional[list[str]] = typer.Option(None, "--science", help="Use these science frames instead."),
    project: Optional[Path] = typer.Option(None, "--project", "-p", file_okay=False,
                                           help="Project folder to use instead of the one in the file."),
):
    """Run a whole pipeline (bias, flat, calibrate, clean, solve, align, phot) from a YAML file.

    Example: fitskit sample practice ; cd practice ; fitskit run pipeline.yaml
    """
    from .runner import load_config, run_config

    try:
        cfg = load_config(config)
        done, proj = run_config(cfg, config.resolve().parent, _run_progress, science_override=science,
                                project_override=project)
    except (ValueError, FileNotFoundError) as e:
        _fail(str(e))
    _summary(done, proj)


def _summary(done, proj):
    t = Table(title=f"Pipeline finished: {len(done)} step(s)", title_justify="left")
    t.add_column("Step", style="key")
    t.add_column("Wrote")
    t.add_column("Warnings", style="warn")
    for result, _cmd in done:
        t.add_row(result.step, str(result.output), str(len(result.warnings)) if result.warnings else "")
    console.print(t)
    console.print(f"[dim]Everything is logged in {proj.log_path}[/]")


@app.command(rich_help_panel="Whole pipelines")
def replay(
    log: Path = typer.Argument(..., exists=True, help="A project's log.json (or the project folder)."),
    science: Optional[list[str]] = typer.Option(None, "--science", help="Run the same steps on these frames."),
    project: Optional[Path] = typer.Option(None, "--project", "-p", file_okay=False,
                                           help="Write to this project folder (default: a new '<name>_replay')."),
    save: Optional[Path] = typer.Option(None, "--save", help="Only write the steps as a pipeline.yaml; run nothing."),
):
    """Repeat the steps recorded in a project's log.json, e.g. on another night's frames.

    Example: fitskit replay night/log.json --science tomorrow/*.fits   |   fitskit replay night --save pipeline.yaml
    """
    from .runner import config_from_log, run_config, write_config

    folder = log if log.is_dir() else log.parent
    try:
        src = Project(folder)
        if not src.log_path.is_file():
            raise FileNotFoundError(f"no log.json in {folder}")
        cfg = config_from_log(src, relative_to=Path.cwd() if save is None else save.resolve().parent)
    except (ValueError, FileNotFoundError) as e:
        _fail(str(e))
    if save:
        write_config(cfg, save)
        console.print(f"Wrote {save}. Run it with: fitskit run {save}")
        return
    target = project or folder.parent / f"{folder.name}_replay"
    try:
        done, proj = run_config(cfg, Path.cwd(), _run_progress, science_override=science, project_override=target)
    except (ValueError, FileNotFoundError) as e:
        _fail(str(e))
    _summary(done, proj)


# ------------------------------------------------------------- Phase 4 --

@app.command(rich_help_panel="Help and setup")
def sample(
    folder: Path = typer.Argument(Path("fitskit_sample"), file_okay=False,
                                  help="Where to put the practice data (made if needed)."),
    url: Optional[str] = typer.Option(None, "--url", help="Download a zip of real frames from this address "
                                      "instead (e.g. one your workshop organiser shared)."),
    frames: int = typer.Option(6, "--frames", min=2, max=50, help="How many science frames to make."),
):
    """Make practice data: a small made-up night (bias, flats, a variable star). Works offline.

    Example: fitskit sample practice   |   fitskit sample real --url https://example.org/workshop.zip
    """
    if url:
        from .sample import download_sample
        try:
            with console.status(f"Downloading {url}..."):
                files = download_sample(url, folder)
        except ValueError as e:
            _fail(str(e))
        console.print(f"Unpacked {len(files)} files into [bold]{folder}[/]")
        return
    from .sample import make_sample_night

    with console.status("Making practice frames..."):
        s = make_sample_night(folder, n_science=frames)
    console.print(f"Practice night written to [bold]{folder}[/]: {s['bias']} bias, {s['flat']} flats, "
                  f"{s['science']} science frames.")
    console.print(f"Read [bold]{folder / 'README.txt'}[/] for what to look for, or try:\n"
                  f"  cd {folder}\n  fitskit run pipeline.yaml")


@app.command(rich_help_panel="Account")
def signup():
    """Create a fitskit account (name, email, password). New users start here.

    Example: fitskit signup
    """
    from . import auth
    name = typer.prompt("Your name")
    email = typer.prompt("Email")
    password = typer.prompt(f"Password (at least {auth.MIN_PASSWORD} characters)", hide_input=True,
                            confirmation_prompt="Password again")
    try:
        user = auth.sign_up(name, email, password)
    except auth.AuthError as e:
        _fail(f"couldn't create the account: {e}")
    if user is None:
        console.print(f"[ok]Account created.[/] We've emailed a confirmation link to {email}. "
                      "Open it (check the spam folder too), then run [b]fitskit login[/].")
    else:
        console.print(f"[ok]Account created; signed in as {user.email}.[/]")


@app.command(rich_help_panel="Account")
def login(email: str = typer.Option("", "--email", "-e", help="Your email (asked if left out).")):
    """Sign in with your fitskit account (needed to use fitskit; remembered on this computer).

    Example: fitskit login
    """
    from . import auth
    user = auth.current_user()
    if user is not None:
        console.print(f"Already signed in as {user.email}. Use 'fitskit logout' to switch accounts.")
        return
    _do_login(email)


@app.command("reset-password", rich_help_panel="Account")
def reset_password(email: str = typer.Argument(..., help="The email of your fitskit account.")):
    """Forgot your password? Emails you a link to choose a new one.

    Example: fitskit reset-password you@example.com
    """
    from . import auth
    try:
        auth.reset_password(email)
    except auth.AuthError as e:
        _fail(str(e))
    console.print(f"If {email} has an account, a link to choose a new password is on its way.")


@app.command(rich_help_panel="Account")
def logout():
    """Sign out on this computer. fitskit asks you to sign in again next time.

    Example: fitskit logout
    """
    from . import auth
    console.print("Signed out." if auth.logout() else "Nobody was signed in.")


@app.command(rich_help_panel="Account")
def account():
    """Show who is signed in, and until when.

    Example: fitskit account
    """
    import datetime
    from . import auth
    user = auth.current_user()
    if user is None:
        console.print("Not signed in. Run 'fitskit login'.")
        raise typer.Exit(1)
    until = datetime.datetime.fromtimestamp(user.expires).strftime("%Y-%m-%d %H:%M")
    console.print(f"Signed in as [b]{user.name}[/] ({user.email}), until {until}.")


@app.command(rich_help_panel="Help and setup")
def manual(show_path: bool = typer.Option(False, "--path", help="Only print where the manual file is.")):
    """Open the user manual (every command and menu, in plain words) in your web browser.

    Example: fitskit manual
    """
    from . import manual as m
    if show_path:
        console.print(str(m.path()))
        return
    try:
        p = m.open_manual()
    except FileNotFoundError as e:
        _fail(str(e))
    console.print(f"Opened the user manual: {p}")


@app.command(rich_help_panel="Help and setup")
def selftest(
    gui: bool = typer.Option(True, "--gui/--no-gui", help="Also test the window app (runs hidden)."),
    keep: Optional[Path] = typer.Option(None, "--keep", file_okay=False,
                                        help="Keep the test files in this folder instead of deleting them."),
):
    """Check this installation end to end with practice data (no network or keys needed).

    Example: fitskit selftest   |   fitskit selftest --no-gui
    """
    from .selftest import run_selftest

    def report(c):
        mark = "[ok]PASS[/]" if c.ok else "[err]FAIL[/]"
        console.print(f"{mark} {c.name} [dim]({c.seconds:.1f} s)[/]  {c.detail}")

    console.print(f"fitskit {__version__} self-test")
    checks = run_selftest(gui=gui, folder=keep, report=report)
    failed = [c for c in checks if not c.ok]
    if failed:
        console.print(f"[err]{len(failed)} of {len(checks)} checks failed.[/] Set FITSKIT_DEBUG=1 for details.")
        raise typer.Exit(1)
    console.print(f"[ok]All {len(checks)} checks passed.[/]")


# ------------------------------------------------------------- Phase 5 --

@app.command(rich_help_panel="Help and setup")
def workshop(
    folder: Path = typer.Argument(Path("fitskit_workshop"), file_okay=False,
                                  help="Where to put the workshop notebooks and practice data."),
    solutions: bool = typer.Option(False, "--solutions", help="Also copy the solutions (for instructors)."),
):
    """Set up the 6-module workshop: Jupyter notebooks, cheat sheet, slides and practice data.

    Example: fitskit workshop my_workshop ; cd my_workshop ; jupyter lab
    """
    from .workshop import setup

    with console.status("Copying the workshop and making the practice data..."):
        written = setup(folder, solutions=solutions)
    nbs = sorted(p.name for p in written if p.suffix == ".ipynb" and p.parent == folder)
    console.print(f"Workshop ready in [bold]{folder}[/]: {len(nbs)} notebooks"
                  + (" + solutions" if solutions else "") + ", cheatsheet.md, README.md, practice data.")
    for n in nbs:
        console.print(f"  {n}")
    console.print(f"Open them with:  cd {folder}  then  jupyter lab   (install it with: pip install jupyterlab)")


# ---------------------------------------------------------- sign-in check --
# Every command except those in NO_SIGN_IN first checks for a signed-in account. It is added to
# the commands themselves (not the group callback), so "--help" still works without signing in.

def _needs_sign_in(fn):
    import functools

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        _require_sign_in()
        return fn(*args, **kwargs)
    return wrapper


for _typer in (app, ai_app):
    for _cmd in _typer.registered_commands:
        _name = _cmd.name or _cmd.callback.__name__.replace("_", "-")
        if _name not in NO_SIGN_IN:
            _cmd.callback = _needs_sign_in(_cmd.callback)
