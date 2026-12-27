"""載入及驗證 config.json。"""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def _runtime_dirs() -> tuple[Path, Path, Path]:
    """回傳 (程式所在資料夾, 內嵌資源資料夾, 使用者資料夾)。

    原始碼執行時三者皆為專案根目錄；PyInstaller 打包後，
    程式位於 exe 所在位置，內嵌資源在 sys._MEIPASS，
    使用者可編輯的設定及錯字表在 Windows 放在
    %LOCALAPPDATA%\\CantoneseVoiceInput，macOS 則放在
    ~/Library/Application Support/CantoneseVoiceInput。
    """
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        bundle_dir = Path(getattr(sys, "_MEIPASS", exe_dir)).resolve()
        if sys.platform == "darwin":
            user_data_dir = Path.home() / "Library" / "Application Support" / "CantoneseVoiceInput"
        else:
            base = os.environ.get("LOCALAPPDATA") or str(Path.home())
            user_data_dir = Path(base) / "CantoneseVoiceInput"
        return exe_dir, bundle_dir, user_data_dir
    project_dir = Path(__file__).resolve().parent.parent
    return project_dir, project_dir, project_dir


APP_DIR, BUNDLE_DIR, USER_DATA_DIR = _runtime_dirs()
BASE_DIR = USER_DATA_DIR
DEFAULT_CONFIG_PATH = USER_DATA_DIR / "config.json"
DEFAULT_MODEL_DIR = "models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"

SUPPORTED_LANGUAGES = ("auto", "zh", "en", "ja", "ko", "yue")

DEFAULTS: dict[str, Any] = {
    "hotkey": "right alt",
    "model_dir": DEFAULT_MODEL_DIR,
    "language": "yue",
    "use_itn": True,
    "num_threads": 4,
    "sample_rate": 16000,
    "min_record_seconds": 0.4,
    "max_record_seconds": 60.0,
    "paste_delay_ms": 150,
    "opencc_config": "s2hk",
    "sound_enabled": True,
    "hotwords_enabled": True,
    "hotwords_file": "hotwords.json",
    "input_device": "",
}


class ConfigError(Exception):
    """設定檔格式或內容無效。"""


@dataclass(frozen=True)
class AppConfig:
    """應用程式設定；路徑類欄位均已解析為絕對路徑。"""

    hotkey: str
    model_dir: Path
    language: str
    use_itn: bool
    num_threads: int
    sample_rate: int
    min_record_seconds: float
    max_record_seconds: float
    paste_delay_ms: int
    opencc_config: str
    sound_enabled: bool
    hotwords_enabled: bool
    hotwords_file: Path
    input_device: str = ""
    config_path: Path | None = None


def _require_str(data: dict[str, Any], key: str) -> str:
    value = data.get(key, DEFAULTS[key])
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"設定項目「{key}」必須是非空字串。")
    return value.strip()


def _optional_str(data: dict[str, Any], key: str) -> str:
    value = data.get(key, DEFAULTS[key])
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ConfigError(f"設定項目「{key}」必須是字串或 null。")
    return value.strip()


def _require_bool(data: dict[str, Any], key: str) -> bool:
    value = data.get(key, DEFAULTS[key])
    if not isinstance(value, bool):
        raise ConfigError(f"設定項目「{key}」必須是 true 或 false。")
    return value


def _require_int(data: dict[str, Any], key: str, minimum: int, maximum: int | None = None) -> int:
    value = data.get(key, DEFAULTS[key])
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"設定項目「{key}」必須是整數。")
    if value < minimum or (maximum is not None and value > maximum):
        bound = f"{minimum} 至 {maximum}" if maximum is not None else f"不小於 {minimum}"
        raise ConfigError(f"設定項目「{key}」必須{bound}，目前為 {value}。")
    return value


def _require_float(data: dict[str, Any], key: str, minimum: float) -> float:
    value = data.get(key, DEFAULTS[key])
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"設定項目「{key}」必須是數字。")
    result = float(value)
    if result < minimum:
        raise ConfigError(f"設定項目「{key}」必須不小於 {minimum}，目前為 {result}。")
    return result


def prepare_user_data() -> None:
    """打包版首次啟動時，把內嵌的預設設定及錯字表複製到使用者資料夾。"""
    if not getattr(sys, "frozen", False):
        return
    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("config.json", "hotwords.json"):
        target = USER_DATA_DIR / name
        if target.exists():
            continue
        source = BUNDLE_DIR / name
        if source.is_file():
            shutil.copyfile(source, target)


def _resolve_path(base_dir: Path, raw: str) -> Path:
    """相對路徑依序在設定檔資料夾、exe 資料夾、內嵌資源資料夾中尋找。"""
    path = Path(raw).expanduser()
    if path.is_absolute():
        return path.resolve()
    search_dirs: list[Path] = []
    for directory in (base_dir, APP_DIR, BUNDLE_DIR):
        if directory not in search_dirs:
            search_dirs.append(directory)
    for directory in search_dirs:
        candidate = (directory / path).resolve()
        if candidate.exists():
            return candidate
    return (base_dir / path).resolve()


def load_config(path: str | Path | None = None) -> AppConfig:
    """讀取並驗證設定檔；任何錯誤均轉為 ConfigError。"""
    if path is not None:
        config_path = Path(path).expanduser()
    else:
        try:
            prepare_user_data()
        except OSError as exc:
            raise ConfigError(f"無法建立使用者資料夾 {USER_DATA_DIR}：{exc}") from exc
        config_path = DEFAULT_CONFIG_PATH
    config_path = config_path.resolve()
    try:
        raw_text = config_path.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise ConfigError(f"找不到設定檔：{config_path}") from exc
    except OSError as exc:
        raise ConfigError(f"無法讀取設定檔 {config_path}：{exc}") from exc

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"config.json 不是有效的 JSON（第 {exc.lineno} 行，第 {exc.colno} 欄）：{exc.msg}"
        ) from exc

    if not isinstance(data, dict):
        raise ConfigError("config.json 的最外層必須是 JSON 物件。")

    hotkey = _require_str(data, "hotkey")
    language = _require_str(data, "language").lower()
    if language not in SUPPORTED_LANGUAGES:
        raise ConfigError(
            f"設定項目「language」只支援 {', '.join(SUPPORTED_LANGUAGES)}，目前為「{language}」。"
        )

    sample_rate = _require_int(data, "sample_rate", 1)
    if sample_rate != 16000:
        raise ConfigError("SenseVoiceSmall 模型只支援 16000 Hz，請將 sample_rate 設為 16000。")

    min_record = _require_float(data, "min_record_seconds", 0.0)
    max_record = _require_float(data, "max_record_seconds", 0.0)
    if max_record < min_record:
        raise ConfigError("max_record_seconds 不可小於 min_record_seconds。")

    base_dir = config_path.parent
    return AppConfig(
        hotkey=hotkey,
        model_dir=_resolve_path(base_dir, _require_str(data, "model_dir")),
        language=language,
        use_itn=_require_bool(data, "use_itn"),
        num_threads=_require_int(data, "num_threads", 1, 64),
        sample_rate=sample_rate,
        min_record_seconds=min_record,
        max_record_seconds=max_record,
        paste_delay_ms=_require_int(data, "paste_delay_ms", 0, 5000),
        opencc_config=_require_str(data, "opencc_config"),
        sound_enabled=_require_bool(data, "sound_enabled"),
        hotwords_enabled=_require_bool(data, "hotwords_enabled"),
        hotwords_file=_resolve_path(base_dir, _require_str(data, "hotwords_file")),
        input_device=_optional_str(data, "input_device"),
        config_path=config_path,
    )


def save_setting(config_path: Path, key: str, value: Any) -> None:
    """只更新設定檔內指定欄位，保留其餘設定不變；以暫存檔原子替換避免寫壞。"""
    raw_text = config_path.read_text(encoding="utf-8-sig")
    data = json.loads(raw_text)
    if not isinstance(data, dict):
        raise ConfigError("config.json 的最外層必須是 JSON 物件。")
    data[key] = value
    config_path.parent.mkdir(parents=True, exist_ok=True)
    temp = config_path.with_name(config_path.name + ".tmp")
    try:
        temp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temp, config_path)
    except Exception:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
