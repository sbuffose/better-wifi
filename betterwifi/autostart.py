"""Abrir al iniciar sesión en Windows y macOS. En Linux lo resuelve install.sh."""
import plistlib
import subprocess
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
PLIST = Path.home() / "Library/LaunchAgents/io.github.sbuffose.better-wifi.plist"


def supported():
    return sys.platform in ("win32", "darwin")


def _command():
    if getattr(sys, "frozen", False):  # aplicación empaquetada
        return [sys.executable, "--oculta"]
    return [sys.executable, "-m", "betterwifi", "interfaz", "--oculta"]


def enabled():
    if sys.platform == "darwin":
        return PLIST.exists()
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return bool(winreg.QueryValueEx(key, "better-wifi")[0])
    except OSError:
        return False


def set_enabled(on):
    if sys.platform == "darwin":
        if on:
            PLIST.parent.mkdir(parents=True, exist_ok=True)
            PLIST.write_bytes(plistlib.dumps({"Label": PLIST.stem, "RunAtLoad": True,
                                              "ProgramArguments": _command()}))
        else:
            PLIST.unlink(missing_ok=True)
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, "better-wifi", 0, winreg.REG_SZ,
                              subprocess.list2cmdline(_command()))
        elif enabled():
            winreg.DeleteValue(key, "better-wifi")
