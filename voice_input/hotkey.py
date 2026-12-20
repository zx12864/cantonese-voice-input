"""全域按鍵監聽：以 Windows 低階鍵盤鉤子實作 Push-to-Talk。

只攔截設定為熱鍵的那顆按鍵（右 Alt 或 F1–F12），其餘按鍵一律照常傳送。
攔截熱鍵可避免右 Alt 放開時啟動目標程式的選單列，確保隨後模擬的 Ctrl+V
能貼上到正確的輸入框。
"""

from __future__ import annotations

import ctypes
import logging
import queue
import sys
import threading
from ctypes import wintypes
from typing import Callable

logger = logging.getLogger(__name__)

_WH_KEYBOARD_LL = 13
_WM_KEYDOWN = 0x0100
_WM_KEYUP = 0x0101
_WM_SYSKEYDOWN = 0x0104
_WM_SYSKEYUP = 0x0105
_WM_QUIT = 0x0012

_VK_LCONTROL = 0xA2
_VK_RMENU = 0xA5

_LRESULT = ctypes.c_ssize_t
_WPARAM = ctypes.c_size_t
_LPARAM = ctypes.c_ssize_t
_LOW_LEVEL_KEYBOARD_PROC = ctypes.WINFUNCTYPE(_LRESULT, ctypes.c_int, _WPARAM, _LPARAM)


class _KbdLlHookStruct(ctypes.Structure):
    """Windows KBDLLHOOKSTRUCT。"""

    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class HotkeyError(Exception):
    """熱鍵名稱無效或無法註冊全域鍵盤監聽。"""


# 可設定為右邊 Alt 或 F1–F12。
_KEY_OPTIONS: dict[str, int] = {
    "right alt": _VK_RMENU,
    "f1": 0x70,
    "f2": 0x71,
    "f3": 0x72,
    "f4": 0x73,
    "f5": 0x74,
    "f6": 0x75,
    "f7": 0x76,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}

_ALIASES = {
    "right alt": "right alt",
    "rightalt": "right alt",
    "alt r": "right alt",
    "alt_r": "right alt",
}

_DISPLAY_NAMES = {"right alt": "右 Alt"}


def resolve_hotkey_name(name: str) -> str:
    """把設定檔中的熱鍵名稱正規化；不支援時拋出 HotkeyError。"""
    normalized = " ".join(name.strip().lower().replace("-", " ").replace("_", " ").split())
    canonical = _ALIASES.get(normalized, normalized)
    if canonical not in _KEY_OPTIONS:
        raise HotkeyError(f"不支援的熱鍵「{name}」，可用值：right alt、f1–f12。")
    return canonical


class HotkeyListener:
    """全域低階鍵盤鉤子；按下及放開各觸發一次回呼，回呼在獨立執行緒執行。"""

    def __init__(
        self,
        hotkey: str,
        on_press: Callable[[], None],
        on_release: Callable[[], None],
    ) -> None:
        self._canonical = resolve_hotkey_name(hotkey)
        self._vk_code = _KEY_OPTIONS[self._canonical]
        self._is_right_alt = self._vk_code == _VK_RMENU
        self._on_press = on_press
        self._on_release = on_release

        self._events: queue.Queue[str | None] = queue.Queue()
        self._dispatcher: threading.Thread | None = None
        self._hook_thread: threading.Thread | None = None
        self._thread_id = 0
        self._hook_handle: int | None = None
        self._hook_proc_ref: object | None = None
        self._ready = threading.Event()
        self._start_error: str | None = None
        self._stopping = False
        self._is_down = False
        self._altgr_passthrough = False

        self._user32 = None
        self._kernel32 = None
        if sys.platform == "win32":
            self._setup_win32()

    def _setup_win32(self) -> None:
        """預先宣告 Win32 API 的參數與回傳型別，避免 64 位元控制代碼被截斷。"""
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32 = self._user32
        kernel32 = self._kernel32

        user32.SetWindowsHookExW.argtypes = [
            ctypes.c_int,
            _LOW_LEVEL_KEYBOARD_PROC,
            wintypes.HMODULE,
            wintypes.DWORD,
        ]
        user32.SetWindowsHookExW.restype = wintypes.HHOOK
        user32.CallNextHookEx.argtypes = [
            wintypes.HHOOK,
            ctypes.c_int,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.CallNextHookEx.restype = ctypes.c_ssize_t
        user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
        user32.UnhookWindowsHookEx.restype = wintypes.BOOL
        user32.GetMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
        ]
        user32.GetMessageW.restype = wintypes.BOOL
        user32.PeekMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
            wintypes.UINT,
        ]
        user32.PeekMessageW.restype = wintypes.BOOL
        user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.TranslateMessage.restype = wintypes.BOOL
        user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        user32.DispatchMessageW.restype = ctypes.c_ssize_t
        user32.PostThreadMessageW.argtypes = [
            wintypes.DWORD,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.PostThreadMessageW.restype = wintypes.BOOL
        user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        user32.GetAsyncKeyState.restype = ctypes.c_short

        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        kernel32.GetCurrentThreadId.argtypes = []
        kernel32.GetCurrentThreadId.restype = wintypes.DWORD

    @property
    def hotkey_name(self) -> str:
        return self._canonical

    @property
    def display_name(self) -> str:
        return _DISPLAY_NAMES.get(self._canonical, self._canonical.upper())

    def set_hotkey(self, hotkey: str) -> None:
        """執行期間切換熱鍵，毋須重裝鍵盤鉤子；名稱無效時拋出 HotkeyError。"""
        canonical = resolve_hotkey_name(hotkey)
        vk_code = _KEY_OPTIONS[canonical]
        self._canonical = canonical
        self._is_right_alt = vk_code == _VK_RMENU
        self._vk_code = vk_code
        self._is_down = False
        self._altgr_passthrough = False

    # ------------------------------------------------------------------
    # 鍵盤鉤子執行緒
    # ------------------------------------------------------------------
    def _hook_proc(self, n_code: int, w_param: int, l_param: int) -> int:
        """低階鍵盤鉤子回呼：只吞掉熱鍵事件，其他按鍵立即放行。"""
        user32 = self._user32
        try:
            if n_code >= 0 and not self._stopping:
                info = ctypes.cast(
                    ctypes.c_void_p(l_param),
                    ctypes.POINTER(_KbdLlHookStruct),
                ).contents
                if info.vkCode == self._vk_code:
                    is_down = w_param in (_WM_KEYDOWN, _WM_SYSKEYDOWN)
                    is_up = w_param in (_WM_KEYUP, _WM_SYSKEYUP)
                    if is_down or is_up:
                        if self._is_right_alt and is_down and not self._is_down:
                            # 同時按住左 Ctrl 代表 AltGr 組合鍵，不作 Push-to-Talk，
                            # 亦不攔截，以免影響歐洲語系鍵盤輸入特殊字元。
                            ctrl_down = bool(user32.GetAsyncKeyState(_VK_LCONTROL) & 0x8000)
                            self._altgr_passthrough = ctrl_down

                        if self._altgr_passthrough:
                            if is_up:
                                self._altgr_passthrough = False
                            return user32.CallNextHookEx(None, n_code, w_param, l_param)

                        if is_down:
                            if not self._is_down:
                                self._is_down = True
                                self._events.put("press")
                        else:
                            if self._is_down:
                                self._is_down = False
                                self._events.put("release")
                        # 回傳非 0 代表吞掉事件，避免目標程式看到右 Alt 或 F9。
                        return 1
        except Exception:
            logger.debug("鍵盤鉤子回呼發生錯誤。", exc_info=True)
        return user32.CallNextHookEx(None, n_code, w_param, l_param)

    def _hook_thread_main(self) -> None:
        """在專屬執行緒安裝鉤子並抽取 Windows 訊息。"""
        try:
            self._thread_id = int(self._kernel32.GetCurrentThreadId())
            # 先建立訊息佇列，確保其他執行緒的 PostThreadMessageW 一定有效。
            msg = wintypes.MSG()
            self._user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)

            hook_proc = _LOW_LEVEL_KEYBOARD_PROC(self._hook_proc)
            self._hook_proc_ref = hook_proc  # 保持參考，避免回呼被回收
            module = self._kernel32.GetModuleHandleW(None)
            hook = self._user32.SetWindowsHookExW(_WH_KEYBOARD_LL, hook_proc, module, 0)
            if not hook:
                error_code = ctypes.get_last_error()
                self._start_error = f"SetWindowsHookExW 失敗：{ctypes.WinError(error_code)}"
                self._ready.set()
                return

            self._hook_handle = hook
            self._ready.set()

            msg = wintypes.MSG()
            while True:
                result = self._user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result == 0 or result == -1:
                    break
                self._user32.TranslateMessage(ctypes.byref(msg))
                self._user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as exc:
            self._start_error = f"鍵盤鉤子執行緒發生錯誤：{exc}"
            self._ready.set()
        finally:
            hook = self._hook_handle
            self._hook_handle = None
            if hook:
                try:
                    self._user32.UnhookWindowsHookEx(hook)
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
    def start(self) -> None:
        """安裝鍵盤鉤子並啟動事件派發；失敗時拋出 HotkeyError。"""
        if self._user32 is None or self._kernel32 is None:
            raise HotkeyError("全域熱鍵功能僅支援 Windows。")
        if self._hook_thread is not None:
            return

        self._stopping = False
        self._is_down = False
        self._altgr_passthrough = False
        self._start_error = None
        self._thread_id = 0
        while not self._events.empty():
            try:
                self._events.get_nowait()
            except queue.Empty:
                break
        self._ready.clear()

        self._dispatcher = threading.Thread(
            target=self._dispatch_main,
            name="hotkey-dispatch",
            daemon=True,
        )
        self._dispatcher.start()
        self._hook_thread = threading.Thread(
            target=self._hook_thread_main,
            name="hotkey-hook",
            daemon=True,
        )
        self._hook_thread.start()

        if not self._ready.wait(timeout=2.0):
            self._start_error = "註冊鍵盤鉤子逾時"
        if self._start_error or self._hook_handle is None:
            error = self._start_error or "註冊鍵盤鉤子失敗"
            self._cleanup_threads()
            raise HotkeyError(
                f"無法註冊全域熱鍵「{self.display_name}」：{error}\n"
                "如上層視窗以管理員身分執行，請同樣以管理員身分啟動本程式。"
            )

    def _cleanup_threads(self) -> None:
        self._stopping = True
        thread = self._hook_thread
        self._hook_thread = None
        if thread is not None:
            if thread.is_alive() and self._thread_id:
                self._user32.PostThreadMessageW(self._thread_id, _WM_QUIT, 0, 0)
            thread.join(timeout=1.5)

        dispatcher = self._dispatcher
        self._dispatcher = None
        if dispatcher is not None:
            self._events.put(None)
            dispatcher.join(timeout=1.0)

        self._thread_id = 0
        self._is_down = False
        self._altgr_passthrough = False

    def stop(self) -> None:
        """移除鍵盤鉤子並停止派發執行緒；可重複呼叫。"""
        if self._hook_thread is None and self._dispatcher is None:
            return
        self._cleanup_threads()
