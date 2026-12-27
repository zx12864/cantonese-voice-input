"""應用程式控制器：狀態機、托盤圖示、音效提示與轉寫流程。"""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time
from enum import Enum
from pathlib import Path
from typing import Callable

import numpy as np
import pystray
from PIL import Image, ImageDraw

try:
    import winsound
except ImportError:  # 僅 Windows 提供；macOS 改用系統音效檔
    winsound = None  # type: ignore[assignment]

from . import autostart
from .asr import AsrEngine, AsrError
from .audio import AudioError, AudioRecorder, list_input_devices
from .clipboard import ClipboardError, ClipboardPaster
from .config import AppConfig, save_setting
from .hotkey import (
    HOTKEY_CHOICES,
    HotkeyError,
    HotkeyListener,
    hotkey_display_name,
)
from .hotwords_editor import open_editor
from .text import HotwordsError, TextProcessor

logger = logging.getLogger(__name__)


class AppState(Enum):
    LOADING = "載入中"
    IDLE = "待命"
    RECORDING = "錄音中"
    PROCESSING = "轉寫中"


_ICON_COLORS = {
    AppState.LOADING: (107, 114, 128, 255),  # 灰色：載入模型中
    AppState.IDLE: (37, 99, 235, 255),       # 藍色：待命
    AppState.RECORDING: (220, 38, 38, 255),  # 紅色：錄音中
    AppState.PROCESSING: (217, 119, 6, 255), # 橙色：轉寫中
}

_BEEP_PARAMS = {
    "start": (880, 80),   # 開始錄音：「叮」
    "done": (660, 80),    # 上屏完成
    "short": (440, 60),   # 錄音過短，忽略
    "error": (300, 180),  # 發生錯誤
}

_MAC_SOUND_FILES = {
    "start": "/System/Library/Sounds/Tink.aiff",
    "done": "/System/Library/Sounds/Glass.aiff",
    "short": "/System/Library/Sounds/Pop.aiff",
    "error": "/System/Library/Sounds/Basso.aiff",
}


def _create_icon_image(color: tuple[int, int, int, int]) -> Image.Image:
    """以 Pillow 動態繪製 64×64 麥克風托盤圖示，免卻額外圖像檔。"""
    size = 64
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # 圓形底色
    draw.ellipse((2, 2, size - 3, size - 3), fill=color)
    # 麥克風收音頭
    draw.rounded_rectangle((25, 11, 39, 37), radius=7, fill=(255, 255, 255, 255))
    # 麥克風支架與底座
    draw.arc((18, 20, 46, 47), start=0, end=180, fill=(255, 255, 255, 255), width=3)
    draw.line((32, 47, 32, 54), fill=(255, 255, 255, 255), width=3)
    draw.line((24, 55, 40, 55), fill=(255, 255, 255, 255), width=3)
    return image


class AppController:
    """協調全域熱鍵、錄音、CPU 轉寫、文字後處理、剪貼簿上屏及托盤介面。"""

    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._state = AppState.LOADING
        self._state_lock = threading.Lock()
        self._tray_lock = threading.Lock()
        self._shutting_down = False
        self._fatal_error: str | None = None

        self._sound_enabled = config.sound_enabled
        self._hotwords_enabled = config.hotwords_enabled
        self._icon_images = {
            state: _create_icon_image(color) for state, color in _ICON_COLORS.items()
        }

        # 先驗證 OpenCC 設定及熱鍵名稱；模型在托盤顯示後才於背景載入，
        # 避免啟動時要等 5–10 秒才見到圖示。
        self._processor = TextProcessor(config.opencc_config, config.hotwords_file)
        self._hotkey = HotkeyListener(
            config.hotkey,
            on_press=self._on_hotkey_press,
            on_release=self._on_hotkey_release,
        )
        self._watch_stop = threading.Event()
        self._watch_thread: threading.Thread | None = None
        self._max_record_timer: threading.Timer | None = None
        self._loader_thread: threading.Thread | None = None
        self._last_hotwords_signature = self._hotwords_signature()
        self._asr: AsrEngine | None = None

        self._recorder = AudioRecorder(
            config.sample_rate,
            config.max_record_seconds,
            config.input_device,
        )
        self._recorder.prepare()
        self._input_device_name = self._recorder.device_name
        self._paster = ClipboardPaster(config.paste_delay_ms)
        try:
            self._autostart_enabled = autostart.is_enabled()
        except Exception:
            self._autostart_enabled = False
        self._editor_thread: threading.Thread | None = None
        self._editor_process: subprocess.Popen[bytes] | None = None
        self._tray = self._build_tray()

    @property
    def fatal_error(self) -> str | None:
        return self._fatal_error

    # ------------------------------------------------------------------
    # 托盤介面
    # ------------------------------------------------------------------
    def _tooltip(self, state: AppState) -> str:
        if state is AppState.LOADING:
            return "廣東話語音輸入｜正在載入語音模型…"
        return f"廣東話語音輸入｜{state.value}（按住「{self._hotkey.display_name}」說話）"

    def _hotkey_menu_item(self, key: str) -> pystray.MenuItem:
        def handler(icon: object, item: object) -> None:
            self._change_hotkey(key)

        return pystray.MenuItem(
            hotkey_display_name(key),
            handler,
            checked=lambda item, key=key: self._hotkey.hotkey_name == key,
            radio=True,
        )

    def _microphone_menu_item(self, name: str, label: str) -> pystray.MenuItem:
        def handler(icon: object, item: object) -> None:
            self._change_microphone(name)

        return pystray.MenuItem(
            label,
            handler,
            checked=lambda item, name=name: self._input_device_name == name,
            radio=True,
        )

    def _build_tray(self) -> pystray.Icon:
        hotkey_menu = pystray.Menu(*[self._hotkey_menu_item(key) for key in HOTKEY_CHOICES])

        microphone_items = [self._microphone_menu_item("", "系統預設")]
        seen_labels: set[str] = set()
        for _index, label in list_input_devices():
            if label in seen_labels:
                continue
            seen_labels.add(label)
            microphone_items.append(self._microphone_menu_item(label, label))
        microphone_menu = pystray.Menu(*microphone_items)

        menu = pystray.Menu(
            pystray.MenuItem(
                lambda item: f"狀態：{self._get_state().value}",
                None,
                enabled=False,
            ),
            pystray.MenuItem(
                lambda item: f"熱鍵：按住「{self._hotkey.display_name}」說話",
                hotkey_menu,
            ),
            pystray.MenuItem(
                lambda item: f"麥克風：{self._input_device_name or '系統預設'}",
                microphone_menu,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "錯字修正",
                self._toggle_hotwords,
                checked=lambda item: self._hotwords_enabled,
            ),
            pystray.MenuItem(
                "提示音效",
                self._toggle_sound,
                checked=lambda item: self._sound_enabled,
            ),
            pystray.MenuItem("編輯錯字修正表…", self._open_hotwords_editor),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "開機自動啟動",
                self._toggle_autostart,
                checked=lambda item: self._autostart_enabled,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", self._quit),
        )
        return pystray.Icon(
            "cantonese_voice_input",
            self._icon_images[AppState.LOADING],
            self._tooltip(AppState.LOADING),
            menu,
        )

    def _get_state(self) -> AppState:
        with self._state_lock:
            return self._state

    def _on_main_thread(self, callback: Callable[..., None], *args: object) -> None:
        """macOS 的 AppKit 控制項只在主執行緒操作；其他平台直接呼叫。"""
        if sys.platform == "darwin" and threading.current_thread() is not threading.main_thread():
            try:
                from PyObjCTools import AppHelper

                AppHelper.callAfter(callback, *args)
                return
            except Exception:
                logger.debug("無法排程到主執行緒，改為直接執行。", exc_info=True)
        callback(*args)

    def _refresh_tray(self) -> None:
        icon = self._tray
        if icon is None:
            return
        self._on_main_thread(self._apply_tray_refresh)

    def _apply_tray_refresh(self) -> None:
        icon = self._tray
        if icon is None:
            return
        state = self._get_state()
        try:
            with self._tray_lock:
                icon.icon = self._icon_images[state]
                icon.title = self._tooltip(state)
                icon.update_menu()
        except Exception:
            logger.debug("更新托盤狀態時發生錯誤。", exc_info=True)

    def _refresh_menu(self) -> None:
        icon = self._tray
        if icon is None:
            return
        self._on_main_thread(self._apply_menu_refresh)

    def _apply_menu_refresh(self) -> None:
        icon = self._tray
        if icon is None:
            return
        try:
            with self._tray_lock:
                icon.update_menu()
        except Exception:
            logger.debug("更新托盤選單時發生錯誤。", exc_info=True)

    def _notify(self, title: str, message: str) -> None:
        icon = self._tray
        if icon is None:
            return
        try:
            icon.notify(message, title)
        except Exception:
            logger.debug("無法顯示托盤通知。", exc_info=True)

    def _toggle_hotwords(self, icon: object, item: object) -> None:
        self._hotwords_enabled = not self._hotwords_enabled
        logger.info("錯字修正：%s", "開啟" if self._hotwords_enabled else "關閉")
        self._refresh_menu()

    def _toggle_sound(self, icon: object, item: object) -> None:
        self._sound_enabled = not self._sound_enabled
        logger.info("提示音效：%s", "開啟" if self._sound_enabled else "關閉")
        self._refresh_menu()

    def _change_hotkey(self, hotkey: str) -> None:
        """即時切換熱鍵並寫回設定檔，毋須重啟程式。"""
        try:
            self._hotkey.set_hotkey(hotkey)
        except HotkeyError as exc:
            logger.error("更改熱鍵失敗：%s", exc)
            self._notify("更改熱鍵失敗", str(exc))
            return

        logger.info("熱鍵已更改：按住「%s」說話。", self._hotkey.display_name)
        config_path = self._config.config_path
        if config_path is not None:
            try:
                save_setting(config_path, "hotkey", self._hotkey.hotkey_name)
            except Exception as exc:
                logger.error("儲存熱鍵設定失敗：%s", exc)
                self._notify("未能儲存設定", f"今次會使用新熱鍵，但重開後未必保留：{exc}")
        self._refresh_tray()
        self._notify("熱鍵已更改", f"以後按住「{self._hotkey.display_name}」說話。")

    def _change_microphone(self, device_name: str) -> None:
        """即時切換麥克風並記入設定檔。"""
        try:
            self._recorder.set_device(device_name)
        except AudioError as exc:
            logger.error("切換麥克風失敗：%s", exc)
            self._notify("切換麥克風失敗", str(exc))
            self._refresh_menu()
            return

        self._input_device_name = self._recorder.device_name
        label = self._input_device_name or "系統預設"
        logger.info("麥克風已切換：%s", label)
        config_path = self._config.config_path
        if config_path is not None:
            try:
                save_setting(config_path, "input_device", self._input_device_name)
            except Exception as exc:
                logger.error("儲存麥克風設定失敗：%s", exc)
                self._notify("未能儲存設定", f"今次會使用新麥克風，但重開後未必保留：{exc}")
        self._refresh_tray()
        self._notify("麥克風已切換", f"已選用：{label}")

    def _toggle_autostart(self, icon: object, item: object) -> None:
        target = not self._autostart_enabled
        try:
            autostart.set_enabled(target)
        except Exception as exc:
            logger.error("設定開機自動啟動失敗：%s", exc)
            self._notify("設定失敗", f"無法更改開機自動啟動：{exc}")
            return
        self._autostart_enabled = target
        logger.info("開機自動啟動：%s", "開啟" if target else "關閉")
        self._refresh_menu()
        self._notify("開機自動啟動", "已開啟，下次開機自動常駐。" if target else "已關閉。")

    def _open_hotwords_editor(self, icon: object, item: object) -> None:
        if sys.platform == "darwin":
            # macOS 的 Tk 必須在主執行緒建立視窗；以獨立程序開啟可避免與
            # AppKit 選單迴圈及 pystray 的執行緒衝突。
            process = self._editor_process
            if process is not None and process.poll() is None:
                self._notify("錯字修正表", "編輯器已經開啟，請在 Dock 查看該視窗。")
                return
            config_path = self._config.config_path
            if getattr(sys, "frozen", False):
                command = [sys.executable]
            else:
                command = [sys.executable, str(Path(__file__).resolve().parent.parent / "main.py")]
            if config_path is not None:
                command.extend(["--config", str(config_path)])
            command.append("--edit-hotwords")
            try:
                self._editor_process = subprocess.Popen(command)
            except OSError as exc:
                logger.error("無法開啟錯字修正表編輯器：%s", exc)
                self._notify("無法開啟編輯器", str(exc))
                return
            logger.info("已開啟錯字修正表編輯器：%s", self._config.hotwords_file)
            return

        thread = self._editor_thread
        if thread is not None and thread.is_alive():
            self._notify("錯字修正表", "編輯器已經開啟，請在 Dock／工作列查看該視窗。")
            return
        path = self._config.hotwords_file
        self._editor_thread = open_editor(path)
        logger.info("已開啟錯字修正表編輯器：%s", path)

    def _hotwords_signature(self) -> tuple[int, int] | None:
        try:
            stat = self._config.hotwords_file.stat()
        except OSError:
            return None
        return (stat.st_mtime_ns, stat.st_size)

    def _start_hotwords_watcher(self) -> None:
        self._last_hotwords_signature = self._hotwords_signature()
        self._watch_stop.clear()
        self._watch_thread = threading.Thread(
            target=self._watch_hotwords_file,
            name="hotwords-watch",
            daemon=True,
        )
        self._watch_thread.start()

    def _watch_hotwords_file(self) -> None:
        """定時檢查錯字表是否有改動，儲存後自動重新載入。"""
        while not self._watch_stop.wait(1.0):
            signature = self._hotwords_signature()
            if signature is None or signature == self._last_hotwords_signature:
                continue
            self._last_hotwords_signature = signature
            try:
                count = self._processor.reload_hotwords()
            except HotwordsError as exc:
                logger.error("重新載入錯字修正失敗：%s", exc)
                self._notify("錯字修正載入失敗", str(exc))
                continue
            logger.info("錯字修正已自動重新載入，共 %d 條規則。", count)
            self._notify("錯字修正已更新", f"已套用 {count} 條修正規則。")

    def _quit(self, icon: object, item: object) -> None:
        logger.info("收到退出指令，正在關閉…")
        self.shutdown()

    def _on_tray_ready(self, icon: pystray.Icon) -> None:
        """pystray 在圖示就緒後呼叫此函式（於獨立執行緒）。"""
        try:
            self._on_main_thread(self._show_tray_icon, icon)
            if self._fatal_error is not None:
                return
            self._refresh_tray()
            # 立即顯示灰色「載入中」圖示，模型於背景載入完成後才註冊熱鍵。
            self._loader_thread = threading.Thread(
                target=self._load_engine,
                name="engine-loader",
                daemon=True,
            )
            self._loader_thread.start()
        except Exception as exc:
            self._fatal_error = str(exc)
            logger.error("顯示托盤圖示失敗：%s", exc)
            self._notify("啟動失敗", str(exc))
            self.shutdown()

    def _load_engine(self) -> None:
        """背景載入語音模型並預熱；成功後轉為待命及註冊全域熱鍵。"""
        config = self._config
        logger.info("正在載入 SenseVoiceSmall（int8，CPU，%d 執行緒）…", config.num_threads)
        try:
            asr = AsrEngine(
                model_dir=config.model_dir,
                language=config.language,
                use_itn=config.use_itn,
                num_threads=config.num_threads,
                sample_rate=config.sample_rate,
            )
        except Exception as exc:
            if self._shutting_down:
                return
            self._fatal_error = str(exc)
            logger.error("載入語音模型失敗：%s", exc)
            self._notify("模型錯誤", str(exc))
            self.shutdown()
            return

        if self._shutting_down:
            return
        logger.info("模型載入完成，正在預熱…")
        # 以 0.5 秒靜音預熱，令第一次正式轉寫唔會特別慢。
        try:
            asr.transcribe(np.zeros(int(config.sample_rate * 0.5), dtype=np.float32))
        except AsrError as exc:
            logger.warning("模型預熱時發生錯誤（正式使用時會再嘗試）：%s", exc)

        if self._shutting_down:
            return
        self._asr = asr
        with self._state_lock:
            if self._shutting_down:
                return
            self._state = AppState.IDLE
        self._refresh_tray()
        if self._shutting_down:
            return
        try:
            self._hotkey.start()
        except Exception as exc:
            self._fatal_error = str(exc)
            logger.error("啟動全域熱鍵失敗：%s", exc)
            self._notify("啟動失敗", str(exc))
            self.shutdown()
            return
        if self._shutting_down:
            # 載入期間剛剛收到退出指令：即時移除已註冊的熱鍵。
            self._hotkey.stop()
            return
        logger.info(
            "全域熱鍵已註冊：按住「%s」說話，放開後自動轉寫及貼上。",
            self._hotkey.display_name,
        )
        if self._processor.hotword_error:
            self._notify(
                "錯字修正載入失敗",
                f"已停用錯字修正：{self._processor.hotword_error}",
            )
        self._start_hotwords_watcher()

    def _show_tray_icon(self, icon: pystray.Icon) -> None:
        try:
            icon.visible = True
            self._apply_tray_refresh()
        except Exception as exc:
            self._fatal_error = str(exc)
            logger.error("顯示選單列圖示失敗：%s", exc)
            self._notify("啟動失敗", str(exc))
            self.shutdown()

    # ------------------------------------------------------------------
    # 音效與狀態
    # ------------------------------------------------------------------
    def _beep(self, kind: str) -> None:
        """以背景執行緒播放簡短提示音，不阻塞錄音或轉寫。"""
        if not self._sound_enabled:
            return
        if winsound is not None:
            frequency, duration = _BEEP_PARAMS[kind]

            def play() -> None:
                try:
                    winsound.Beep(frequency, duration)
                except Exception:
                    pass

        elif sys.platform == "darwin":
            sound_file = _MAC_SOUND_FILES[kind]

            def play() -> None:
                try:
                    subprocess.run(
                        ["/usr/bin/afplay", sound_file],
                        check=False,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                except Exception:
                    pass

        else:
            return
        threading.Thread(target=play, daemon=True, name="beep").start()

    # ------------------------------------------------------------------
    # 全域熱鍵回呼（由後端的派發執行緒呼叫）
    # ------------------------------------------------------------------
    def _on_hotkey_press(self) -> None:
        error: AudioError | None = None
        previous_device = self._input_device_name
        with self._state_lock:
            if self._shutting_down or self._state is not AppState.IDLE:
                # 正在轉寫或已在錄音時，忽略新的按下事件。
                return
            try:
                self._recorder.start()
            except AudioError as exc:
                error = exc
            else:
                self._state = AppState.RECORDING

        if error is not None:
            logger.error("%s", error)
            self._beep("error")
            self._notify("無法開始錄音", str(error))
            self._refresh_tray()
            return

        if self._recorder.device_name != previous_device:
            self._handle_microphone_fallback(previous_device)

        self._schedule_max_record_timer()
        logger.info("開始錄音…（放開「%s」結束）", self._hotkey.display_name)
        self._beep("start")
        self._refresh_tray()

    def _handle_microphone_fallback(self, previous_device: str) -> None:
        """所選麥克風已被拔除或停用時改用系統預設，更新介面和設定。"""
        self._input_device_name = self._recorder.device_name
        logger.info("麥克風「%s」不可用，已改用系統預設。", previous_device)
        config_path = self._config.config_path
        if config_path is not None:
            try:
                save_setting(config_path, "input_device", self._input_device_name)
            except Exception as exc:
                logger.error("儲存麥克風設定失敗：%s", exc)
        self._notify("已改用系統預設麥克風", f"找不到「{previous_device}」，可能已拔除或停用。")
        self._refresh_menu()

    def _schedule_max_record_timer(self) -> None:
        """到達最長錄音時間時自動停止並轉寫，避免音訊被靜靜截斷。"""
        self._cancel_max_record_timer()
        max_seconds = self._config.max_record_seconds
        if max_seconds <= 0:
            return
        timer = threading.Timer(max_seconds, self._on_max_record_reached)
        timer.daemon = True
        timer.name = "max-record-timer"
        self._max_record_timer = timer
        timer.start()

    def _cancel_max_record_timer(self) -> None:
        timer = self._max_record_timer
        self._max_record_timer = None
        if timer is not None:
            timer.cancel()

    def _on_max_record_reached(self) -> None:
        self._finish_recording(auto_stopped=True)

    def _on_hotkey_release(self) -> None:
        self._finish_recording(auto_stopped=False)

    def _finish_recording(self, *, auto_stopped: bool) -> None:
        self._cancel_max_record_timer()
        stop_error: Exception | None = None
        too_short = False
        duration = 0.0
        samples = np.empty(0, dtype=np.float32)

        with self._state_lock:
            if self._shutting_down or self._state is not AppState.RECORDING:
                return
            try:
                samples = self._recorder.stop()
            except Exception as exc:
                stop_error = exc
                self._state = AppState.IDLE
            else:
                duration = len(samples) / float(self._config.sample_rate)
                if duration < self._config.min_record_seconds:
                    # 按住時間不足 0.4 秒：忽略，不送入模型。
                    too_short = True
                    self._state = AppState.IDLE
                else:
                    self._state = AppState.PROCESSING

        if stop_error is not None:
            logger.error("停止錄音失敗：%s", stop_error)
            self._beep("error")
            self._notify("錄音失敗", f"停止麥克風時發生錯誤：{stop_error}")
            self._refresh_tray()
            return

        if too_short:
            logger.info(
                "錄音時間過短（%.2f 秒，少於 %.2f 秒），已忽略。",
                duration,
                self._config.min_record_seconds,
            )
            self._beep("short")
            self._refresh_tray()
            return

        if auto_stopped:
            logger.warning(
                "錄音已達上限 %.1f 秒，自動停止並開始轉寫。",
                self._config.max_record_seconds,
            )
            self._notify(
                "錄音已達上限",
                f"已自動停止錄音並開始轉寫（上限 {self._config.max_record_seconds:g} 秒）。",
            )

        logger.info("錄音結束（%.2f 秒），正在轉寫…", duration)
        self._refresh_tray()
        threading.Thread(
            target=self._transcribe_and_paste,
            args=(samples,),
            daemon=True,
            name="asr-worker",
        ).start()

    # ------------------------------------------------------------------
    # 背景轉寫與上屏
    # ------------------------------------------------------------------
    def _transcribe_and_paste(self, samples: np.ndarray) -> None:
        try:
            asr = self._asr
            if asr is None:
                raise AsrError("語音模型尚未載入完成。")
            started_at = time.perf_counter()
            raw_text = asr.transcribe(samples)
            text = self._processor.clean(
                raw_text,
                apply_hotwords=self._hotwords_enabled,
            )
            elapsed = time.perf_counter() - started_at

            if not text:
                logger.info("未識別到文字（耗時 %.2f 秒），已忽略。", elapsed)
                return

            # 為保私隱，日誌只記錄耗時及字數，不寫入辨識文字內容。
            logger.info("識別完成（耗時 %.2f 秒，%d 字）。", elapsed, len(text))
            if self._shutting_down:
                return

            try:
                self._paster.paste_text(text)
            except ClipboardError as exc:
                logger.error("自動貼上失敗：%s", exc)
                logger.error("未能上屏的文字共 %d 字。", len(text))
                self._beep("error")
                self._notify("自動貼上失敗", f"{exc}\n文字：{text}")
            else:
                self._beep("done")
                logger.info("已自動貼上到目前視窗。")
        except AsrError as exc:
            logger.error("%s", exc)
            self._beep("error")
            self._notify("語音識別失敗", str(exc))
        except Exception as exc:
            logger.exception("轉寫流程發生未預期錯誤：%s", exc)
            self._beep("error")
            self._notify("轉寫失敗", "發生未預期錯誤，詳情請查看終端機訊息。")
        finally:
            with self._state_lock:
                if self._state is AppState.PROCESSING:
                    self._state = AppState.IDLE
            if not self._shutting_down:
                self._refresh_tray()

    # ------------------------------------------------------------------
    # 啟動與關閉
    # ------------------------------------------------------------------
    def run(self) -> bool:
        """啟動托盤訊息迴圈；正常退出回傳 True，啟動失敗回傳 False。"""
        logger.info("系統托盤已啟動，右鍵圖示可切換熱鍵／錯字修正／音效或退出。")
        try:
            self._tray.run(setup=self._on_tray_ready)
        finally:
            if not self._shutting_down:
                self.shutdown()
        return self._fatal_error is None

    def shutdown(self) -> None:
        """停止熱鍵監聽、取消錄音並關閉托盤；可重複呼叫。"""
        with self._state_lock:
            if self._shutting_down:
                return
            self._shutting_down = True

        logger.info("正在停止服務…")
        self._cancel_max_record_timer()
        self._watch_stop.set()
        watcher = self._watch_thread
        self._watch_thread = None
        if watcher is not None:
            watcher.join(timeout=1.5)
        try:
            self._hotkey.stop()
        except Exception:
            logger.exception("停止熱鍵監聽時發生錯誤。")
        try:
            self._recorder.close()
        except Exception:
            logger.exception("關閉麥克風時發生錯誤。")
        process = self._editor_process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass
        self._on_main_thread(self._stop_tray)

    def _stop_tray(self) -> None:
        icon = self._tray
        if icon is None:
            return
        try:
            icon.stop()
        except Exception:
            logger.debug("關閉托盤時發生提示。", exc_info=True)
