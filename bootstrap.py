"""One-click Windows startup and first-run setup for Jul-Transcripts."""
from __future__ import annotations
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import font, ttk, messagebox
from jul_transcripts.windows_icon import set_process_identity, apply_window_icon

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "jul_transcripts" / "assets"
LOG_FILE = ROOT / "startup.log"
VENV = ROOT / ".venv"
PINNED_REQUIREMENTS = ("faster-whisper==1.2.1", "av==18.1.1")
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

BG, PANEL, INK, MUTED, ACCENT = "#11151C", "#1C222C", "#F0F3F7", "#A9B6C7", "#BAF27D"

def console_python(executable: str | Path) -> Path:
    path = Path(executable).resolve()
    if os.name == "nt" and path.name.lower() == "pythonw.exe":
        candidate = path.with_name("python.exe")
        if candidate.is_file():
            return candidate
    return path

def environment() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    # Do not shadow our isolated environment with unrelated packages.
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    # Preserve cache from the original script if the user kept it nearby.
    if not env.get("HF_HOME"):
        for folder in (ROOT / ".modelos-transcripcion", ROOT.parent / ".modelos-transcripcion"):
            if folder.is_dir():
                env["HF_HOME"] = str(folder)
                break
    return env

def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

def run_check(python: Path, env: dict) -> tuple[bool, str]:
    if not python.is_file():
        return False, "Local environment not found."
    code = (
        "from importlib.metadata import version;"
        "assert version('faster-whisper') == '1.2.1', 'Faster-Whisper version mismatch';"
        "assert version('av') == '18.1.1', 'PyAV version mismatch';"
        "from jul_transcripts.runtime import check_runtime;"
        "print(check_runtime())"
    )
    try:
        result = subprocess.run([str(python), "-c", code], cwd=ROOT, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace",
                                timeout=90, creationflags=HIDDEN)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return result.returncode == 0, result.stdout.strip()

class PreparationCancelled(Exception):
    pass

class Bootstrap(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Jul-Transcripts | Startup")
        self.geometry("650x400")
        self.minsize(560,360)
        self.configure(bg=BG)
        self.protocol("WM_DELETE_WINDOW", self.request_cancel)
        self.icon_image = tk.PhotoImage(file=str(ASSETS/"jul-transcripts.png"))
        self.brand_image = tk.PhotoImage(file=str(ASSETS/"jul-tools-logo.png"))
        self.iconphoto(True, self.icon_image)
        if os.name == "nt":
            try: self.iconbitmap(default=str(ASSETS/"jul-transcripts.ico"))
            except tk.TclError: pass
        names = set(font.families(self))
        self.family = "Bahnschrift" if "Bahnschrift" in names else "TkDefaultFont"
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.active = False
        self.env = environment()
        self.status = tk.StringVar(value="Checking local environment…")
        sty = ttk.Style(self)
        sty.theme_use("clam")
        sty.configure("TButton", background="#293544", foreground=INK, padding=8, relief="flat")
        sty.map("TButton",background=[("active","#435063")], foreground=[("disabled","#8490A0")])
        sty.configure("Startup.Horizontal.TProgressbar", troughcolor="#303A43", background=ACCENT,
                      bordercolor="#303A43", lightcolor=ACCENT, darkcolor=ACCENT, thickness=10)
        top = tk.Frame(self,bg=BG,padx=20,pady=15)
        top.pack(fill="x")
        tk.Label(top,image=self.brand_image,bg=BG).pack(side="left",padx=(0,13))
        title = tk.Frame(top,bg=BG); title.pack(side="left")
        tk.Label(title,text="Jul-Transcripts",font=(self.family,21,"bold"),fg=INK,bg=BG).pack(anchor="w")
        tk.Label(title,text="JUL-TOOLS  /  Starting up",font=(self.family,10),fg=MUTED,bg=BG).pack(anchor="w")
        box=tk.Frame(self,bg=PANEL,padx=16,pady=14)
        box.pack(fill="both",expand=True,padx=20,pady=(0,10))
        tk.Label(box,textvariable=self.status,font=(self.family,12,"bold"),bg=PANEL,fg=INK,anchor="w").pack(fill="x")
        self.bar=ttk.Progressbar(box, mode="indeterminate", style="Startup.Horizontal.TProgressbar")
        self.bar.pack(fill="x",pady=(10,10))
        self.logs=tk.Text(box,height=8,wrap="word",bg="#0C1118",fg="#CDD8E4",font=("Consolas",10),bd=0,highlightthickness=0,padx=10,pady=8,state="disabled")
        self.logs.pack(fill="both",expand=True)
        footer=tk.Frame(self,bg=BG)
        footer.pack(fill="x",padx=20,pady=(0,14))
        self.retry=ttk.Button(footer,text="Retry",command=self.start,state="disabled")
        self.retry.pack(side="right",padx=(8,0))
        self.close_btn=ttk.Button(footer,text="Cancel startup",command=self.request_cancel)
        self.close_btn.pack(side="right")
        ttk.Button(footer,text="Copy log",command=self.copy).pack(side="left")
        self.after_idle(lambda: apply_window_icon(self))
        self.after(100,self.poll)
        self.after(150,self.start)

    def write(self, message):
        self.logs.configure(state="normal")
        self.logs.insert("end",message+"\n")
        self.logs.see("end")
        self.logs.configure(state="disabled")

    def copy(self):
        self.clipboard_clear()
        self.clipboard_append(self.logs.get("1.0","end-1c"))

    def start(self):
        if self.active: return
        self.cancel.clear(); self.active=True
        self.retry.configure(state="disabled")
        self.close_btn.configure(text="Cancel startup")
        self.bar.start(12)
        self.status.set("Checking local environment…")
        threading.Thread(target=self.prepare,daemon=True).start()

    def emit(self,kind,message):
        self.events.put((kind,message))

    def guard(self):
        if self.cancel.is_set():
            raise PreparationCancelled()

    def command(self,args,env):
        self.guard()
        process=subprocess.Popen([str(x) for x in args],cwd=ROOT,env=env,
               stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
               text=True,encoding="utf-8",errors="replace",creationflags=HIDDEN)
        assert process.stdout is not None
        for line in process.stdout:
            self.emit("log",line.rstrip())
        code=process.wait()
        if code:
            raise RuntimeError(f"Setup command failed (exit {code}). See the log above.")
        self.guard()

    def prepare(self):
        try:
            python=venv_python()
            ok, detail=run_check(python,self.env)
            self.guard()
            if not ok:
                self.emit("log","A new or incomplete setup was detected.")
                if detail:
                    self.emit("log",detail)
                self.emit("status","Preparing local environment…")
                if not python.exists():
                    self.emit("log","Creating a private Python environment. No administrator access required.")
                    self.command([console_python(sys.executable),"-m","venv",VENV],self.env)
                self.emit("status","Installing transcription dependencies…")
                self.emit("log","On the first launch, required packages are downloaded from PyPI. Model files are downloaded only when selected.")
                self.command([python,"-m","pip","install","--disable-pip-version-check","-e","."],self.env)
                self.emit("status","Verifying audio decoder…")
                ok,detail=run_check(python,self.env)
                self.guard()
                if not ok:
                    raise RuntimeError("Dependency verification failed: "+detail)
            self.emit("log",detail or "Local environment is ready.")
            self.emit("ready",str(python))
        except PreparationCancelled:
            self.emit("cancelled","Startup cancelled before the next step. Retry when ready.")
        except Exception as exc:
            self.emit("error",str(exc))

    def log_to_disk(self,line):
        try:
            with LOG_FILE.open("a",encoding="utf-8") as log:
                log.write(line+"\n")
        except OSError:
            pass

    def poll(self):
        while True:
            try: kind,value=self.events.get_nowait()
            except queue.Empty: break
            if kind=="log":
                self.write(value); self.log_to_disk(value)
            elif kind=="status":
                self.status.set(value)
            elif kind=="ready":
                self.active=False; self.bar.stop()
                if self.cancel.is_set():
                    self.destroy(); return
                self.status.set("Opening Jul-Transcripts…")
                try:
                    # Run the real UI with the verified interpreter, no console window.
                    with LOG_FILE.open("a",encoding="utf-8") as log:
                        subprocess.Popen([value,"-m","jul_transcripts.interface"],
                                  cwd=ROOT,env=self.env,stdout=log,stderr=log,
                                  creationflags=HIDDEN)
                    self.destroy(); return
                except OSError as exc:
                    self.failure(str(exc))
            elif kind=="cancelled":
                self.active=False; self.bar.stop(); self.write(value); self.status.set("Startup cancelled")
                self.retry.configure(state="normal"); self.close_btn.configure(text="Close")
            elif kind=="error":
                self.failure(value)
        self.after(100,self.poll)

    def failure(self,value):
        self.active=False; self.bar.stop()
        self.status.set("Startup could not finish")
        self.write(value); self.log_to_disk(value)
        self.retry.configure(state="normal"); self.close_btn.configure(text="Close")

    def request_cancel(self):
        if self.active:
            if messagebox.askyesno("Cancel startup", "Stop after the current setup step finishes?", parent=self):
                self.cancel.set()
                self.status.set("Cancelling after current step…")
        else:
            self.destroy()

def main():
    os.chdir(ROOT)
    if sys.version_info < (3,10):
        root=tk.Tk(); root.withdraw()
        messagebox.showerror("Python required", "Jul-Transcripts requires Python 3.10 or later. Install a supported Python version and try again.")
        root.destroy(); return
    set_process_identity()
    Bootstrap().mainloop()

if __name__ == "__main__":
    main()
