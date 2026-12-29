"""Jul-Transcripts desktop studio; UI methods execute on the Tk main thread."""
from __future__ import annotations

import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

from . import __version__
from .runtime import check_runtime
from .engine import SUPPORTED_EXTENSIONS, Event, Settings, discover_media, output_directory
from .isolated import run_isolated
from .windows_icon import set_process_identity, apply_window_icon

BG, PANEL, FIELD, LINE = "#11151C", "#1C222C", "#252D38", "#343F4D"
INK, MUTED, ACCENT = "#F0F3F7", "#A9B6C7", "#BAF27D"
ACTIVE, BLUE, ERROR, GOLD = "#334638", "#82B9FF", "#FF8F98", "#F4C980"
LOG_BG = "#0C1118"
ASSETS = Path(__file__).resolve().parent / "assets"
MODEL_HINTS = {
    "tiny": "76 MB · Fastest", "base": "145 MB · Balanced",
    "small": "484 MB · Higher accuracy", "medium": "1.53 GB · Slower",
    "large-v3": "3.09 GB · Largest", "turbo": "1.62 GB · Optimized",
}


class Tooltip:
    """A small delayed, non-interactive hover hint."""
    def __init__(self, widget, text, family):
        self.widget, self.text, self.family = widget, text, family
        self.pending = None
        self.window = None
        widget.bind("<Enter>", self.schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")
        widget.bind("<Destroy>", self.hide, add="+")

    def schedule(self, _event=None):
        self.hide()
        self.pending = self.widget.after(460, self.show)

    def show(self):
        self.pending = None
        if not self.widget.winfo_exists() or not self.widget.winfo_ismapped():
            return
        self.window = tip = tk.Toplevel(self.widget)
        tip.withdraw()
        tip.overrideredirect(True)
        try:
            tip.attributes("-topmost", True)
        except tk.TclError:
            pass
        tk.Label(tip, text=self.text, bg="#E3EBF4", fg="#182028",
                 font=(self.family, 10), padx=10, pady=5).pack()
        tip.update_idletasks()
        x = self.widget.winfo_rootx() + 6
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 7
        if y + tip.winfo_reqheight() > self.widget.winfo_screenheight():
            y = self.widget.winfo_rooty() - tip.winfo_reqheight() - 7
        tip.geometry(f"+{x}+{y}")
        tip.deiconify()

    def hide(self, _event=None):
        if self.pending is not None:
            try:
                self.widget.after_cancel(self.pending)
            except tk.TclError:
                pass
            self.pending = None
        if self.window is not None:
            try:
                self.window.destroy()
            except tk.TclError:
                pass
            self.window = None


class Application(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Jul-Transcripts")
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1270, screen_w - 50)}x{min(850, screen_h - 105)}")
        self.minsize(min(930, screen_w - 50), min(650, screen_h - 105))
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.items: dict[Path, str] = {}
        self.results = {}
        self.events = queue.Queue()
        self.cancel_event = threading.Event()
        self.running = False
        self.closing = False
        self.runtime_ready = False
        self.runtime_checked = False
        self.started_at = 0.0
        self.started_paths = []
        self.tooltips = []
        self.model = tk.StringVar(value="base")
        self.model_hint = tk.StringVar(value=MODEL_HINTS["base"])
        self.model.trace_add("write", lambda *_: self.model_hint.set(MODEL_HINTS.get(self.model.get(), "")))
        self.language = tk.StringVar(value="Auto detect")
        self.threads = tk.StringVar(value="2")
        self.overwrite = tk.BooleanVar(value=False)
        self.export_vars = {fmt: tk.BooleanVar(value=(fmt == "txt")) for fmt in ("txt", "srt", "json")}
        self.busy_progress = False
        self.progress = tk.DoubleVar()
        self.status_text = tk.StringVar(value="Checking transcription engine…")
        self.progress_text = tk.StringVar(value="0%")
        self.elapsed_text = tk.StringVar(value="00:00")
        self.runtime_text = tk.StringVar(value="CHECKING ENGINE")
        self.stats = {key: tk.StringVar(value="0") for key in ("Queued", "Completed", "Skipped", "Errors", "Cancelled")}
        self._styles()
        self._app_icons()
        self._build()
        self.after_idle(lambda: apply_window_icon(self))
        self._log("Application started. Checking transcription dependencies.")
        self.after(100, self._poll)
        threading.Thread(target=self._check_runtime, daemon=True).start()

    def _app_icons(self):
        self.brand_image = tk.PhotoImage(file=str(ASSETS / "brand.png"))
        self.jul_tools_image = tk.PhotoImage(file=str(ASSETS / "jul-tools-mini.png"))
        self.app_image = tk.PhotoImage(file=str(ASSETS / "jul-transcripts.png"))
        self.iconphoto(True, self.app_image)
        if sys.platform == "win32":
            try:
                self.iconbitmap(str(ASSETS / "jul-transcripts.ico"))
                self.iconbitmap(default=str(ASSETS / "jul-transcripts.ico"))
            except tk.TclError:
                pass

    def _styles(self):
        families = {name.casefold(): name for name in tkfont.families(self)}
        def pick(*options):
            return next((families[o.casefold()] for o in options if o.casefold() in families),
                        tkfont.nametofont("TkDefaultFont").actual("family"))
        self.family = pick("Bahnschrift", "DIN Alternate", "Trebuchet MS", "Jost", "DejaVu Sans")
        self.mono = pick("Cascadia Mono", "Consolas", "JetBrains Mono", "DejaVu Sans Mono")
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            tkfont.nametofont(name).configure(family=self.family, size=10)
        self.option_add("*TCombobox*Listbox.font", (self.family, 11))
        self.option_add("*TCombobox*Listbox.background", FIELD)
        self.option_add("*TCombobox*Listbox.foreground", INK)
        self.option_add("*TCombobox*Listbox.selectBackground", ACTIVE)
        self.option_add("*TCombobox*Listbox.selectForeground", INK)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", font=(self.family, 10), background=PANEL,
                        foreground=INK, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE,
                        focuscolor=ACCENT, troughcolor=BG)
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=INK)
        style.configure("Card.TLabel", background=PANEL, foreground=INK)
        style.configure("Muted.Card.TLabel", background=PANEL, foreground=MUTED, font=(self.family, 9))
        style.configure("Count.Card.TLabel", background=PANEL, foreground=INK, font=(self.family, 23, "bold"))
        style.configure("Heading.Card.TLabel", background=PANEL, foreground=INK, font=(self.family, 13, "bold"))
        style.configure("TButton", background=FIELD, foreground=INK, padding=(10, 7), borderwidth=1, relief="flat")
        style.map("TButton", background=[("disabled", PANEL), ("pressed", "#425363"), ("active", "#384653")],
                  foreground=[("disabled", "#748294")], bordercolor=[("active", "#758698"), ("disabled", LINE)])
        style.configure("Primary.TButton", background=ACCENT, foreground="#18291C", padding=(19, 10), font=(self.family, 11, "bold"), borderwidth=0)
        style.map("Primary.TButton", background=[("disabled", "#374338"), ("pressed", "#9BD75E"), ("active", "#D0FFA0")],
                  foreground=[("disabled", "#A1B1A0")])
        style.configure("Card.TCheckbutton", background=PANEL, foreground=INK, indicatorcolor=FIELD, padding=(0, 5))
        style.map("Card.TCheckbutton", background=[("active", PANEL)], indicatorcolor=[("selected", ACCENT), ("!selected", FIELD)],
                  foreground=[("disabled", "#788697")])
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=INK,
                        rowheight=31, borderwidth=0, font=(self.family, 10))
        style.configure("Treeview.Heading", background=FIELD, foreground=MUTED,
                        font=(self.family, 10, "bold"), relief="flat", padding=(8, 7))
        style.map("Treeview", background=[("selected", "#344737")], foreground=[("selected", "#E9FFE0")])
        style.map("Treeview.Heading", background=[("active", FIELD)])
        style.configure("Jul.Horizontal.TProgressbar", troughcolor="#303A43", background=ACCENT,
                        bordercolor="#303A43", lightcolor=ACCENT, darkcolor=ACCENT, thickness=9)
        for stylename in ("TCombobox", "TSpinbox"):
            style.configure(stylename, fieldbackground=FIELD, background=FIELD, foreground=INK,
                            selectbackground=FIELD, selectforeground=INK, arrowcolor=INK, padding=7,
                            insertcolor=INK)
            style.map(stylename, fieldbackground=[("disabled", PANEL), ("readonly", FIELD), ("!disabled", FIELD)],
                      foreground=[("disabled", "#788697"), ("readonly", INK)], background=[("active", "#384653")],
                      arrowcolor=[("disabled", "#788697")])
        style.configure("Vertical.TScrollbar", background=FIELD, troughcolor=LOG_BG, arrowcolor=MUTED,
                        borderwidth=0, arrowsize=12)
        style.configure("Horizontal.TScrollbar", background=FIELD, troughcolor=LOG_BG, arrowcolor=MUTED,
                        borderwidth=0, arrowsize=12)
        style.configure("TPanedwindow", background=BG, sashwidth=9)

    def _tip(self, widget, hint):
        self.tooltips.append(Tooltip(widget, hint, self.family))
        return widget

    def _button(self, parent, text, command, hint, **opts):
        return self._tip(ttk.Button(parent, text=text, command=command, **opts), hint)

    def _build(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        header = tk.Frame(self, bg=BG, padx=20, pady=12)
        header.grid(row=0, column=0, sticky="ew")
        tk.Label(header, image=self.brand_image, bg=BG, bd=0).pack(side="left", padx=(0, 12))
        titles = tk.Frame(header, bg=BG)
        titles.pack(side="left")
        tk.Label(titles, text="Jul-Transcripts", bg=BG, fg=INK,
                 font=(self.family, 23, "bold")).pack(anchor="w")
        tk.Label(titles, text="Local transcription studio", bg=BG, fg=MUTED,
                 font=(self.family, 10)).pack(anchor="w")
        right = tk.Frame(header, bg=BG)
        right.pack(side="right")
        self.runtime_label = tk.Label(right, textvariable=self.runtime_text, bg=FIELD, fg=GOLD,
                                     padx=11, pady=6, font=(self.family, 9, "bold"))
        self.runtime_label.pack(anchor="e", pady=(0, 3))
        self._tip(self.runtime_label, "Engine status")
        tk.Label(right, text=f"CPU / INT8  ·  v{__version__}", bg=BG, fg=MUTED, font=(self.mono, 9)).pack(anchor="e")

        body = ttk.Frame(self, padding=(18, 0, 18, 10))
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        # Settings are separate from the queue, leaving the log and results wide.
        sidebar = ttk.Frame(body, style="Card.TFrame", padding=(16, 15), width=238)
        sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        sidebar.grid_propagate(False)
        sidebar.columnconfigure(0, weight=1)
        ttk.Label(sidebar, text="Processing", style="Heading.Card.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 16))
        ttk.Label(sidebar, text="Whisper model", style="Muted.Card.TLabel").grid(row=1, column=0, sticky="w")
        self.model_box = self._tip(ttk.Combobox(sidebar, values=tuple(MODEL_HINTS),
                        textvariable=self.model, state="readonly"), "Model size")
        self.model_box.grid(row=2, column=0, sticky="ew", pady=(5, 4))
        ttk.Label(sidebar, textvariable=self.model_hint, style="Muted.Card.TLabel", wraplength=202).grid(row=3, column=0, sticky="w", pady=(0, 15))
        ttk.Label(sidebar, text="Spoken language", style="Muted.Card.TLabel").grid(row=4, column=0, sticky="w")
        self.languages = {"Auto detect": None, "English": "en", "Spanish": "es", "French": "fr", "German": "de",
                          "Portuguese": "pt", "Italian": "it", "Arabic": "ar", "Japanese": "ja", "Chinese": "zh"}
        self.lang_box = self._tip(ttk.Combobox(sidebar, values=tuple(self.languages),
                                  textvariable=self.language, state="readonly"), "Spoken language")
        self.lang_box.grid(row=5, column=0, sticky="ew", pady=(5, 15))
        ttk.Label(sidebar, text=f"CPU threads ({os.cpu_count() or 2} detected)", style="Muted.Card.TLabel").grid(row=6, column=0, sticky="w")
        self.thread_box = self._tip(ttk.Spinbox(sidebar, from_=1, to=16, textvariable=self.threads), "CPU usage")
        self.thread_box.grid(row=7, column=0, sticky="ew", pady=(5, 12))
        self.overwrite_box = self._tip(ttk.Checkbutton(sidebar, text="Overwrite transcripts",
                                  variable=self.overwrite, style="Card.TCheckbutton"), "Replace exports")
        self.overwrite_box.grid(row=8, column=0, sticky="w")
        ttk.Separator(sidebar, orient="horizontal").grid(row=9, column=0, sticky="ew", pady=16)
        ttk.Label(sidebar, text="Export", style="Heading.Card.TLabel").grid(row=10, column=0, sticky="w", pady=(0, 11))
        formats = ttk.Frame(sidebar, style="Card.TFrame")
        formats.grid(row=11, column=0, sticky="ew")
        self.export_boxes = []
        for fmt, hint in (("txt", "Plain transcript"), ("srt", "Timed subtitles"), ("json", "Structured data")):
            check = self._tip(ttk.Checkbutton(formats, text=fmt.upper(),
                           variable=self.export_vars[fmt], command=self._state_controls,
                           style="Card.TCheckbutton"), hint)
            check.pack(side="left", padx=(0, 6))
            self.export_boxes.append(check)
        ttk.Label(sidebar, text="Selected formats are saved in a Jul-Transcripts folder beside each recording.",
                  style="Muted.Card.TLabel", wraplength=200, justify="left").grid(row=12, column=0, sticky="w", pady=(10, 0))

        sidebar.rowconfigure(13, weight=1)
        family = ttk.Frame(sidebar, style="Card.TFrame")
        family.grid(row=14, column=0, sticky="sw", pady=(14, 0))
        tk.Label(family, image=self.jul_tools_image, bg=PANEL, bd=0).pack(side="left", padx=(0, 8))
        tk.Label(family, text="JUL-TOOLS", bg=PANEL, fg=MUTED,
                 font=(self.family, 11, "bold")).pack(side="left")

        workspace = ttk.Frame(body)
        workspace.grid(row=0, column=1, sticky="nsew")
        workspace.columnconfigure(0, weight=1)
        workspace.rowconfigure(2, weight=1)
        bar = ttk.Frame(workspace, style="Card.TFrame", padding=(10, 9))
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 9))
        self.add_button = self._button(bar, "+ Recordings", self.add_files, "Add files")
        self.add_button.pack(side="left", padx=(0, 6))
        self.folder_button = self._button(bar, "+ Folder", self.add_folder, "Scan folder")
        self.folder_button.pack(side="left", padx=(0, 6))
        self.remove_button = self._button(bar, "Remove", self.remove, "Remove selected")
        self.remove_button.pack(side="left", padx=(0, 6))
        self.clear_button = self._button(bar, "Clear", self.clear_items, "Clear queue")
        self.clear_button.pack(side="left")
        self.open_button = self._button(bar, "Open output", self.open_output, "Open exports")
        self.open_button.pack(side="right")

        figures = ttk.Frame(workspace)
        figures.grid(row=1, column=0, sticky="ew", pady=(0, 9))
        palette = {"Queued": INK, "Completed": ACCENT, "Skipped": BLUE, "Errors": ERROR, "Cancelled": GOLD}
        for col, (name, var) in enumerate(self.stats.items()):
            figures.columnconfigure(col, weight=1, uniform="stats")
            panel = ttk.Frame(figures, style="Card.TFrame", padding=(12, 7))
            panel.grid(row=0, column=col, sticky="ew", padx=(0, 6 if col < 4 else 0))
            ttk.Label(panel, text=name, style="Muted.Card.TLabel").pack(anchor="w")
            tk.Label(panel, textvariable=var, bg=PANEL, fg=palette[name], font=(self.family, 22, "bold")).pack(anchor="w")

        # Both the queue and the log are resizable by dragging the divider.
        self.panes = ttk.Panedwindow(workspace, orient="vertical")
        self.panes.grid(row=2, column=0, sticky="nsew")
        table_card = ttk.Frame(self.panes, style="Card.TFrame", padding=(12, 9))
        log_card = ttk.Frame(self.panes, style="Card.TFrame", padding=(12, 9))
        self.panes.add(table_card, weight=2)
        self.panes.add(log_card, weight=3)
        table_card.columnconfigure(0, weight=1)
        table_card.rowconfigure(1, weight=1)
        ttk.Label(table_card, text="Recording queue", style="Heading.Card.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 8))
        columns = ("recording", "status", "language", "segments", "time", "folder")
        self.tree = ttk.Treeview(table_card, columns=columns, show="headings", selectmode="extended", height=5)
        options = (
            ("recording", "Recording", 285, 145, "w"),
            ("status", "Status", 108, 88, "w"),
            ("language", "Lang.", 55, 50, "center"),
            ("segments", "Segments", 82, 68, "center"),
            ("time", "Elapsed", 73, 63, "center"),
            ("folder", "Source folder", 250, 145, "w"),
        )
        for col, title, width, minimum, anchor in options:
            self.tree.heading(col, text=title)
            self.tree.column(col, width=width, minwidth=minimum, anchor=anchor, stretch=col in ("recording", "folder"))
        self.tree.grid(row=1, column=0, sticky="nsew")
        vscroll = ttk.Scrollbar(table_card, orient="vertical", command=self.tree.yview)
        vscroll.grid(row=1, column=1, sticky="ns")
        hscroll = ttk.Scrollbar(table_card, orient="horizontal", command=self.tree.xview)
        hscroll.grid(row=2, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=vscroll.set, xscrollcommand=hscroll.set)
        for tag, color in (("Completed", ACCENT), ("No speech", GOLD), ("Error", ERROR),
                           ("Skipped", BLUE), ("Cancelled", GOLD), ("Loading model", BLUE), ("Decoding audio", BLUE), ("First segment", BLUE),
                           ("Transcribing", ACCENT), ("Saving", ACCENT)):
            self.tree.tag_configure(tag, foreground=color)
        self.tree.bind("<Double-1>", lambda e: self.open_output())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._state_controls())

        log_card.rowconfigure(1, weight=1)
        log_card.columnconfigure(0, weight=1)
        log_header = ttk.Frame(log_card, style="Card.TFrame")
        log_header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Label(log_header, text="Activity log", style="Heading.Card.TLabel").pack(side="left")
        self._button(log_header, "Clear", self.clear_log, "Clear log").pack(side="right")
        self._button(log_header, "Copy", self.copy_log, "Copy log").pack(side="right", padx=(0, 6))
        self.log = tk.Text(log_card, height=10, wrap="word", bg=LOG_BG, fg="#CFD9E6", relief="flat",
                           padx=11, pady=9, font=(self.mono, 10), state="disabled", borderwidth=0,
                           highlightthickness=0, selectbackground="#405472", selectforeground=INK,
                           spacing1=3, spacing3=3)
        self.log.grid(row=1, column=0, sticky="nsew")
        log_scroll = ttk.Scrollbar(log_card, orient="vertical", command=self.log.yview)
        log_scroll.grid(row=1, column=1, sticky="ns")
        self.log.configure(yscrollcommand=log_scroll.set)
        self.log.tag_configure("time", foreground="#8293A9")
        self.log.tag_configure("error", foreground=ERROR)
        self.log.tag_configure("success", foreground=ACCENT)
        self.log.tag_configure("warning", foreground=GOLD)
        self.after_idle(self._set_initial_sash)

        footer = ttk.Frame(self, padding=(18, 0, 18, 13))
        footer.grid(row=2, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)
        self.footer_status = ttk.Label(footer, textvariable=self.status_text, font=(self.family, 10))
        self.footer_status.grid(row=0, column=0, columnspan=2, sticky="w", pady=(3, 6))
        ttk.Label(footer, textvariable=self.progress_text, font=(self.mono, 10, "bold")).grid(row=0, column=2, sticky="e", pady=(3, 6))
        self.bar = ttk.Progressbar(footer, variable=self.progress, maximum=100,
                                   mode="determinate", style="Jul.Horizontal.TProgressbar")
        self.bar.grid(row=1, column=0, sticky="ew")
        self._tip(self.bar, "Batch progress")
        ttk.Label(footer, textvariable=self.elapsed_text, font=(self.mono, 10), foreground=MUTED).grid(row=1, column=1, padx=(12, 16))
        buttons = ttk.Frame(footer)
        buttons.grid(row=1, column=2, sticky="e")
        self.cancel_button = self._button(buttons, "Cancel", self.cancel, "Cancel batch")
        self.cancel_button.pack(side="left", padx=(0, 7))
        self.start_button = self._button(buttons, "Start transcription", self.start, "Start batch", style="Primary.TButton")
        self.start_button.pack(side="left")
        self._state_controls()

    def _set_initial_sash(self):
        if self.panes.winfo_height() > 160:
            self.panes.sashpos(0, int(self.panes.winfo_height() * 0.43))

    def _log(self, message, level=None):
        self.log.configure(state="normal")
        self.log.insert("end", f"{time.strftime('%H:%M:%S')}  ", "time")
        self.log.insert("end", f"{message}\n", level or ())
        self.log.see("end")
        self.log.configure(state="disabled")

    def copy_log(self):
        self.clipboard_clear()
        self.clipboard_append(self.log.get("1.0", "end-1c"))

    def clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _check_runtime(self):
        try:
            message = check_runtime()
        except Exception as exc:
            self.events.put(Event("runtime_error", f"Transcription engine unavailable: {exc}. Close the app, run Setup.cmd, then relaunch."))
        else:
            self.events.put(Event("runtime_ready", message + " Add recordings to begin."))

    def _add(self, paths):
        try:
            new_files = discover_media(paths)
        except (ValueError, OSError) as exc:
            messagebox.showerror("Unable to add recordings", str(exc), parent=self)
            return
        added = 0
        for path in new_files:
            if path not in self.items:
                row = self.tree.insert("", "end", values=(path.name, "Queued", "—", "—", "—", str(path.parent)))
                self.items[path] = row
                added += 1
        self._log(f"Added {added} recording(s); {len(new_files) - added} duplicate(s) ignored.")
        if not new_files:
            self._log("No supported recordings found.")
        self._refresh_stats()
        self._state_controls()

    def add_files(self):
        patterns = " ".join("*" + ext for ext in sorted(SUPPORTED_EXTENSIONS))
        files = filedialog.askopenfilenames(parent=self, title="Select recordings",
                                           filetypes=[("Supported media", patterns), ("All files", "*.*")])
        if files:
            self._add(files)

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self, title="Select a folder of recordings")
        if folder:
            self._add([folder])

    def remove(self):
        selected = set(self.tree.selection())
        for path, row in list(self.items.items()):
            if row in selected:
                self.tree.delete(row)
                self.items.pop(path)
                self.results.pop(path, None)
        self._refresh_stats()
        self._state_controls()

    def clear_items(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        self.items.clear()
        self.results.clear()
        self.progress.set(0)
        self.progress_text.set("0%")
        self.elapsed_text.set("00:00")
        self.status_text.set("Ready to add recordings" if self.runtime_ready else "Setup required — run Setup.cmd and relaunch." if self.runtime_checked else "Checking transcription engine…")
        self._refresh_stats()
        self._state_controls()

    def open_output(self):
        selected = set(self.tree.selection())
        paths = [p for p, row in self.items.items() if row in selected]
        if not paths:
            paths = list(self.items)
        # If several recordings are selected, open the first distinct folder only.
        target = next((output_directory(p) for p in paths if output_directory(p).is_dir()), None)
        if target is None:
            messagebox.showinfo("Output folder", "No output directory exists for the selected recording(s) yet.", parent=self)
            return
        try:
            if sys.platform == "win32":
                os.startfile(str(target))
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(target)])
        except OSError as exc:
            messagebox.showerror("Unable to open output folder", str(exc), parent=self)

    def _refresh_stats(self):
        statuses = [r.status for r in self.results.values()]
        self.stats["Queued"].set(str(len(self.items) - len(self.results)))
        self.stats["Completed"].set(str(sum(s in ("Completed", "No speech") for s in statuses)))
        self.stats["Skipped"].set(str(statuses.count("Skipped")))
        self.stats["Errors"].set(str(statuses.count("Error")))
        self.stats["Cancelled"].set(str(statuses.count("Cancelled")))

    def _state_controls(self):
        idle = not self.running
        for widget in (self.add_button, self.folder_button, self.clear_button, self.thread_box, self.overwrite_box, *self.export_boxes):
            widget.configure(state="normal" if idle else "disabled")
        self.remove_button.configure(state="normal" if idle and self.tree.selection() else "disabled")
        for widget in (self.model_box, self.lang_box):
            widget.configure(state="readonly" if idle else "disabled")
        self.start_button.configure(state="normal" if idle and self.items and self.runtime_ready and any(v.get() for v in self.export_vars.values()) else "disabled")
        self.open_button.configure(state="normal" if self.items else "disabled")
        self.cancel_button.configure(state="normal" if self.running and not self.cancel_event.is_set() else "disabled")

    def start(self):
        if not self.runtime_ready or self.running or not self.items:
            return
        try:
            settings = Settings(model=self.model.get(), language=self.languages[self.language.get()],
                                cpu_threads=int(self.threads.get()), overwrite=self.overwrite.get(),
                                formats=tuple(fmt for fmt, var in self.export_vars.items() if var.get()))
        except (ValueError, KeyError) as exc:
            messagebox.showerror("Invalid settings", str(exc), parent=self)
            return
        if settings.overwrite and not messagebox.askyesno("Overwrite transcripts",
                f"Existing {', '.join(f.upper() for f in settings.formats)} files for these recordings will be replaced. Unselected formats will be retained. Continue?", parent=self):
            return
        self.running = True
        self.cancel_event.clear()
        self.results.clear()
        self.started_paths = list(self.items)
        self.started_at = time.monotonic()
        self.elapsed_text.set("00:00")
        self.progress.set(0)
        self.progress_text.set("0%")
        self.status_text.set("Preparing batch…")
        self._set_busy("Preparing")
        for path, row in self.items.items():
            self.tree.item(row, values=(path.name, "Queued", "—", "—", "—", str(path.parent)), tags=())
        self._refresh_stats()
        self._state_controls()
        self._log(f"Settings: model={settings.model}, language={settings.language or 'auto'}, threads={settings.cpu_threads}, export={', '.join(settings.formats)}.")
        threading.Thread(target=self._worker, args=(settings, self.started_paths), daemon=True).start()

    def _worker(self, settings, paths):
        try:
            run_isolated(settings, paths, on_event=self.events.put, cancel=self.cancel_event)
        except Exception as exc:
            self.events.put(Event("fatal", f"Batch error: {type(exc).__name__}: {exc}"))

    def cancel(self):
        if self.running:
            self.cancel_event.set()
            self._log("Cancellation requested. Stopping inference worker.")
            self.status_text.set("Cancelling…")
            self._set_busy("Stopping")
            self._state_controls()

    def _set_busy(self, label="Working"):
        if not self.busy_progress:
            self.busy_progress = True
            self.bar.configure(mode="indeterminate")
            self.bar.start(12)
        self.progress_text.set(label + "…")

    def _set_progress(self, fraction=0.0):
        if self.busy_progress:
            self.bar.stop()
            self.bar.configure(mode="determinate")
            self.busy_progress = False
        value = completed_progress(self.results.values(), len(self.started_paths), fraction)
        self.progress.set(value)
        self.progress_text.set(f"{value:.0f}%")

    def _handle_event(self, event):
        if event.kind in ("runtime_ready", "runtime_error"):
            self.runtime_ready = event.kind == "runtime_ready"
            self.runtime_checked = True
            self.runtime_text.set("ENGINE READY" if self.runtime_ready else "SETUP REQUIRED")
            self.runtime_label.configure(fg=ACCENT if self.runtime_ready else ERROR)
            self.status_text.set("Ready to add recordings" if self.runtime_ready else "Setup required — run Setup.cmd and relaunch.")
            self._log(event.message, "success" if self.runtime_ready else "error")
            self._state_controls()
            return
        if event.kind != "progress":
            level = None
            if event.kind == "fatal" or (event.result and event.result.status == "Error"):
                level = "error"
            elif event.result and event.result.status in ("Completed", "No speech"):
                level = "success"
            elif event.result and event.result.status == "Cancelled":
                level = "warning"
            self._log(event.message, level)
        if event.kind in ("loading", "decoding", "started", "progress", "saving") and event.source:
            path = Path(event.source)
            row = self.items.get(path)
            if row:
                label = {"loading": "Loading model", "decoding": "Decoding audio", "started": "First segment", "progress": "Transcribing", "saving": "Saving"}[event.kind]
                self.tree.set(row, "status", label)
                self.tree.item(row, tags=(label,))
            if not self.cancel_event.is_set():
                name = path.name if len(path.name) <= 52 else path.name[:49] + "…"
                suffix = f" {event.progress * 100:.0f}%" if event.kind == "progress" else ""
                self.status_text.set(f"{event.index}/{event.total} · {label}{suffix} · {name}")
                if event.kind in ("loading", "decoding", "started"):
                    self._set_busy("Working")
                else:
                    self._set_progress(event.progress)
        if event.kind == "result" and event.result:
            r = event.result
            path = Path(r.source)
            self.results[path] = r
            row = self.items.get(path)
            if row:
                self.tree.item(row, values=(path.name, r.status, r.language or "—",
                                             r.segments if r.status in ("Completed", "No speech", "Skipped") else "—",
                                             f"{r.elapsed_seconds:.1f}s", str(path.parent)), tags=(r.status,))
            self._set_progress()
            self._refresh_stats()
        if event.kind in ("finished", "fatal"):
            self.running = False
            mins, sec = divmod(int(time.monotonic() - self.started_at), 60)
            self.elapsed_text.set(f"{mins:02d}:{sec:02d}")
            self._set_progress()
            if event.kind == "fatal":
                self.status_text.set("Batch could not be completed. See activity log.")
                messagebox.showerror("Batch error", event.message, parent=self)
            else:
                results = list(self.results.values())
                ok = sum(r.status in ("Completed", "No speech") for r in results)
                skipped = sum(r.status == "Skipped" for r in results)
                errors = sum(r.status == "Error" for r in results)
                cancelled = sum(r.status == "Cancelled" for r in results)
                self.status_text.set(f"Finished · {ok} completed · {skipped} skipped · {errors} errors · {cancelled} cancelled")
            self._state_controls()
            if self.closing:
                self.destroy()

    def _poll(self):
        try:
            while True:
                self._handle_event(self.events.get_nowait())
                if self.closing and not self.running:
                    return
        except queue.Empty:
            pass
        if self.running:
            mins, sec = divmod(int(time.monotonic() - self.started_at), 60)
            self.elapsed_text.set(f"{mins:02d}:{sec:02d}")
        self.after(100, self._poll)

    def close(self):
        if self.running:
            if messagebox.askyesno("Exit Jul-Transcripts", "Cancel the batch and close when the current task stops?", parent=self):
                self.closing = True
                self.cancel()
        else:
            self.destroy()


def completed_progress(results, total, current_fraction=0.0):
    """Display successful/retained output progress, not terminal errors."""
    if total <= 0:
        return 0.0
    finished = sum(r.status in ("Completed", "No speech", "Skipped") for r in results)
    return min(100.0, max(0.0, (finished + max(0.0, min(1.0, current_fraction))) / total * 100))


def main():
    if sys.platform == "win32":
        set_process_identity()
    app = Application()
    app.mainloop()


if __name__ == "__main__":
    main()
