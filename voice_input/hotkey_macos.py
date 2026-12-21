"""macOS 全域按鍵監聽：以 Quartz CGEventTap 實作 Push-to-Talk。

只攔截設定為熱鍵的右 Option 或 F1–F12，其他按鍵及組合鍵照常傳送。
事件監聽及模擬貼上需要「輔助使用」權限；由源碼執行時，權限會授予啟動
程式的終端機或 Python，而不是授予終端機內開啟的視窗。
"""

from __future__ import annotations

import logging
import queue
import threading
from typing import Callable

from .hotkey_base import HotkeyError, hotkey_display_name, resolve_hotkey_name

try:
    import Quartz
except ImportError:  # 由 requirements.txt 在 macOS 安裝 PyObjC
    Quartz = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

_RIGHT_OPTION_KEYCODE = 61

# macOS 虛擬鍵盤碼（Carbon／Quartz keycode）。
_KEYCODE_OPTIONS: dict[str, int] = {
    "right alt": _RIGHT_OPTION_KEYCODE,
    "f1": 122,
    "f2": 120,
    "f3": 99,
    "f4": 118,
    "f5": 96,
    "f6": 97,
    "f7": 98,
    "f8": 100,
    "f9": 101,
    "f10": 109,
    "f11": 103,
    "f12": 111,
}

_PERMISSION_MESSAGE = (
    "macOS 未授予「輔助使用」權限，無法攔截全域熱鍵。\n"
    "請到「系統設定 → 隱私權與安全性 → 輔助使用」，開啟本程式"
    "（由源碼執行時為終端機或 Python），然後重新啟動。\n"
    "如仍失敗，請同時在「輸入監控」開啟本程式。"
)


class MacHotkeyListener:
    """以 CGEventTap 攔截右 Option 或 F 鍵；按下及放開各觸發一次回呼。"""

    def __init__(
        self,
        hotkey: str,
        on_press: Callable[[], None],
        on_release: Callable[[], None],
    ) -> None:
        self._canonical = resolve_hotkey_name(hotkey)
        self._keycode = _KEYCODE_OPTIONS[self._canonical]
        self._is_right_alt = self._canonical == "right alt"
        self._on_press = on_press
        self._on_release = on_release

        self._events: queue.Queue[str | None] = queue.Queue()
        self._dispatcher: threading.Thread | None = None
        self._tap_thread: threading.Thread | None = None
        self._run_loop = None
        self._tap = None
        self._tap_source = None
        self._event_callback_ref: object | None = None
        self._ready = threading.Event()
        self._start_error: str | None = None
        self._stopping = False
        self._is_down = False

    @property
    def hotkey_name(self) -> str:
        return self._canonical

    @property
    def display_name(self) -> str:
        return hotkey_display_name(self._canonical)

    def set_hotkey(self, hotkey: str) -> None:
        """執行期間切換熱鍵，毋須重裝事件監聽。"""
        canonical = resolve_hotkey_name(hotkey)
        self._canonical = canonical
        self._keycode = _KEYCODE_OPTIONS[canonical]
        self._is_right_alt = canonical == "right alt"
        self._is_down = False

    def _handle_key_state(self, keycode: int, is_down: bool, is_repeat: bool = False) -> bool:
        """更新按鍵狀態並放入事件；回傳此次事件是否屬於目前熱鍵。"""
        if keycode != self._keycode:
            return False
        if self._is_right_alt and keycode != _RIGHT_OPTION_KEYCODE:
            return False

        if is_down:
            if not self._is_down and not is_repeat:
                self._is_down = True
                self._events.put("press")
        elif self._is_down:
            self._is_down = False
            self._events.put("release")
        return True

    # ------------------------------------------------------------------
    # Quartz 事件回呼及執行迴圈
    # ------------------------------------------------------------------
    def _tap_callback(self, _proxy: object, event_type: int, event: object, _refcon: object) -> object:
        """只吞掉熱鍵事件；其他按鍵立即放行。"""
        try:
            if event_type in (
                Quartz.kCGEventTapDisabledByTimeout,
                Quartz.kCGEventTapDisabledByUserInput,
            ):
                if self._tap is not None:
                    Quartz.CGEventTapEnable(self._tap, True)
                return event

            keycode = int(
                Quartz.CGEventGetIntegerValueField(event, Quartz.kCGKeyboardEventKeycode)
            )
            if event_type == Quartz.kCGEventFlagsChanged:
                if not self._is_right_alt or keycode != _RIGHT_OPTION_KEYCODE:
                    return event
                # Option 是修飾鍵：一般情況由 flags 判斷；如左 Option 同時按着，
                # 放開右 Option 後 flags 仍是 Alternate，需再查右 Option 的 HID 狀態。
                is_down = bool(
                    Quartz.CGEventGetFlags(event) & Quartz.kCGEventFlagMaskAlternate
                )
                if is_down and self._is_down:
                    is_down = bool(
                        Quartz.CGEventSourceKeyState(
                            Quartz.kCGEventSourceStateHIDSystemState,
                            _RIGHT_OPTION_KEYCODE,
                        )
                    )
                self._handle_key_state(keycode, is_down)
                return None

            if event_type in (Quartz.kCGEventKeyDown, Quartz.kCGEventKeyUp):
                if self._is_right_alt or keycode != self._keycode:
                    return event
                is_down = event_type == Quartz.kCGEventKeyDown
                is_repeat = is_down and bool(
                    Quartz.CGEventGetIntegerValueField(
                        event, Quartz.kCGKeyboardEventAutorepeat
                    )
                )
                self._handle_key_state(keycode, is_down, is_repeat=is_repeat)
                return None
        except Exception:
            logger.debug("macOS 熱鍵回呼發生錯誤。", exc_info=True)
        return event

    def _tap_thread_main(self) -> None:
        """在專屬執行緒建立事件監聽及執行 Core Foundation RunLoop。"""
        try:
            loop = Quartz.CFRunLoopGetCurrent()
            self._run_loop = loop
            event_mask = (
                (1 << Quartz.kCGEventKeyDown)
                | (1 << Quartz.kCGEventKeyUp)
                | (1 << Quartz.kCGEventFlagsChanged)
            )
            self._event_callback_ref = self._tap_callback
            tap = Quartz.CGEventTapCreate(
                Quartz.kCGSessionEventTap,
                Quartz.kCGHeadInsertEventTap,
                Quartz.kCGEventTapOptionDefault,
                event_mask,
                self._event_callback_ref,
                None,
            )
            if tap is None:
                self._start_error = (
                    "CGEventTapCreate 失敗（通常代表未授予「輔助使用」或「輸入監控」權限）"
                )
                return
            source = Quartz.CFMachPortCreateRunLoopSource(None, tap, 0)
            self._tap = tap
            self._tap_source = source
            Quartz.CFRunLoopAddSource(loop, source, Quartz.kCFRunLoopCommonModes)
            Quartz.CGEventTapEnable(tap, True)
            self._ready.set()
            Quartz.CFRunLoopRun()
        except Exception as exc:
            self._start_error = f"事件監聽執行緒發生錯誤：{exc}"
        finally:
            self._ready.set()
            tap = self._tap
            self._tap = None
            self._tap_source = None
            if tap is not None:
                try:
                    Quartz.CGEventTapEnable(tap, False)
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # 事件派發執行緒
    # ------------------------------------------------------------------
    def _dispatch_main(self) -> None:
        while True:
            event = self._events.get()
            if event is None:
                return
            if event == "press":
                callback = self._on_press
                label = "按下"
            else:
                callback = self._on_release
                label = "放開"
            try:
                callback()
            except Exception:
                logger.exception("處理熱鍵%s事件時發生未預期錯誤。", label)

    # ------------------------------------------------------------------
    # 對外控制
    # ------------------------------------------------------------------
    def _prompt_accessibility_if_needed(self) -> None:
        try:
            from ApplicationServices import (
                AXIsProcessTrusted,
                AXIsProcessTrustedWithOptions,
                kAXTrustedCheckOptionPrompt,
            )

            if not AXIsProcessTrusted():
                AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})
        except Exception:
            logger.debug("無法顯示 macOS 輔助使用權限提示。", exc_info=True)

    def start(self) -> None:
        """建立事件監聽並啟動事件派發；失敗時拋出 HotkeyError。"""
        if Quartz is None:
            raise HotkeyError("macOS 版需要 PyObjC；請先執行 pip install -r requirements.txt。")
        if self._tap_thread is not None:
            return

        self._stopping = False
        self._is_down = False
        self._start_error = None
        while not self._events.empty():
            try:
                self._events.get_nowait()
            except queue.Empty:
                break
        self._ready.clear()
        self._prompt_accessibility_if_needed()

        self._dispatcher = threading.Thread(
            target=self._dispatch_main,
            name="hotkey-dispatch",
            daemon=True,
        )
        self._dispatcher.start()
        self._tap_thread = threading.Thread(
            target=self._tap_thread_main,
            name="hotkey-tap",
            daemon=True,
        )
        self._tap_thread.start()

        if not self._ready.wait(timeout=2.0):
            self._start_error = "註冊事件監聽逾時"
        if self._start_error or self._tap is None:
            error = self._start_error or "註冊事件監聽失敗"
            self._cleanup_threads()
            raise HotkeyError(
                f"無法註冊全域熱鍵「{self.display_name}」：{error}\n{_PERMISSION_MESSAGE}"
            )

    def _cleanup_threads(self) -> None:
        self._stopping = True
        thread = self._tap_thread
        self._tap_thread = None
        if thread is not None:
            if thread.is_alive() and self._run_loop is not None:
                try:
                    Quartz.CFRunLoopStop(self._run_loop)
                except Exception:
                    pass
            thread.join(timeout=1.5)

        dispatcher = self._dispatcher
        self._dispatcher = None
        if dispatcher is not None:
            self._events.put(None)
            dispatcher.join(timeout=1.0)

        self._run_loop = None
        self._is_down = False

    def stop(self) -> None:
        """停止事件監聽及派發執行緒；可重複呼叫。"""
        if self._tap_thread is None and self._dispatcher is None:
            return
        self._cleanup_threads()
