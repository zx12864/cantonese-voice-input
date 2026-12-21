"""剪貼簿備份、貼上與還原。"""

from __future__ import annotations

import logging
import sys
import threading
import time

import pyperclip
from pynput.keyboard import Controller, Key

logger = logging.getLogger(__name__)

_RETRY_COUNT = 3
_RETRY_DELAY_SECONDS = 0.05


class ClipboardError(Exception):
    """讀寫剪貼簿失敗。"""


class ClipboardPaster:
    """把文字送入剪貼簿 → 模擬 Ctrl+V／Cmd+V → 延遲後還原剪貼簿文字。"""

    def __init__(self, paste_delay_ms: int = 150) -> None:
        self._delay_seconds = max(0, paste_delay_ms) / 1000.0
        self._keyboard = Controller()
        # 同一時間只允許一次貼上流程，避免互相覆寫剪貼簿。
        self._lock = threading.Lock()

    @staticmethod
    def _read_clipboard() -> str:
        last_error: Exception | None = None
        for _ in range(_RETRY_COUNT):
            try:
                return pyperclip.paste()
            except Exception as exc:
                last_error = exc
                time.sleep(_RETRY_DELAY_SECONDS)
        raise ClipboardError(f"無法讀取剪貼簿：{last_error}")

    @staticmethod
    def _write_clipboard(text: str) -> None:
        last_error: Exception | None = None
        for _ in range(_RETRY_COUNT):
            try:
                pyperclip.copy(text)
                return
            except Exception as exc:
                last_error = exc
                time.sleep(_RETRY_DELAY_SECONDS)
        raise ClipboardError(f"無法寫入剪貼簿：{last_error}")

    @staticmethod
    def _require_macos_accessibility() -> None:
        """macOS 未授予「輔助使用」時，pynput 送出的按鍵會被系統忽略。"""
        if sys.platform != "darwin":
            return
        try:
            from ApplicationServices import AXIsProcessTrusted
        except ImportError:
            return
        if not AXIsProcessTrusted():
            raise ClipboardError(
                "macOS 未授予「輔助使用」權限，無法自動貼上。請到"
                "「系統設定 → 隱私權與安全性 → 輔助使用」開啟本程式"
                "（由源碼執行時為終端機或 Python），然後重新啟動。"
            )

    def _send_paste_shortcut(self) -> None:
        """透過 pynput 模擬 Cmd+V（macOS）或 Ctrl+V（Windows）。"""
        modifier = Key.cmd if sys.platform == "darwin" else Key.ctrl
        # 以 with 區塊確保修飾鍵一定會放開。
        with self._keyboard.pressed(modifier):
            self._keyboard.press("v")
            time.sleep(0.01)
            self._keyboard.release("v")

    def paste_text(self, text: str) -> None:
        """備份剪貼簿文字、貼上指定文字，並在延遲後還原。"""
        if not text:
            return

        with self._lock:
            self._require_macos_accessibility()
            old_text = self._read_clipboard()
            self._write_clipboard(text)
            try:
                try:
                    self._send_paste_shortcut()
                except Exception as exc:
                    raise ClipboardError(f"無法模擬貼上快捷鍵：{exc}") from exc
                # 等待目標應用程式完成貼上，再還原使用者原本的剪貼簿內容。
                if self._delay_seconds > 0:
                    time.sleep(self._delay_seconds)
            finally:
                try:
                    self._write_clipboard(old_text)
                except ClipboardError as exc:
                    logger.warning("還原剪貼簿內容失敗：%s", exc)
