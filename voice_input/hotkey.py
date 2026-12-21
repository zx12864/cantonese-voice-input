"""依執行平台選用全域熱鍵監聽後端。"""

from __future__ import annotations

import sys
from typing import Callable

from .hotkey_base import HOTKEY_CHOICES, HotkeyError, hotkey_display_name, resolve_hotkey_name

if sys.platform == "win32":
    from .hotkey_windows import WindowsHotkeyListener as HotkeyListener
elif sys.platform == "darwin":
    from .hotkey_macos import MacHotkeyListener as HotkeyListener
else:

    class HotkeyListener:  # type: ignore[no-redef]
        """其他平台未提供全域熱鍵；保留同名介面讓錯誤訊息一致。"""

        def __init__(
            self,
            hotkey: str,
            on_press: Callable[[], None],
            on_release: Callable[[], None],
        ) -> None:
            self._canonical = resolve_hotkey_name(hotkey)
            self._on_press = on_press
            self._on_release = on_release

        @property
        def hotkey_name(self) -> str:
            return self._canonical

        @property
        def display_name(self) -> str:
            return hotkey_display_name(self._canonical)

        def set_hotkey(self, hotkey: str) -> None:
            self._canonical = resolve_hotkey_name(hotkey)

        def start(self) -> None:
            raise HotkeyError("全域熱鍵功能僅支援 Windows 與 macOS。")

        def stop(self) -> None:
            return


__all__ = ["HOTKEY_CHOICES", "HotkeyError", "HotkeyListener", "hotkey_display_name"]
