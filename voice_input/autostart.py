"""開機自動啟動：Windows 使用登錄檔，macOS 使用 LaunchAgent。

Windows：HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run
macOS：~/Library/LaunchAgents/com.cantonesevoiceinput.plist
"""

from __future__ import annotations

import plistlib
import sys
from pathlib import Path

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_VALUE_NAME = "CantoneseVoiceInput"
_LAUNCH_AGENT_LABEL = "com.cantonesevoiceinput"


def _launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else exe
    script = Path(__file__).resolve().parent.parent / "main.py"
    return f'"{runner}" "{script}"'


def _mac_launch_agent_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{_LAUNCH_AGENT_LABEL}.plist"


def _mac_launch_arguments() -> list[str]:
    """回傳 LaunchAgent 啟動程式的命令；虛擬環境的 python 路徑不可解析符號連結。"""
    if getattr(sys, "frozen", False):
        return [sys.executable]
    script = Path(__file__).resolve().parent.parent / "main.py"
    return [sys.executable, str(script)]


def is_enabled() -> bool:
    """檢查是否已設定以目前程式路徑自動啟動。"""
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
                value, _ = winreg.QueryValueEx(key, _VALUE_NAME)
        except OSError:
            return False
        return isinstance(value, str) and value.strip() == _launch_command()

    if sys.platform == "darwin":
        try:
            with _mac_launch_agent_path().open("rb") as plist_file:
                data = plistlib.load(plist_file)
        except (OSError, ValueError, plistlib.InvalidFileException):
            return False
        return (
            isinstance(data, dict)
            and data.get("Label") == _LAUNCH_AGENT_LABEL
            and data.get("ProgramArguments") == _mac_launch_arguments()
        )

    return False


def set_enabled(enabled: bool) -> None:
    """勾選或取消開機自動啟動；失敗時拋出 OSError。"""
    if sys.platform == "win32":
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
        return

    if sys.platform == "darwin":
        path = _mac_launch_agent_path()
        if not enabled:
            path.unlink(missing_ok=True)
            return

        payload = {
            "Label": _LAUNCH_AGENT_LABEL,
            "ProgramArguments": _mac_launch_arguments(),
            "RunAtLoad": True,
            "LimitLoadToSessionType": "Aqua",
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + ".tmp")
        try:
            with temp.open("wb") as plist_file:
                plistlib.dump(payload, plist_file)
            temp.replace(path)
        except Exception:
            temp.unlink(missing_ok=True)
            raise
        return

    raise OSError("開機自動啟動只支援 Windows 與 macOS。")
