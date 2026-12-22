"""Builds the fitskit user manual: src/fitskit/manual/index.html (+ img/).

    python tools/build_manual.py

Edit the plain-language text here, not the HTML. The window app's menus and every terminal
command (with all its options) are read from the code, so nothing can be left out;
tests/test_manual.py checks that every menu item and command has an explanation here.
"""

from __future__ import annotations

import html
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

OUT = ROOT / "src" / "fitskit" / "manual"
SHOTS = {  # screenshot in docs/screenshots -> name in the manual
    "gui_1_welcome_light.png": "welcome.jpg",
    "gui_2_image_light.png": "image.jpg",
    "gui_3_compare_display_light.png": "compare.jpg",
    "gui_4_photometry_light.png": "photometry.jpg",
}

# ------------------------------------------------------------------ window app: every menu item --
MENU = {
    "Open…": "Open a FITS image. Pick two files to compare them straight away. You can also drag files onto the window.",
    "Open recent": "The last files you opened, newest first.",
    "Compare with…": "Open a second image next to the one you are looking at (image B, drawn in blue).",
    "Open project folder…": "Open a fitskit project folder (one with a log.json), so its files show in the Project panel.",
    "Export image as PNG…": "Save what you see as a picture, for a report or slides.",
    "Export session as pipeline.yaml…": "Save everything you did as a recipe file. <code>fitskit run pipeline.yaml</code> repeats it.",
    "Quit": "Close fitskit.",
    "Copy last command": "Copy the terminal command that does what you just did.",
    "Copy all commands": "Copy every command from this session, in order.",
    "Find keyword…": "Search the header for a keyword, such as EXPTIME.",
    "AI helper settings…": "Turn the optional AI helper on or off (Ollama or your own Gemini key). Off by default.",
    "Display settings…": "Change how the image is drawn: scale, stretch, colours, black and white levels, extension, and blink speed.",
    "Zoom to fit": "Show the whole image again.",
    "Zoom tool": "Drag a box on the image to zoom into it.",
    "Pan tool": "Drag the image to move around when zoomed in.",
    "Compare": "How to show two images.",
    "Single": "Show only image A.",
    "Side by side": "Show image A and image B next to each other. Zoom and pan move both.",
    "Blink": "Flick between A and B in the same place. Moving or changing objects jump out.",
    "Panels": "Show or hide each side panel.",
    "Header": "Panel: every header keyword, with what it means. Click one for more.",
    "Histogram": "Panel: how many pixels have each brightness, with the shown range marked.",
    "Project": "Panel: the files and steps of the current project folder.",
    "Photometry": "Panel: click stars, measure them, see the table and the light curve.",
    "Results": "Panel: the numbers from the last step, explained in plain words.",
    "Commands": "Panel: every terminal command for what you did, ready to copy.",
    "Reset layout": "Put all panels back where they started.",
    "Light theme": "Switch between the dark and the light look. fitskit remembers your choice.",
    "Toolbar": "Show or hide the toolbar.",
    "Calibration wizard…": "Step by step from raw frames to calibrated ones: master bias, master flat, calibrate.",
    "Clean cosmic rays": "Remove cosmic-ray hits and hot pixels from the open frame.",
    "Plate solve (astrometry.net)…": "Find where the frame points on the sky. Needs your own free astrometry.net key.",
    "Align frames…": "Line several frames up on the same stars, so a star sits on the same pixel in each.",
    "Real magnitudes…": "Turn measured brightness into real magnitudes, using stars of known brightness.",
    "Tutorial (step by step)…": "Nine short lessons that use practice data. The best place to start.",
    "User manual": "Open this manual.",
    "Keyboard shortcuts": "List every keyboard shortcut.",
    "About fitskit": "Version number and a short note.",
    "Account…": "See which account is signed in, and sign out.",
}

# ------------------------------------------------------------- terminal app: every command --
CMDS = {
    "info": ("See what is inside a FITS file: its parts (HDUs), image size, and the most useful header values.",
             ["fitskit info data.fits"]),
    "header": ("Show the header (the text notes stored with the image), with a meaning for each keyword. "
               "Use <code>--find</code> to search.", ["fitskit header data.fits", "fitskit header data.fits --find EXP"]),
    "stats": ("Numbers about the pixels: smallest, largest, average, middle value, spread, and how many are saturated (too bright to trust).",
              ["fitskit stats data.fits"]),
    "preview": ("Save the image as a PNG picture, drawn the same way as in the window app.",
                ["fitskit preview data.fits", "fitskit preview data.fits --stretch asinh -o nice.png"]),
    "gui": ("Open the window app from the terminal, with files, the wizard or the tutorial.",
            ["fitskit gui", "fitskit gui a.fits b.fits --blink", "fitskit gui --tutorial"]),
    "manual": ("Open this user manual in your web browser.", ["fitskit manual"]),
    "signup": ("Create your fitskit account: your name, email and a password. You then get an email with a "
               "link to confirm the address; open it, then sign in.", ["fitskit signup"]),
    "login": ("Sign in with your email and password. Needed once on each computer; fitskit remembers it "
              "(normally for 30 days), so it then also works offline.", ["fitskit login"]),
    "reset-password": ("Forgot your password? This emails you a link to choose a new one.",
                       ["fitskit reset-password you@example.com"]),
    "logout": ("Sign out on this computer, for example before someone else uses it.", ["fitskit logout"]),
    "account": ("Show which account is signed in, and until when.", ["fitskit account"]),
    "explain": ("Explain a header keyword in plain words (works offline). With the AI helper on, it can also explain the last error.",
                ["fitskit explain EXPTIME", "fitskit explain --last-error"]),
    "ai": ("The optional AI helper. It is off until you turn it on, uses only free options, and sends text, never pictures.", []),
    "ai status": ("Show whether the AI helper is on, and which one.", ["fitskit ai status"]),
    "ai use": ("Choose the AI helper: <code>ollama</code> (on your computer), <code>gemini</code> (your own free key), or <code>off</code>.",
               ["fitskit ai use ollama", "fitskit ai use off"]),
    "ai test": ("Send one short test question, to check that the AI helper answers.", ["fitskit ai test"]),
    "bias": ("Make a <b>master bias</b>: the camera's zero level, averaged from many 0-second frames.",
             ["fitskit bias Bias -p night"]),
    "flat": ("Make a <b>master flat</b>: how sensitive each pixel is, from frames of an evenly lit screen or sky.",
             ["fitskit flat Flat -p night"]),
    "calibrate": ("Clean your science frames with the masters: (frame − bias) ÷ flat.",
                  ["fitskit calibrate Science -p night"]),
    "wizard": ("The same three calibration steps, as simple questions in the terminal.", ["fitskit wizard"]),
    "clean": ("Remove cosmic-ray hits and hot pixels. Writes NAME_clean.fits.",
              ["fitskit clean night\\output\\*_cal.fits -p night"]),
    "solve": ("Find where the frame points on the sky (plate solving). Only a list of star positions is sent to "
              "astrometry.net, never the picture. Needs your free key in ASTROMETRY_NET_API_KEY.",
              ["fitskit solve frame_cal.fits -p night"]),
    "align": ("Line frames up on the same stars (shift and rotate). Writes NAME_aligned.fits.",
              ["fitskit align night\\output\\*_clean.fits -p night"]),
    "phot": ("Measure how bright stars are (aperture photometry) and save a CSV table. Many frames give a light curve.",
             ['fitskit phot night\\output\\*_aligned.fits --xy "256,250" -p night']),
    "calmag": ("Real magnitudes: compare your stars with stars of known brightness, from your own CSV or the APASS catalogue online.",
               ['fitskit calmag night\\output\\*_aligned.fits --ref references.csv --xy "256,250" -p night']),
    "run": ("Run a whole recipe (pipeline.yaml) in one go: bias, flat, calibrate, clean, solve, align, measure.",
            ["fitskit run pipeline.yaml"]),
    "replay": ("Repeat the steps saved in a project's log.json, for example on another night's frames, or save them as a recipe.",
               ["fitskit replay night\\log.json --save pipeline.yaml"]),
    "sample": ("Make practice data: a small made-up night with bias, flats and a variable star. Works offline.",
               ["fitskit sample practice"]),
    "selftest": ("Check that fitskit works on this computer (about 30 seconds, no internet needed).", ["fitskit selftest"]),
    "workshop": ("Set up the 6-module workshop: notebooks, cheat sheet, slides and practice data.",
                 ["fitskit workshop my_workshop"]),
}

GROUP_ORDER = ["Account", "Look at files", "Calibrate", "Measure", "Whole pipelines", "Help and setup"]

WORDS = [
    ("FITS", "The file format astronomers use for images. It holds the pixels and a text header."),
    ("Header", "Notes stored with the image: exposure time, filter, date, telescope and more. Each note has a keyword, like EXPTIME."),
    ("HDU", "One part of a FITS file. Most files have one; some have several images or tables."),
    ("Bias", "A 0-second frame: what the camera reads when no light arrives."),
    ("Flat", "A frame of an evenly lit screen or sky. It shows dust and uneven sensitivity."),
    ("Calibrated frame", "Your image with the camera's own pattern removed."),
    ("Cosmic ray", "A particle from space that leaves a sharp bright dot or streak in one frame."),
    ("Saturated", "A pixel so bright the camera hit its limit. Its value can't be trusted."),
    ("Scale and stretch", "Scale picks which values are black and white; stretch brightens the faint parts."),
    ("Aperture", "The circle around a star inside which its light is added up."),
    ("Magnitude", "Astronomers' brightness number. Smaller is brighter: a 12th-magnitude star is brighter than a 14th."),
    ("Zero point", "The offset that turns measured (instrumental) magnitudes into real ones."),
    ("Light curve", "A star's brightness over time, from several frames."),
    ("Project folder", "A folder where fitskit keeps its outputs (output\\) and a log of every step (log.json)."),
    ("Plate solving", "Working out the sky position (RA and Dec) of every pixel."),
]

CSS = """
:root{--bg:#fafaf7;--surface:#fff;--raised:#f1f1ec;--line:#e3e3dc;--ink:#16171c;--muted:#5d606a;--star:#915c00}
@media (prefers-color-scheme: dark){:root{--bg:#0e0f13;--surface:#16181e;--raised:#1e2129;--line:#2a2e38;--ink:#ececf0;--muted:#9a9eab;--star:#f4c45a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 "Segoe UI",system-ui,sans-serif}
nav{position:fixed;top:0;left:0;bottom:0;width:250px;overflow:auto;padding:24px 18px;border-right:1px solid var(--line);background:var(--surface)}
nav a{display:block;color:var(--ink);text-decoration:none;padding:3px 0;font-size:14px}nav a.sub{padding-left:14px;color:var(--muted)}
nav a:hover{color:var(--star)}main{margin-left:250px;max-width:900px;padding:32px 48px 80px}
h1{font-size:30px;margin:0 0 4px}h1 span{color:var(--star)}h2{margin-top:56px;padding-top:12px;border-top:1px solid var(--line)}
h3{margin-top:32px}code,kbd,pre{font-family:Consolas,"Cascadia Mono",monospace;font-size:14px}
code{background:var(--raised);padding:1px 5px;border-radius:4px}kbd{border:1px solid var(--line);border-bottom-width:2px;padding:0 5px;border-radius:4px;background:var(--surface)}
pre{background:var(--raised);padding:10px 14px;border-radius:6px;overflow:auto}
table{border-collapse:collapse;width:100%;margin:10px 0}td,th{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{color:var(--muted);font-weight:600;font-size:14px}.muted{color:var(--muted)}
.cmd{border:1px solid var(--line);border-radius:8px;padding:4px 18px 10px;margin:18px 0;background:var(--surface)}
.cmd h3{margin-top:12px;color:var(--star)}img{max-width:100%;border:1px solid var(--line);border-radius:6px}
.tip{border-left:3px solid var(--star);padding:4px 14px;background:var(--surface)}
@media print{nav{display:none}main{margin:0}.cmd,table,pre{break-inside:avoid}}@media (max-width:800px){nav{display:none}main{margin:0;padding:20px}}
"""


def esc(s) -> str:
    return html.escape(str(s))


def menu_rows():
    """(depth, text, shortcut) for every item in the window app's menu bar."""
    from fitskit.qt.main import MainWindow, make_app
    app = make_app()
    w = MainWindow()
    rows = []

    def walk(menu, depth):
        for a in menu.actions():
            if a.isSeparator():
                continue
            rows.append((depth, a.text().replace("&", ""), a.shortcut().toString()))
            if a.menu() is not None and depth < 2:
                walk(a.menu(), depth + 1)

    walk(w.menuBar(), 0)
    w.close()
    app.processEvents()
    return rows


def commands():
    """[(group, full name, click command)] for every terminal command, in fitskit --help order."""
    import typer.main
    from fitskit.cli import app
    root = typer.main.get_command(app)
    out = []
    for name, cmd in root.commands.items():
        group = getattr(cmd, "rich_help_panel", None) or "Help and setup"
        out.append((group, name, cmd))
        for sub, subcmd in getattr(cmd, "commands", {}).items():
            out.append((group, f"{name} {sub}", subcmd))
    out.sort(key=lambda t: (GROUP_ORDER.index(t[0]) if t[0] in GROUP_ORDER else 99))
    return out


def options_table(cmd) -> str:
    rows = []
    for p in cmd.params:
        if p.name == "help":
            continue
        if p.param_type_name == "argument":
            name = f"<code>{esc(p.name.upper())}</code>" + (" …" if p.nargs == -1 else "")
            kind = "you give" if p.required else "optional"
        else:
            name = ", ".join(f"<code>{esc(o)}</code>" for o in p.opts + p.secondary_opts)
            kind = "option"
        helptext = esc((getattr(p, "help", None) or "").replace("[required]", "").strip())
        default = p.default
        if p.param_type_name == "option" and default not in (None, False, (), []) and not p.is_flag:
            helptext += f' <span class="muted">(normally {esc(default)})</span>'
        rows.append(f"<tr><td>{name}</td><td class='muted'>{kind}</td><td>{helptext}</td></tr>")
    if not rows:
        return ""
    return "<table><tr><th>What</th><th></th><th>Meaning</th></tr>" + "".join(rows) + "</table>"


def build() -> Path:
    from fitskit import __version__
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "img").mkdir(exist_ok=True)
    from PIL import Image
    for old in (OUT / "img").glob("*"):
        old.unlink()
    for src, dst in SHOTS.items():  # JPEG keeps the manual small
        Image.open(ROOT / "docs" / "screenshots" / src).convert("RGB").save(OUT / "img" / dst, quality=85)
    shutil.copyfile(ROOT / "src" / "fitskit" / "theme" / "fitskit.png", OUT / "img" / "fitskit.png")

    nav = []
    body = []

    def section(anchor, title, html_, sub=False):
        nav.append(f'<a class="{"sub" if sub else ""}" href="#{anchor}">{esc(title)}</a>')
        tag = "h3" if sub else "h2"
        body.append(f'<{tag} id="{anchor}">{esc(title)}</{tag}>' + html_)

    section("start", "1. What fitskit is", """
<p>fitskit helps you <b>look at</b>, <b>clean up</b> and <b>measure</b> astronomy images stored as FITS files.
The installer gives you <b>two apps</b> that do the same things:</p>
<table><tr><th>App</th><th>Start it from</th><th>Good for</th></tr>
<tr><td><b>fitskit</b> (window app)</td><td>Start menu &gt; fitskit &gt; <b>fitskit</b>, or the desktop icon</td><td>Clicking, seeing your images, learning</td></tr>
<tr><td><b>fitskit terminal</b> (command app)</td><td>Start menu &gt; fitskit &gt; <b>fitskit terminal</b></td><td>Typing commands, repeating work on many files</td></tr></table>
<p class="tip">Every click in the window app shows the matching terminal command at the bottom of the window.
So you can start with clicks and learn the commands as you go.</p>""")

    section("install", "2. Install and uninstall", """
<ol><li>Double-click <code>fitskit-setup-VERSION.exe</code>. No administrator rights are needed.</li>
<li>If Windows shows “Windows protected your PC”, click <b>More info</b> &gt; <b>Run anyway</b>
(the installer is not signed by a company, which is normal for small science tools).</li>
<li>Choose which apps you want (both are ticked), click <b>Next</b> and <b>Install</b>.</li>
<li>At the end, leave <b>Check the installation</b> ticked: it runs a 30-second self-test.</li></ol>
<p>The Start menu then has a <b>fitskit</b> folder with: <b>fitskit</b>, <b>fitskit terminal</b>, <b>fitskit tutorial</b>,
<b>fitskit user manual</b> and <b>Uninstall fitskit</b>.</p>
<p><b>To uninstall</b>: Start menu &gt; fitskit &gt; Uninstall fitskit, or Windows Settings &gt; Apps &gt; fitskit &gt; Uninstall.
Your images and project folders are never touched.</p>""")

    section("signin", "3. Your account", """
<p>fitskit needs you to <b>sign in</b> before you can use it, in both apps. When fitskit opens, a small window
shows two tabs:</p>
<table><tr><th>Tab</th><th>For</th><th>What to do</th></tr>
<tr><td><b>Create account</b></td><td>New users</td><td>Type your name, email and a password (at least 8 characters) twice,
then click <b>Create account</b>. Open the email fitskit sends you and click the link to confirm your address
(check the spam folder too).</td></tr>
<tr><td><b>Sign in</b></td><td>Everyone with an account</td><td>Type your email and password, then click <b>Sign in</b>.</td></tr></table>
<p>In the terminal app use <code>fitskit signup</code> and <code>fitskit login</code>. The same account works on every computer.</p>
<ul><li><b>Forgot your password?</b> Click <b>Forgot password?</b> on the Sign in tab, or run
<code>fitskit reset-password you@example.com</code>, and follow the emailed link.</li>
<li>fitskit keeps only your <b>name and email</b> on the computer (in <code>%USERPROFILE%\\.fitskit\\account.json</code>),
never your password. You stay signed in, so you only need the internet to sign in; after that fitskit also works offline.</li>
<li>To switch accounts, use <b>Help &gt; Account… &gt; Sign out</b> or <code>fitskit logout</code>.</li></ul>
<p class="tip">“isn't on this fitskit's list of allowed accounts” means your organiser only lets certain emails in.
Ask them to add yours.</p>""")

    section("quick", "4. Five-minute start", """
<ol><li>Open <b>fitskit tutorial</b> from the Start menu. It makes practice data and walks you through nine short lessons.</li>
<li>Or by hand: open <b>fitskit</b>, click <b>Open</b>, and pick a <code>.fits</code> file.</li>
<li>In the terminal app, try:</li></ol>
<pre>fitskit sample practice
fitskit info practice\\Science\\target_R_01.fits
fitskit gui practice\\Science\\target_R_01.fits</pre>
<p>The practice data is made up, so it is safe to share and the right answers are known (see <code>practice\\README.txt</code>).</p>""")

    # ---- window app
    section("gui", "5. The window app", """
<p>When fitskit opens, the welcome page offers <b>Open</b>, the <b>Calibration wizard</b>, the <b>Tutorial</b>
and your recent files.</p><img src="img/welcome.jpg" alt="Welcome page">""")
    section("gui-screen", "The main window", """
<img src="img/image.jpg" alt="An image open in fitskit">
<ul><li><b>Toolbar</b> (top): Open, Display settings, Fit, Zoom, Pan and the Calibration wizard.</li>
<li><b>Side panels</b> (left): Header, Histogram and Project. They appear when you open the first file.</li>
<li><b>Image</b> (middle): move the mouse over it to read pixel values. Use the scroll wheel or the zoom tool to zoom.</li>
<li><b>Status bar</b> (bottom): the file name (hover for statistics), a saturation warning, the pixel under the mouse,
progress of running jobs, the last terminal command (click it to see all), and the theme switch.</li></ul>""", sub=True)
    section("gui-display", "Making faint things visible", """
<p>Open <b>View &gt; Display settings</b> (<kbd>Ctrl</kbd>+<kbd>D</kbd>).</p>
<ul><li><b>Scale</b> chooses which values are black and white. <code>zscale</code> works for most images.</li>
<li><b>Stretch</b> brightens faint parts. Try <code>asinh</code> or <code>log</code> for faint stars and nebulae.</li>
<li><b>Colour map</b>: <code>gray</code> is best for seeing detail.</li></ul>
<img src="img/compare.jpg" alt="Comparing two images with Display settings open">""", sub=True)
    section("gui-compare", "Comparing two images", """
<p>Use <b>File &gt; Compare with…</b> (<kbd>Ctrl</kbd>+<kbd>Shift</kbd>+<kbd>O</kbd>). Then choose
<b>Side by side</b> (<kbd>Ctrl</kbd>+<kbd>2</kbd>) or <b>Blink</b> (<kbd>Ctrl</kbd>+<kbd>B</kbd>), which flicks between the two.
Image A is drawn in the star colour and image B in blue.</p>""", sub=True)
    section("gui-calib", "Calibrating (the wizard)", """
<p><b>Tools &gt; Calibration wizard</b> (<kbd>Ctrl</kbd>+<kbd>K</kbd>) asks for a project folder, then:</p>
<ol><li><b>Bias</b>: pick your 0-second frames.</li><li><b>Flat</b>: pick your flat frames.</li>
<li><b>Calibrate</b>: pick your science frames.</li></ol>
<p>Each step shows its result and the matching terminal command. Everything is saved in the project folder.</p>""", sub=True)
    section("gui-phot", "Measuring stars", """
<img src="img/photometry.jpg" alt="The Photometry panel with a light curve">
<ol><li>Open <b>Tools &gt; Photometry</b> (<kbd>Ctrl</kbd>+<kbd>M</kbd>).</li>
<li>Turn on <b>Add stars</b> and click the stars you want: your target first, then one or two steady comparison stars.</li>
<li>Press <b>Measure</b>. The table shows each star's brightness.</li>
<li>Under <b>More</b>: <i>Measure several frames</i> (gives a light curve), <i>Real magnitudes</i>, <i>Aperture radius</i>,
<i>Remove selected star</i>, <i>Clear all stars</i> and <i>Save CSV</i>.</li></ol>
<p class="tip">Check the <b>flag</b> column: “saturated” means the star is too bright to measure,
and “no clear star” means you clicked empty sky.</p>""", sub=True)

    rows = []
    for depth, text, sc in menu_rows():
        if depth == 0:
            rows.append(f"<tr><td colspan=3><b>{esc(text)} menu</b></td></tr>")
            continue
        pad = "&nbsp;" * 6 * (depth - 1)
        rows.append(f"<tr><td>{pad}{esc(text)}</td><td>{'<kbd>' + esc(sc) + '</kbd>' if sc else ''}</td>"
                    f"<td>{MENU.get(text, '')}</td></tr>")
    section("gui-menus", "Every menu item", "<table><tr><th>Item</th><th>Key</th><th>What it does</th></tr>"
            + "".join(rows) + "</table>", sub=True)

    # ---- terminal app
    section("cli", "6. The terminal app", """
<p>Open <b>fitskit terminal</b> from the Start menu. A window opens where you type commands and press <kbd>Enter</kbd>.
Every command starts with <code>fitskit</code>:</p>
<pre>fitskit COMMAND  what-it-works-on  --options</pre>
<ul><li><code>fitskit --help</code> lists all commands. <code>fitskit COMMAND --help</code> explains one, with an example.</li>
<li>Put quotes around paths with spaces: <code>"D:\\My images\\m31.fits"</code>.</li>
<li><code>*</code> means “all matching files”: <code>Bias\\*.fits</code> is every FITS file in the Bias folder.</li>
<li><code>-p night</code> (<b>project</b>) keeps outputs in <code>night\\output\\</code> and records every step in
<code>night\\log.json</code>. The window app can open the same project.</li>
<li>Press <kbd>↑</kbd> to get your last command back.</li></ul>
<h3>A whole night in six commands</h3>
<pre>fitskit bias Bias -p night
fitskit flat Flat -p night
fitskit calibrate Science -p night
fitskit clean night\\output\\*_cal.fits -p night
fitskit align night\\output\\*_clean.fits -p night
fitskit phot night\\output\\*_aligned.fits --xy "256,250" --xy "180,320" -p night</pre>""")

    cmds = commands()
    nav.append('<a class="sub" href="#cli-all">All commands</a>')
    body.append('<h3 id="cli-all">All commands</h3><table><tr><th>Command</th><th>What it does</th></tr>'
                + "".join(f'<tr><td><a href="#cmd-{n.replace(" ", "-")}"><code>fitskit {esc(n)}</code></a></td>'
                          f"<td>{CMDS.get(n, ('',))[0]}</td></tr>" for _, n, _ in cmds) + "</table>")
    group = None
    for g, name, cmd in cmds:
        if g != group:
            group = g
            nav.append(f'<a class="sub" href="#grp-{g.replace(" ", "-")}">{esc(g)}</a>')
            body.append(f'<h3 id="grp-{g.replace(" ", "-")}" style="margin-top:40px">{esc(g)}</h3>')
        text, examples = CMDS.get(name, ("", []))
        ex = "".join(f"<pre>{esc(e)}</pre>" for e in examples)
        body.append(f'<div class="cmd" id="cmd-{name.replace(" ", "-")}"><h3>fitskit {esc(name)}</h3><p>{text}</p>'
                    + (f"<p class='muted'>Example{'s' if len(examples) > 1 else ''}:</p>{ex}" if ex else "")
                    + options_table(cmd) + "</div>")

    section("ai", "7. The AI helper (optional)", """
<p>The AI helper explains keywords, results and error messages in plain words. It is <b>off</b> until you turn it on,
uses only <b>free</b> options, and sends <b>text only</b>, never your images. It can be wrong.</p>
<ul><li><b>Ollama</b> runs on your own computer (needs about 8 GB of memory): install it from ollama.com,
run <code>ollama pull llama3.2</code>, then <code>fitskit ai use ollama</code>.</li>
<li><b>Gemini</b> uses your own free key from aistudio.google.com: run <code>setx GEMINI_API_KEY yourkey</code>,
open a new terminal, then <code>fitskit ai use gemini</code>.</li></ul>
<p>In the window app use <b>Edit &gt; AI helper settings</b>. fitskit never saves your keys.</p>""")

    section("keys", "8. Online keys (optional)", """
<p>Apart from signing in, only two things use the internet: <b>plate solving</b> (astrometry.net, needs your own free key) and
<b>Real magnitudes with the APASS catalogue</b> (no key). Set the astrometry.net key once:</p>
<pre>setx ASTROMETRY_NET_API_KEY yourkey</pre><p>Then open a new terminal or restart fitskit.</p>""")

    section("words", "9. Words to know", "<table>" + "".join(
        f"<tr><td><b>{esc(w)}</b></td><td>{esc(m)}</td></tr>" for w, m in WORDS) + "</table>")

    section("help", "10. When something goes wrong", """
<table><tr><th>Problem</th><th>Try this</th></tr>
<tr><td>Any error message</td><td>Read the tip at the end of it. <code>fitskit explain --last-error</code> explains it (with the AI helper on).</td></tr>
<tr><td>“wrong email or password”</td><td>Check both, or use <b>Forgot password?</b> (section 3).</td></tr>
<tr><td>“please confirm your email first”</td><td>Open the link fitskit emailed you (check spam), then sign in again.</td></tr>
<tr><td>Not sure fitskit works</td><td><code>fitskit selftest</code></td></tr>
<tr><td>“no such file or folder”</td><td>Check the path. Put quotes around paths with spaces.</td></tr>
<tr><td>“'fitskit' is not recognized”</td><td>Use the <b>fitskit terminal</b> shortcut, or open a new terminal after installing.</td></tr>
<tr><td>The image looks black</td><td>View &gt; Display settings: Scale <code>zscale</code>, Stretch <code>asinh</code>.</td></tr>
<tr><td>Plate solve fails</td><td>Check your key (section 8) and your internet connection.</td></tr>
<tr><td>The window app won't start</td><td>The terminal app still works. <code>fitskit preview file.fits</code> saves a picture you can open.</td></tr>
<tr><td>Need more detail for a bug report</td><td><code>set FITSKIT_DEBUG=1</code>, then run the command again.</td></tr></table>""")

    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>fitskit {esc(__version__)} user manual</title><link rel="icon" href="img/fitskit.png"><style>{CSS}</style></head>
<body><nav><p><img src="img/fitskit.png" width="40" alt="" style="border:0"><br><b>fitskit</b> <span class="muted">{esc(__version__)}</span></p>
{''.join(nav)}</nav>
<main><h1><span>fitskit</span> user manual</h1><p class="muted">Version {esc(__version__)}. For the window app and the terminal app.</p>
{''.join(body)}
<p class="muted" style="margin-top:60px">Made by tools/build_manual.py. To print or save as PDF, press Ctrl+P in your browser.</p>
</main></body></html>"""
    out = OUT / "index.html"
    out.write_text(page, encoding="utf-8")
    _pdf(out)
    return out


def _pdf(page: Path):
    """Also save docs/fitskit-user-manual.pdf, if Chrome or Edge is installed (skipped otherwise)."""
    import subprocess
    candidates = [shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser", "msedge", "chrome")]
    candidates += [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                   r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    exe = next((c for c in candidates if c and Path(c).exists()), None)
    if exe is None:
        print("no Chrome/Edge found: PDF not made")
        return
    pdf = ROOT / "docs" / "fitskit-user-manual.pdf"
    subprocess.run([exe, "--headless", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}", page.as_uri()], check=False, timeout=120,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(pdf if pdf.exists() else "PDF failed")


if __name__ == "__main__":
    print(build())
