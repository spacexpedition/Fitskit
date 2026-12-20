"""The fitskit viewer: a Tkinter + matplotlib window for looking at FITS images.

Grew out of pranav/fits_viewer.py. All file reading, scaling and statistics go
through fitskit.core, so what you see here matches the fitskit commands. The
"Show command" panel at the bottom prints the terminal command for each action.
"""

from __future__ import annotations

import os
import tkinter as tk
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from .. import core  # noqa: E402
from ..commands import command  # noqa: E402
from ..explain import explain_keyword  # noqa: E402

try:  # drag-and-drop is optional: it needs the tkinterdnd2 package
    from tkinterdnd2 import DND_FILES, TkinterDnD
    _TkBase = TkinterDnD.Tk
except Exception:  # pragma: no cover - depends on the install
    DND_FILES = None
    _TkBase = tk.Tk

FITS_TYPES = [("FITS files", "*.fits *.fit *.fts *.fits.gz *.fz"), ("All files", "*.*")]
MODES = {"single": "Single", "compare": "Side by side", "blink": "Blink"}
COLOR_A, COLOR_B = "#1f77b4", "#d62728"


@dataclass
class Loaded:
    """One open file and the plane being shown."""

    path: Path
    hdus: list
    hdu: int = 0
    plane: int = 0
    data: np.ndarray | None = None
    header: object = None
    wcs: object = None
    stats: dict = field(default_factory=dict)

    @property
    def img(self):
        return None if self.data is None else core.image_plane(self.data, self.plane)

    @property
    def name(self):
        return self.path.name

    def select_hdu(self, k: int):
        self.hdu, self.plane = k, 0
        info = self.hdus[k]
        self.header = info.header
        self.wcs = core.safe_wcs(info.header)
        if info.has_image:
            self.data, _, _ = core.load_data(self.path, k)
            self.stats = core.image_stats(self.img, self.header)
        else:
            self.data, self.stats = None, {}

    @classmethod
    def open(cls, path) -> "Loaded":
        path = Path(path)
        hdus = core.list_hdus(path)
        obj = cls(path=path, hdus=hdus)
        first = next((h.index for h in hdus if h.has_image), 0)
        obj.select_hdu(first)
        return obj


def _parse_drop(root: tk.Misc, data: str) -> list[str]:
    """tkdnd gives a Tcl list; paths with spaces come wrapped in braces."""
    try:
        return list(root.tk.splitlist(data))
    except tk.TclError:
        return data.split()


class Viewer(_TkBase):
    def __init__(self, paths=(), mode: str = "single"):
        super().__init__()
        self.title("fitskit viewer")
        self.geometry("1400x880")
        self.minsize(900, 600)

        self.a: Loaded | None = None      # main image
        self.b: Loaded | None = None      # comparison image
        self.commands: list[str] = []     # everything printed in the command panel
        self._last_cmd_kind = None
        self._blink_job = None
        self._blink_show_b = False
        self._search_job = None
        self._artists = {}

        self.scale = tk.StringVar(value="zscale")
        self.stretch = tk.StringVar(value="linear")
        self.cmap = tk.StringVar(value="gray")
        self.vmin = tk.StringVar()
        self.vmax = tk.StringVar()
        self.hdu_choice = tk.StringVar()
        self.plane = tk.IntVar(value=0)
        self.mode = tk.StringVar(value="single")
        self.blink_ms = tk.IntVar(value=700)
        self.search = tk.StringVar()
        self.show_cmd_panel = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Open a FITS file (Ctrl+O) or drop one onto this window.")
        self.cursor = tk.StringVar()
        self.meaning = tk.StringVar(value="Click a keyword to see what it means.")

        self._build_menu()
        self._build_layout()
        self.bind("<Control-o>", lambda e: self.open_dialog())
        self.protocol("WM_DELETE_WINDOW", self.close)
        if DND_FILES:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._on_drop)

        paths = list(paths)
        if paths:
            self.after(50, lambda: self._open_initial(paths, mode))

    # ------------------------------------------------------------ layout --
    def _build_menu(self):
        bar = tk.Menu(self)
        m = tk.Menu(bar, tearoff=0)
        m.add_command(label="Open...", accelerator="Ctrl+O", command=self.open_dialog)
        m.add_command(label="Compare with...", command=self.compare_dialog)
        m.add_command(label="Export image as PNG...", command=self.export_dialog)
        m.add_separator()
        m.add_command(label="Quit", command=self.close)
        bar.add_cascade(label="File", menu=m)
        v = tk.Menu(bar, tearoff=0)
        for key, label in MODES.items():
            v.add_radiobutton(label=label, value=key, variable=self.mode, command=self._on_mode)
        v.add_separator()
        v.add_checkbutton(label="Show command panel", variable=self.show_cmd_panel,
                          command=self._toggle_cmd_panel)
        bar.add_cascade(label="View", menu=v)
        self.config(menu=bar)

    def _combo(self, parent, label, var, values, width, on_change):
        ttk.Label(parent, text=label).pack(side=tk.LEFT, padx=(8, 2))
        cb = ttk.Combobox(parent, textvariable=var, values=values, state="readonly", width=width)
        cb.pack(side=tk.LEFT)
        cb.bind("<<ComboboxSelected>>", lambda e: on_change())
        return cb

    def _build_layout(self):
        top = ttk.Frame(self, padding=(6, 4))
        top.pack(side=tk.TOP, fill=tk.X)
        ttk.Button(top, text="Open...", command=self.open_dialog).pack(side=tk.LEFT)
        self.hdu_box = self._combo(top, "HDU", self.hdu_choice, [], 24,
                                   lambda: self.select_hdu(self.hdu_box.current()))
        self.plane_frame = ttk.Frame(top)
        ttk.Label(self.plane_frame, text="Plane").pack(side=tk.LEFT, padx=(8, 2))
        self.plane_spin = ttk.Spinbox(self.plane_frame, from_=0, to=0, textvariable=self.plane,
                                      width=5, command=self.on_plane_change)
        self.plane_spin.pack(side=tk.LEFT)
        self.plane_spin.bind("<Return>", lambda e: self.on_plane_change())
        self.plane_frame.pack(side=tk.LEFT)
        self.plane_frame.pack_forget()

        self._combo(top, "Scale", self.scale, core.SCALES, 8, self.on_display_change)
        self._combo(top, "Stretch", self.stretch, list(core.STRETCHES), 8, self.on_display_change)
        self._combo(top, "Colours", self.cmap, core.COLORMAPS, 9, self.on_display_change)
        ttk.Label(top, text="Min").pack(side=tk.LEFT, padx=(8, 2))
        for var in (self.vmin, self.vmax):
            e = ttk.Entry(top, textvariable=var, width=9)
            e.pack(side=tk.LEFT, padx=1)
            e.bind("<Return>", lambda ev: self.apply_manual())
            if var is self.vmin:
                ttk.Label(top, text="Max").pack(side=tk.LEFT, padx=(4, 2))
        ttk.Button(top, text="Apply", command=self.apply_manual, width=6).pack(side=tk.LEFT, padx=2)

        ttk.Separator(top, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)
        ttk.Button(top, text="Compare with...", command=self.compare_dialog).pack(side=tk.LEFT)
        for key, label in MODES.items():
            ttk.Radiobutton(top, text=label, value=key, variable=self.mode,
                            command=self._on_mode).pack(side=tk.LEFT, padx=2)
        ttk.Label(top, text="every").pack(side=tk.LEFT, padx=(4, 2))
        ttk.Spinbox(top, from_=150, to=5000, increment=50, textvariable=self.blink_ms,
                    width=5).pack(side=tk.LEFT)
        ttk.Label(top, text="ms").pack(side=tk.LEFT, padx=2)

        # Status bar and command panel sit at the bottom, packed before the main area
        bottom = ttk.Frame(self, padding=(6, 2))
        bottom.pack(side=tk.BOTTOM, fill=tk.X)
        ttk.Label(bottom, textvariable=self.status).pack(side=tk.LEFT)
        ttk.Label(bottom, textvariable=self.cursor, font=("Consolas", 9)).pack(side=tk.RIGHT)

        self.cmd_frame = ttk.LabelFrame(self, text="Show command: the same steps in the terminal", padding=4)
        self.cmd_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=6, pady=(0, 2))
        self.cmd_text = tk.Text(self.cmd_frame, height=4, wrap=tk.NONE, font=("Consolas", 10),
                                background="#1e1e1e", foreground="#d4d4d4", insertbackground="white")
        cmd_scroll = ttk.Scrollbar(self.cmd_frame, orient=tk.VERTICAL, command=self.cmd_text.yview)
        self.cmd_text.configure(yscrollcommand=cmd_scroll.set)
        self.cmd_text.pack(side=tk.LEFT, fill=tk.X, expand=True)
        cmd_scroll.pack(side=tk.LEFT, fill=tk.Y)
        self.cmd_text.configure(state=tk.DISABLED)
        btns = ttk.Frame(self.cmd_frame)
        btns.pack(side=tk.RIGHT, fill=tk.Y, padx=(4, 0))
        ttk.Button(btns, text="Copy last", command=self.copy_last_command).pack(fill=tk.X)
        ttk.Button(btns, text="Copy all", command=self.copy_all_commands).pack(fill=tk.X, pady=2)
        ttk.Button(btns, text="Clear", command=self.clear_commands).pack(fill=tk.X)

        paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        paned.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        # Left: header and histogram tabs
        self.tabs = ttk.Notebook(paned)
        hdr = ttk.Frame(self.tabs, padding=4)
        sf = ttk.Frame(hdr)
        sf.pack(side=tk.TOP, fill=tk.X)
        ttk.Label(sf, text="Search").pack(side=tk.LEFT)
        ttk.Entry(sf, textvariable=self.search, width=20).pack(side=tk.LEFT, padx=4, fill=tk.X, expand=True)
        self.search.trace_add("write", lambda *a: self._on_search())

        tf = ttk.Frame(hdr)
        tf.pack(side=tk.TOP, fill=tk.BOTH, expand=True, pady=(4, 0))
        self.tree = ttk.Treeview(tf, columns=("key", "value", "meaning"), show="headings", selectmode="browse")
        for col, text, w in (("key", "Keyword", 90), ("value", "Value", 150), ("meaning", "Meaning", 320)):
            self.tree.heading(col, text=text, anchor=tk.W)
            self.tree.column(col, width=w, anchor=tk.W, stretch=(col == "meaning"))
        ys = ttk.Scrollbar(tf, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=ys.set)
        ys.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.tree.tag_configure("unknown", foreground="#888888")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._on_keyword_select())

        mf = ttk.LabelFrame(hdr, text="What it means", padding=6)
        mf.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))
        self.meaning_label = ttk.Label(mf, textvariable=self.meaning, wraplength=520, justify=tk.LEFT)
        self.meaning_label.pack(fill=tk.X)
        mf.bind("<Configure>", lambda e: self.meaning_label.configure(wraplength=max(200, e.width - 20)))
        self.tabs.add(hdr, text="Header")

        hist = ttk.Frame(self.tabs, padding=4)
        cap = ttk.Label(hist, wraplength=480, justify=tk.LEFT, text=(
            "How many pixels have each value. The shaded band is the range shown on screen: "
            "pixels below it are black, above it white. Most pixels are sky, so the tall peak "
            "is the sky level; stars are the long tail to the right."))
        cap.pack(side=tk.TOP, fill=tk.X, pady=(0, 4))
        hist.bind("<Configure>", lambda e: cap.configure(wraplength=max(200, e.width - 12)))
        self.hist_fig = Figure(figsize=(5, 3.5), dpi=100)
        self.hist_ax = self.hist_fig.add_subplot(111)
        self.hist_canvas = FigureCanvasTkAgg(self.hist_fig, master=hist)
        self.hist_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self.tabs.add(hist, text="Histogram")
        paned.add(self.tabs, weight=1)

        # Right: the image
        right = ttk.Frame(paned, padding=4)
        self.fig = Figure(figsize=(7, 7), dpi=100)
        self.canvas = FigureCanvasTkAgg(self.fig, master=right)
        self.nav = NavigationToolbar2Tk(self.canvas, right, pack_toolbar=False)
        self.nav.update()
        self.nav.pack(side=tk.BOTTOM, fill=tk.X)
        self.canvas.get_tk_widget().pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        self.canvas.mpl_connect("motion_notify_event", self.on_motion)
        paned.add(right, weight=3)
        self._show_placeholder()

    # ---------------------------------------------------------- commands --
    def log_command(self, cmd: str, kind: str | None = None):
        """Print a command in the panel. Repeated display tweaks replace the previous line."""
        if kind is not None and kind == self._last_cmd_kind and self.commands:
            self.commands[-1] = cmd
        else:
            self.commands.append(cmd)
        self._last_cmd_kind = kind
        self.cmd_text.configure(state=tk.NORMAL)
        self.cmd_text.delete("1.0", tk.END)
        self.cmd_text.insert("1.0", "\n".join(f"> {c}" for c in self.commands))
        self.cmd_text.see(tk.END)
        self.cmd_text.configure(state=tk.DISABLED)

    def copy_last_command(self):
        if self.commands:
            self.clipboard_clear()
            self.clipboard_append(self.commands[-1])
            self.status.set("Copied: " + self.commands[-1])

    def copy_all_commands(self):
        if self.commands:
            self.clipboard_clear()
            self.clipboard_append("\n".join(self.commands))
            self.status.set(f"Copied {len(self.commands)} commands")

    def clear_commands(self):
        self.commands.clear()
        self._last_cmd_kind = None
        self.cmd_text.configure(state=tk.NORMAL)
        self.cmd_text.delete("1.0", tk.END)
        self.cmd_text.configure(state=tk.DISABLED)

    def _toggle_cmd_panel(self):
        if self.show_cmd_panel.get():
            self.cmd_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=6, pady=(0, 2), before=self.tabs.master)
        else:
            self.cmd_frame.pack_forget()

    def _hdu_opt(self, f: Loaded):
        """--hdu only when it differs from what the CLI would pick by itself."""
        default = next((h.index for h in f.hdus if h.has_image), 0)
        return f.hdu if f.hdu != default else None

    def _display_options(self, f: Loaded):
        scale = self.scale.get()
        manual = scale == "manual"
        return dict(
            hdu=self._hdu_opt(f),
            plane=f.plane or None,
            scale=scale if scale not in ("zscale", "manual") else None,  # --min/--max imply manual
            stretch=self.stretch.get() if self.stretch.get() != "linear" else None,
            cmap=self.cmap.get() if self.cmap.get() != "gray" else None,
            min=self.vmin.get() if manual else None,
            max=self.vmax.get() if manual else None,
        )

    def preview_command(self, f: Loaded, out) -> str:
        return command("preview", f.path, **self._display_options(f), out=Path(out))

    # -------------------------------------------------------------- files --
    def _open_initial(self, paths, mode):
        self.open_file(paths[0])
        if len(paths) > 1:
            self.open_comparison(paths[1], mode=mode if mode != "single" else "compare")

    def open_dialog(self):
        start = self.a.path.parent if self.a else os.getcwd()
        paths = filedialog.askopenfilenames(title="Open FITS file (pick two to compare)",
                                            initialdir=start, filetypes=FITS_TYPES)
        if paths:
            self._open_initial(list(paths), "compare")

    def compare_dialog(self):
        if self.a is None:
            return self.open_dialog()
        path = filedialog.askopenfilename(title="Compare with which file?",
                                          initialdir=self.a.path.parent, filetypes=FITS_TYPES)
        if path:
            self.open_comparison(path)

    def _on_drop(self, event):
        paths = [p for p in _parse_drop(self, event.data) if os.path.isfile(p)]
        if not paths:
            return
        if len(paths) == 1 and self.a is not None and self.mode.get() != "single":
            self.open_comparison(paths[0])  # dropping onto a comparison replaces the second image
        else:
            self._open_initial(paths, "compare")

    def _load(self, path) -> Loaded | None:
        try:
            return Loaded.open(path)
        except Exception as exc:
            messagebox.showerror("Could not open file", f"{path}\n\n{exc}")
            return None

    def open_file(self, path) -> bool:
        f = self._load(path)
        if f is None:
            return False
        self.a, self.b = f, None
        self._stop_blink()
        self.mode.set("single")
        self.title(f"fitskit viewer: {f.name}")
        self.hdu_box["values"] = [f"{h.index}: {h.name} ({h.size_text})" for h in f.hdus]
        self.hdu_box.current(f.hdu)
        self._update_plane_control()
        self.show_header()
        self.log_command(command("info", f.path))
        if f.data is not None:
            self.log_command(command("stats", f.path, hdu=self._hdu_opt(f)))
        self.redraw()
        return True

    def open_comparison(self, path, mode: str = "compare") -> bool:
        if self.a is None:
            return self.open_file(path)
        f = self._load(path)
        if f is None:
            return False
        if f.data is None:
            messagebox.showwarning("Compare", f"{f.name} has no image to compare.")
            return False
        self.b = f
        self.set_mode(mode)
        return True

    def select_hdu(self, k: int):
        if self.a is None:
            return
        self.a.select_hdu(k)
        self._update_plane_control()
        self.show_header()
        if self.a.data is not None:
            self.log_command(command("stats", self.a.path, hdu=k))
        self.redraw()

    def _update_plane_control(self):
        n = core.n_planes(self.a.data) if self.a and self.a.data is not None else 1
        self.plane.set(0)
        if n > 1:
            self.plane_spin.configure(to=n - 1)
            self.plane_frame.pack(side=tk.LEFT, after=self.hdu_box)
        else:
            self.plane_frame.pack_forget()

    def on_plane_change(self):
        if self.a is None or self.a.data is None:
            return
        try:
            self.a.plane = int(self.plane.get())
        except (tk.TclError, ValueError):
            return
        self.redraw()
        self.log_command(self.preview_command(self.a, self.a.path.with_suffix(".png")), kind="display")

    # ------------------------------------------------------------- header --
    def show_header(self):
        self.tree.delete(*self.tree.get_children())
        if self.a is None:
            return
        q = self.search.get().strip()
        hdr = self.a.header
        cards = core.find_keywords(hdr, q) if q else [(c.keyword, c.value, c.comment) for c in hdr.cards]
        for key, value, comment in cards:
            if key in ("COMMENT", "HISTORY", ""):
                meaning, value = str(value), ""
            else:
                meaning = explain_keyword(key, comment) or ""
            known = bool(meaning) and not meaning.startswith("(from the file)")
            self.tree.insert("", tk.END, values=(key, str(value).strip(), meaning),
                             tags=() if known else ("unknown",))

    def _on_search(self):
        self.show_header()
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(700, self._log_search)

    def _log_search(self):
        if self._search_job:
            self.after_cancel(self._search_job)  # may be called directly, before the timer fires
        self._search_job = None
        q = self.search.get().strip()
        # Only log searches that find something: an empty search would exit with an error in the terminal.
        if self.a is not None and q and core.find_keywords(self.a.header, q):
            self.log_command(command("header", self.a.path, find=q, hdu=self.a.hdu or None), kind="search")

    def _on_keyword_select(self):
        sel = self.tree.selection()
        if not sel:
            return
        key, value, meaning = self.tree.item(sel[0], "values")
        if key in ("COMMENT", "HISTORY", ""):
            self.meaning.set(f"{key or 'Blank card'}: a free-text note.")
            return
        self.meaning.set(f"{key} = {value}\n\n{meaning or 'No explanation available for this keyword yet.'}")
        if explain_keyword(key) is not None:
            self.log_command(command("explain", key), kind="explain")

    # ------------------------------------------------------------ display --
    def on_display_change(self):
        if self.scale.get() == "manual":
            return self.apply_manual()
        self.redraw()
        self._log_display()

    def _log_display(self):
        if self.a is not None and self.a.data is not None:
            self.log_command(self.preview_command(self.a, self.a.path.with_suffix(".png")), kind="display")

    def apply_manual(self):
        try:
            lo, hi = float(self.vmin.get()), float(self.vmax.get())
        except ValueError:
            messagebox.showwarning("Manual scale", "Enter numbers for Min and Max.")
            return
        if hi <= lo:
            messagebox.showwarning("Manual scale", "Max must be bigger than Min.")
            return
        self.scale.set("manual")
        self.redraw()
        self._log_display()

    def set_display(self, scale=None, stretch=None, cmap=None):
        """Change the display from code (used by tests and future tutorial mode)."""
        if scale:
            self.scale.set(scale)
        if stretch:
            self.stretch.set(stretch)
        if cmap:
            self.cmap.set(cmap)
        self.on_display_change()

    def _norm(self, img, use_entry_limits: bool):
        manual = self.scale.get() == "manual"
        if manual and use_entry_limits:
            return core.make_norm(img, "manual", self.stretch.get(), float(self.vmin.get()), float(self.vmax.get()))
        scale = "zscale" if manual else self.scale.get()
        return core.make_norm(img, scale, self.stretch.get())

    def _show_placeholder(self, text="Open a FITS file (Ctrl+O)\nor drag one onto this window"):
        self.fig.clear()
        ax = self.fig.add_subplot(111)
        ax.set_axis_off()
        ax.text(0.5, 0.5, text, ha="center", va="center", fontsize=13, color="#666666", transform=ax.transAxes)
        self._artists = {}
        self.canvas.draw_idle()

    def redraw(self):
        """Draw the image(s) for the current mode, then the histogram."""
        self._stop_blink()
        if self.a is None:
            return self._show_placeholder()
        if self.a.data is None:
            self._draw_hist()
            return self._show_placeholder(f"HDU {self.a.hdu} has no image data")

        mode = self.mode.get() if self.b is not None else "single"
        self.fig.clear()
        self._artists = {}
        img_a = self.a.img
        norm_a, lo, hi = self._norm(img_a, True)
        self.vmin.set(f"{lo:.6g}")
        self.vmax.set(f"{hi:.6g}")
        cmap = self.cmap.get()
        kw = dict(origin="lower", cmap=cmap, interpolation="nearest")

        if mode == "compare":
            ax1 = self.fig.add_subplot(121)
            ax2 = self.fig.add_subplot(122, sharex=ax1, sharey=ax1)
            self._artists["a"] = ax1.imshow(img_a, norm=norm_a, **kw)
            norm_b, *_ = self._norm(self.b.img, False)
            self._artists["b"] = ax2.imshow(self.b.img, norm=norm_b, **kw)
            ax1.set_title(self.a.name, color=COLOR_A, fontsize=10)
            ax2.set_title(self.b.name, color=COLOR_B, fontsize=10)
            ax2.tick_params(labelleft=False)
            self._axes = {"a": ax1, "b": ax2}
        else:
            ax = self.fig.add_subplot(111)
            self._artists["a"] = ax.imshow(img_a, norm=norm_a, **kw)
            self._axes = {"a": ax}
            if mode == "blink":
                norm_b, *_ = self._norm(self.b.img, False)
                self._artists["b"] = ax.imshow(self.b.img, norm=norm_b, visible=False, **kw)
                self._axes["b"] = ax
                self._blink_title = ax.set_title(f"A: {self.a.name}", color=COLOR_A, fontsize=10)
            else:
                self.fig.colorbar(self._artists["a"], ax=ax, fraction=0.046, pad=0.04)
        for ax in set(self._axes.values()):
            ax.set_xlabel("x (pixel)")
        self._axes["a"].set_ylabel("y (pixel)")
        self.fig.tight_layout()
        self.canvas.draw_idle()
        self._draw_hist()
        self._update_status()
        if mode == "blink":
            self._blink_show_b = False
            self._blink_job = self.after(self._blink_delay(), self.blink_step)

    def _draw_hist(self):
        ax = self.hist_ax
        ax.clear()
        if self.a is None or self.a.data is None:
            self.hist_canvas.draw_idle()
            return
        lo, hi = float(self.vmin.get()), float(self.vmax.get())
        width = hi - lo
        limits = (lo - 0.5 * width, hi + 0.5 * width)
        imgs = [(self.a, COLOR_A)]
        if self.b is not None and self.mode.get() != "single":
            imgs.append((self.b, COLOR_B))
            # widen to cover the second image's display range too
            blo, bhi = core.display_limits(self.b.img, "zscale" if self.scale.get() == "manual" else self.scale.get())
            limits = (min(limits[0], blo - 0.5 * (bhi - blo)), max(limits[1], bhi + 0.5 * (bhi - blo)))
        for f, color in imgs:
            counts, edges = core.histogram(f.img, bins=200, limits=limits)
            ax.stairs(counts, edges, color=color, label=f.name, fill=len(imgs) == 1, alpha=0.8)
        ax.axvspan(lo, hi, color="#ffcc00", alpha=0.2, label="shown on screen")
        ax.axvline(lo, color="#aa8800", lw=1)
        ax.axvline(hi, color="#aa8800", lw=1)
        ax.set_yscale("log")
        ax.set_xlabel("pixel value (counts)")
        ax.set_ylabel("number of pixels")
        ax.legend(fontsize=8, loc="upper right")
        self.hist_fig.tight_layout()
        self.hist_canvas.draw_idle()

    def _update_status(self):
        s = self.a.stats
        if not s:
            self.status.set(self.a.name)
            return
        text = (f"{self.a.name}   min {s['min']:.6g}   max {s['max']:.6g}   mean {s['mean']:.6g}   "
                f"median {s['median']:.6g}   std {s['std']:.6g}")
        if s.get("pixels_at_max", 0) >= 5 and (s["saturation_level"] is None or s["max"] < s["saturation_level"]):
            text += f"   ⚠ {s['pixels_at_max']} pixels at the maximum (saturated?)"
        elif s.get("saturated_pixels"):
            text += f"   ⚠ {s['saturated_pixels']} saturated pixels"
        self.status.set(text)

    # -------------------------------------------------------- compare/blink --
    def _on_mode(self):
        mode = self.mode.get()
        if mode != "single" and self.b is None:
            self.mode.set("single")
            if self.a is not None:
                self.compare_dialog()
            return
        self.set_mode(mode)

    def set_mode(self, mode: str):
        if mode not in MODES:
            raise ValueError(mode)
        if mode != "single" and self.b is None:
            raise ValueError("open a second file before comparing")
        self.mode.set(mode)
        self.redraw()
        if mode == "single":
            self.log_command(command("gui", self.a.path), kind="mode")
        else:
            self.log_command(command("gui", self.a.path, self.b.path, **{mode: True}), kind="mode")

    def _blink_delay(self) -> int:
        try:
            return max(100, int(self.blink_ms.get()))
        except (tk.TclError, ValueError):
            return 700

    def blink_step(self):
        """Swap which image is visible in blink mode."""
        self._blink_job = None
        if self.mode.get() != "blink" or "b" not in self._artists:
            return
        self._blink_show_b = not self._blink_show_b
        self._artists["a"].set_visible(not self._blink_show_b)
        self._artists["b"].set_visible(self._blink_show_b)
        f, color, label = (self.b, COLOR_B, "B") if self._blink_show_b else (self.a, COLOR_A, "A")
        self._blink_title.set_text(f"{label}: {f.name}")
        self._blink_title.set_color(color)
        self.canvas.draw_idle()
        self._blink_job = self.after(self._blink_delay(), self.blink_step)

    def _stop_blink(self):
        if self._blink_job is not None:
            self.after_cancel(self._blink_job)
            self._blink_job = None

    # ------------------------------------------------------- mouse/export --
    def on_motion(self, event):
        if self.a is None or self.a.data is None or event.inaxes is None or event.xdata is None:
            self.cursor.set("")
            return
        x, y = int(round(event.xdata)), int(round(event.ydata))
        shown = self.b if (self.mode.get() == "blink" and self._blink_show_b) else self.a
        if self.mode.get() == "compare" and event.inaxes is self._axes.get("b"):
            shown = self.b
        img = shown.img
        if not (0 <= y < img.shape[0] and 0 <= x < img.shape[1]):
            self.cursor.set("")
            return
        text = f"x={x}  y={y}  value={img[y, x]:.6g}"
        if self.mode.get() == "compare":
            other = self.b if shown is self.a else self.a
            if 0 <= y < other.img.shape[0] and 0 <= x < other.img.shape[1]:
                text += f"  (other: {other.img[y, x]:.6g})"
        if shown.wcs is not None:
            try:
                sky = shown.wcs.pixel_to_world(x, y)
                text += (f"  RA={sky.ra.to_string('hour', sep=':', precision=2)}"
                         f"  Dec={sky.dec.to_string(sep=':', precision=1, alwayssign=True)}")
            except Exception:
                pass
        self.cursor.set(text)

    def export_dialog(self):
        if self.a is None or self.a.data is None:
            return
        out = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")],
                                           initialdir=self.a.path.parent,
                                           initialfile=self.a.path.with_suffix(".png").name)
        if out:
            self.export_png(out)

    def export_png(self, out) -> Path:
        """Save the main image as a PNG exactly as `fitskit preview` would."""
        opts = self._display_options(self.a)
        written = core.save_preview(
            self.a.path, out, hdu=self.a.hdu, plane=self.a.plane, cmap=self.cmap.get(),
            scale=self.scale.get(), stretch=self.stretch.get(),
            vmin=float(opts["min"]) if opts["min"] else None,
            vmax=float(opts["max"]) if opts["max"] else None)
        self.log_command(self.preview_command(self.a, out))
        self.status.set(f"Saved {written}")
        return written

    def close(self):
        self._stop_blink()
        for job in self.tk.splitlist(self.tk.call("after", "info")):
            self.tk.call("after", "cancel", job)  # pending redraws would complain after the window is gone
        self.quit()
        self.destroy()


def run(paths=(), mode: str = "single"):
    """Open the viewer window and wait until it is closed."""
    Viewer(paths, mode).mainloop()
