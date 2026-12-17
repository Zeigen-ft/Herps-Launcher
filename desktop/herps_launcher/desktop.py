"""Desktop-only actions for the launcher."""
import os
import sys
import subprocess
from pathlib import Path

from .core import RUST, find_cargo


def felled_path():
    if not os.getenv("LOCALAPPDATA"):
        raise ValueError("Felled requires the Windows local application data folder")
    folder = Path(os.environ["LOCALAPPDATA"]) / "Programs/Herps Felled/Herps Launcher/game/Herspers-Minecraft"
    if not folder.is_dir() and getattr(sys, "frozen", False):
        folder = Path(sys.executable).parent / "felled/Herspers-Minecraft"
    if not folder.is_dir():
        folder = Path(__file__).resolve().parents[2] / "felled/Herspers-Minecraft"
    if not folder.is_dir():
        raise ValueError(f"Felled was not found at {folder}. Use Find installation to choose it.")
    return folder


def rust_check():
    cargo = find_cargo()
    result = subprocess.run([str(cargo), "+" + RUST, "--version"], capture_output=True, text=True,
                            timeout=15, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise ValueError(result.stderr.strip() or f"Rust {RUST} unavailable")
    return result.stdout.strip()


def request_close(pid):
    """Ask the client window to close. Never terminate the process forcibly."""
    if os.name != "nt":
        raise ValueError("Please save and quit in the game window.")
    import ctypes
    from ctypes import wintypes as wt
    user = ctypes.WinDLL("user32", use_last_error=True)
    callback = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    user.EnumWindows.argtypes = [callback, wt.LPARAM]
    user.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    user.IsWindowVisible.argtypes = [wt.HWND]
    user.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    posted = False

    @callback
    def close(hwnd, _):
        nonlocal posted
        owner = wt.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user.IsWindowVisible(hwnd):
            posted = bool(user.PostMessageW(hwnd, 0x0010, 0, 0))
        return not posted

    user.EnumWindows(close, 0)
    if not posted:
        raise ValueError("No game window found. Save and quit in the game.")
