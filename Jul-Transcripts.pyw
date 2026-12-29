# Alternate double-click launcher for Windows installations associated with pythonw.
import pathlib
import runpy
import traceback

try:
    runpy.run_path(str(pathlib.Path(__file__).resolve().parent / "bootstrap.py"), run_name="__main__")
except Exception:
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, traceback.format_exc(), "Jul-Transcripts — startup error", 0x10)
