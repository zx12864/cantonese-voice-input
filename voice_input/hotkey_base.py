"""全域熱鍵的共通名稱、選項及顯示文字。"""

from __future__ import annotations

import sys

HOTKEY_CHOICES = ("right alt",) + tuple(f"f{i}" for i in range(1, 13))

_ALIASES = {
    "right alt": "right alt",
    "rightalt": "right alt",
    "alt r": "right alt",
    "alt_r": "right alt",
    "option": "right alt",
    "right option": "right alt",
}


class HotkeyError(Exception):
    """熱鍵名稱無效或無法註冊全域鍵盤監聽。"""


def resolve_hotkey_name(name: str) -> str:
    """把設定檔中的熱鍵名稱正規化；不支援時拋出 HotkeyError。"""
    normalized = " ".join(name.strip().lower().replace("-", " ").replace("_", " ").split())
    canonical = _ALIASES.get(normalized, normalized)
    if canonical not in HOTKEY_CHOICES:
        raise HotkeyError(f"不支援的熱鍵「{name}」，可用值：right alt、f1–f12。")
    return canonical


def hotkey_display_name(canonical: str) -> str:
    """回傳選單及提示使用的熱鍵名稱。"""
    if canonical == "right alt":
        return "右 Option" if sys.platform == "darwin" else "右 Alt"
    return canonical.upper()
