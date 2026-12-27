"""離線廣東話語音輸入法：Windows 及 macOS 主程式入口。

使用方式：
    python main.py
        啟動系統托盤及全域 Push-to-Talk 熱鍵。

    python main.py --test-wav <WAV 檔>
        不啟動托盤及麥克風，直接轉寫 16 kHz 單聲道 WAV 檔作快速驗證。
"""

from __future__ import annotations

import argparse
import ctypes
import logging
import os
import sys
import time
import wave
from pathlib import Path

import numpy as np

try:
    import fcntl
except ImportError:  # Windows 沒有 fcntl
    fcntl = None  # type: ignore[assignment]

from voice_input.app import AppController
from voice_input.asr import AsrEngine, AsrError, ModelError
from voice_input.config import AppConfig, ConfigError, USER_DATA_DIR, load_config
from voice_input.hotkey import HotkeyError
from voice_input.text import TextProcessor

logger = logging.getLogger("cantonese_voice_input")

_MUTEX_NAME = "Local\\CantoneseVoiceInputSingleton"
_mutex_handle: int | None = None
_instance_lock_file: object | None = None

# PyInstaller --windowed 打包後沒有主控台，sys.stdout 為 None。
_IS_WINDOWED = bool(getattr(sys, "frozen", False)) and sys.stdout is None
_log_stream: object | None = None


def _log_file_path() -> Path:
    return USER_DATA_DIR / "app.log"


_LOG_MAX_BYTES = 1_000_000


def _rotate_log_if_needed(path: Path) -> None:
    """日誌超過上限時改名為 app.log.1，只保留一份舊檔。"""
    try:
        if path.stat().st_size <= _LOG_MAX_BYTES:
            return
        backup = path.with_name(path.name + ".1")
        backup.unlink(missing_ok=True)
        path.replace(backup)
    except OSError:
        pass


def _configure_logging() -> None:
    global _log_stream
    stream = sys.stdout
    if stream is None:
        # 視窗模式（無主控台）改為寫入日誌檔，並接住原生程式庫的輸出。
        try:
            path = _log_file_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            _rotate_log_if_needed(path)
            _log_stream = path.open("a", encoding="utf-8", buffering=1)
            sys.stdout = _log_stream  # type: ignore[assignment]
            if sys.stderr is None:
                sys.stderr = _log_stream  # type: ignore[assignment]
            stream = _log_stream
        except OSError:
            stream = None

    if stream is None:
        logging.basicConfig(level=logging.INFO, handlers=[logging.NullHandler()])
    else:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(message)s",
            datefmt="%H:%M:%S",
            stream=stream,
        )
    # 避免第三方套件的大量除錯訊息蓋過使用者需要的狀態提示。
    logging.getLogger("PIL").setLevel(logging.WARNING)


def _show_message(title: str, message: str, *, error: bool = True) -> None:
    """視窗模式（雙擊 exe 或開啟 .app）下以對話框提示，否則只靠終端機輸出。"""
    if not _IS_WINDOWED:
        return
    suffix = f"\n\n詳細日誌：{_log_file_path()}" if error else ""
    if sys.platform == "darwin":
        try:
            import subprocess

            icon = "stop" if error else "note"
            script = (
                "on run argv\n"
                "display dialog (item 2 of argv) with title (item 1 of argv) "
                f'buttons {{"確定"}} default button 1 with icon {icon}\n'
                "end run"
            )
            subprocess.run(
                ["osascript", "-e", script, title, f"{message}{suffix}"],
                check=False,
                capture_output=True,
                timeout=120,
            )
        except Exception:
            pass
        return
    try:
        icon = 0x10 if error else 0x40  # MB_ICONERROR / MB_ICONINFORMATION
        ctypes.windll.user32.MessageBoxW(None, f"{message}{suffix}", title, icon)
    except Exception:
        pass


def _acquire_single_instance() -> bool:
    """防止同時啟動多個托盤實例（Windows 用 Mutex，macOS 用檔案鎖）。"""
    global _mutex_handle, _instance_lock_file
    if sys.platform == "darwin" and fcntl is not None:
        lock_file = None
        try:
            USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
            lock_file = (USER_DATA_DIR / ".instance.lock").open("a+", encoding="utf-8")
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if lock_file is not None:
                lock_file.close()
            return False
        except OSError as exc:
            logger.warning("無法建立單一實例檔案鎖，繼續啟動：%s", exc)
            return True
        lock_file.seek(0)
        lock_file.truncate()
        lock_file.write(str(os.getpid()))
        lock_file.flush()
        _instance_lock_file = lock_file
        return True
    if sys.platform != "win32":
        return True

    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
    if not handle:
        # 無法建立 Mutex 時不阻止啟動，讓後續流程正常回報其他錯誤。
        return True
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return False
    _mutex_handle = handle
    return True


def _release_single_instance() -> None:
    global _mutex_handle, _instance_lock_file
    if _instance_lock_file is not None and fcntl is not None:
        try:
            fcntl.flock(_instance_lock_file.fileno(), fcntl.LOCK_UN)  # type: ignore[union-attr]
            _instance_lock_file.close()  # type: ignore[union-attr]
        except OSError:
            pass
        _instance_lock_file = None
    if _mutex_handle is None or sys.platform != "win32":
        return
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.CloseHandle(_mutex_handle)
    _mutex_handle = None


def _read_wav_mono_16k(path: Path) -> np.ndarray:
    """讀取 16 kHz PCM WAV，轉為單聲道 float32 陣列。"""
    try:
        with wave.open(str(path), "rb") as wav_file:
            channels = wav_file.getnchannels()
            sample_width = wav_file.getsampwidth()
            sample_rate = wav_file.getframerate()
            raw_frames = wav_file.readframes(wav_file.getnframes())
    except FileNotFoundError as exc:
        raise ValueError(f"找不到測試音檔：{path}") from exc
    except (wave.Error, OSError) as exc:
        raise ValueError(f"無法讀取 WAV 檔 {path}：{exc}") from exc

    if sample_rate != 16000:
        raise ValueError(f"測試音檔必須為 16000 Hz，目前為 {sample_rate} Hz。")
    if not raw_frames:
        raise ValueError("測試音檔沒有音訊內容。")

    if sample_width == 2:
        samples = np.frombuffer(raw_frames, dtype="<i2").astype(np.float32) / 32768.0
    elif sample_width == 1:
        samples = (np.frombuffer(raw_frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sample_width == 4:
        samples = np.frombuffer(raw_frames, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError("測試音檔僅支援 8 / 16 / 32-bit PCM 格式。")

    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)

    return np.ascontiguousarray(samples, dtype=np.float32)


def _run_test_wav(config: AppConfig, wav_path: Path) -> int:
    """離線轉寫測試 WAV，用於驗證模型、OpenCC 及熱詞流程。"""
    try:
        samples = _read_wav_mono_16k(wav_path)
        processor = TextProcessor(config.opencc_config, config.hotwords_file)
        if processor.hotword_error:
            logger.warning("熱詞檔載入失敗，本次測試停用熱詞：%s", processor.hotword_error)
        engine = AsrEngine(
            model_dir=config.model_dir,
            language=config.language,
            use_itn=config.use_itn,
            num_threads=config.num_threads,
            sample_rate=config.sample_rate,
        )
    except (ValueError, ModelError) as exc:
        logger.error("%s", exc)
        return 2

    try:
        started_at = time.perf_counter()
        raw_text = engine.transcribe(samples)
        elapsed = time.perf_counter() - started_at
    except AsrError as exc:
        logger.error("%s", exc)
        return 3

    final_text = processor.clean(raw_text, apply_hotwords=config.hotwords_enabled)
    print(f"音訊長度：{len(samples) / config.sample_rate:.2f} 秒")
    print(f"轉寫耗時：{elapsed:.2f} 秒（CPU，{config.num_threads} 執行緒）")
    print(f"模型原始輸出：{raw_text}")
    print(f"香港繁體結果：{final_text}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="離線廣東話語音輸入法（Windows／macOS；sherpa-onnx SenseVoiceSmall int8，純 CPU）",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="指定設定檔路徑（預設：使用者資料夾內的 config.json）",
    )
    parser.add_argument(
        "--test-wav",
        type=Path,
        default=None,
        metavar="WAV",
        help="不啟動托盤，直接轉寫 16 kHz 單聲道 WAV 檔作測試",
    )
    parser.add_argument(
        "--edit-hotwords",
        action="store_true",
        help="直接開啟錯字修正表編輯器，關閉後結束（不啟動托盤）",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    _configure_logging()

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        logger.error("設定錯誤：%s", exc)
        _show_message("廣東話語音輸入 - 設定錯誤", f"設定錯誤：{exc}")
        return 2

    if args.edit_hotwords:
        from voice_input.hotwords_editor import run_editor

        run_editor(config.hotwords_file)
        return 0

    if args.test_wav is not None:
        return _run_test_wav(config, args.test_wav)

    if not _acquire_single_instance():
        tray_location = (
            "右上角選單列"
            if sys.platform == "darwin"
            else "右下角系統托盤（可能收在「^」內）"
        )
        logger.error(
            "程式已在執行中（請檢查%s圖示）。若要強制重開，請先從托盤選單退出。",
            tray_location,
        )
        _show_message(
            "廣東話語音輸入",
            f"程式已在執行中，請查看{tray_location}的麥克風圖示。\n"
            "若要重新啟動，請先從托盤選單選「退出」。",
            error=False,
        )
        return 4

    controller: AppController | None = None
    try:
        try:
            controller = AppController(config)
        except ModelError as exc:
            logger.error("模型錯誤：%s", exc)
            _show_message("廣東話語音輸入 - 模型錯誤", f"模型錯誤：{exc}")
            return 3
        except (HotkeyError, ValueError) as exc:
            logger.error("初始化失敗：%s", exc)
            _show_message("廣東話語音輸入 - 初始化失敗", f"初始化失敗：{exc}")
            return 2
        except Exception as exc:
            logger.exception("初始化失敗：%s", exc)
            _show_message("廣東話語音輸入 - 初始化失敗", f"初始化失敗：{exc}")
            return 3

        ok = controller.run()
        if not ok:
            logger.error("程式未能啟動：%s", controller.fatal_error or "未知錯誤")
            _show_message(
                "廣東話語音輸入 - 啟動失敗",
                f"啟動失敗：{controller.fatal_error or '請查看日誌以了解詳情。'}",
            )
    except KeyboardInterrupt:
        logger.info("收到中斷訊號，正在退出…")
        ok = True
    except Exception as exc:
        logger.exception("執行期間發生未預期錯誤：%s", exc)
        ok = False
    finally:
        if controller is not None:
            controller.shutdown()
        _release_single_instance()

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
