"""Windows 開機自動啟動（HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run）。"""

from __future__ import annotations

import sys
from pathlib import Path

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_VALUE_NAME = "CantoneseVoiceInput"


def _launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else exe
    script = Path(__file__).resolve().parent.parent / "main.py"
    return f'"{runner}" "{script}"'


def is_enabled() -> bool:
    """檢查登錄檔是否已設定以目前程式路徑自動啟動。"""
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, _VALUE_NAME)
    except OSError:
        return False
    return isinstance(value, str) and value.strip() == _launch_command()


def set_enabled(enabled: bool) -> None:
    """勾選或取消開機自動啟動；失敗時拋出 OSError。"""
    if sys.platform != "win32":
        raise OSError("開機自動啟動只支援 Windows。")
    import winreg

    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER,
        _RUN_KEY,
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        if enabled:
            winreg.SetValueEx(key, _VALUE_NAME, 0, winreg.REG_SZ, _launch_command())
        else:
            try:
                winreg.DeleteValue(key, _VALUE_NAME)
            except FileNotFoundError:
                pass
