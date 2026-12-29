"""Assign the app's own icon to real Win32 top-level windows."""
import sys
from pathlib import Path

ICON = Path(__file__).resolve().parent / "assets" / "jul-transcripts.ico"

def set_process_identity():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JulTools.JulTranscripts")
        except Exception:
            pass

def apply_window_icon(window):
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes
        window.iconbitmap(str(ICON))
        window.iconbitmap(default=str(ICON))
        window.update_idletasks()
        user32 = ctypes.windll.user32
        user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
        user32.GetAncestor.restype = wintypes.HWND
        user32.LoadImageW.argtypes = (wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT)
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.SendMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        user32.SendMessageW.restype = ctypes.c_ssize_t
        hwnd = user32.GetAncestor(window.winfo_id(), 2) or window.winfo_id()
        for wparam, size in ((0, 16), (1, 48)):
            handle = user32.LoadImageW(None, str(ICON), 1, size, size, 0x10)
            if handle:
                user32.SendMessageW(hwnd, 0x0080, wparam, handle)
    except Exception:
        # Tk's ordinary icon remains available if native APIs are inaccessible.
        pass
