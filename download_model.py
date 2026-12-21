"""下載 SenseVoiceSmall（int8，純 CPU）模型。

使用方式：
    python download_model.py

下載順序：
    1. HuggingFace 逐檔下載（只取 model.int8.onnx、tokens.txt 及測試音檔，約 228 MB）
    2. HuggingFace 鏡像 hf-mirror.com
    3. GitHub Release 壓縮包（備用，約 1 GB，只解壓所需檔案）

模型已存在時會直接略過。本程式只使用 Python 標準函式庫，
可在安裝 requirements.txt 之前或之後執行。
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MODEL_NAME = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
DEFAULT_MODEL_DIR = BASE_DIR / "models" / MODEL_NAME

HF_BASE_URL = f"https://huggingface.co/csukuangfj/{MODEL_NAME}/resolve/main"
HF_MIRROR_BASE_URL = f"https://hf-mirror.com/csukuangfj/{MODEL_NAME}/resolve/main"
GITHUB_ARCHIVE_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
    f"{MODEL_NAME}.tar.bz2"
)

REQUIRED_FILES = ("model.int8.onnx", "tokens.txt")
OPTIONAL_FILES = ("test_wavs/yue.wav",)
MIN_MODEL_BYTES = 100 * 1024 * 1024  # int8 模型約 228 MB，低於此值視為不完整
CHUNK_SIZE = 1024 * 1024


def _format_size(num_bytes: float) -> str:
    """把位元組數轉為易讀的 MB 字串。"""
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def _resolve_model_dir() -> Path:
    """讀取 config.json 的 model_dir；讀取失敗時使用預設路徑。"""
    config_path = BASE_DIR / "config.json"
    try:
        data = json.loads(config_path.read_text(encoding="utf-8-sig"))
        configured = Path(str(data.get("model_dir", ""))).expanduser()
        if str(configured) not in ("", "."):
            if not configured.is_absolute():
                configured = BASE_DIR / configured
            return configured
    except (OSError, ValueError, TypeError):
        pass
    return DEFAULT_MODEL_DIR


def _file_ok(relative_path: str, path: Path) -> bool:
    """檢查單一模型檔案是否存在且大小合理。"""
    if not path.is_file():
        return False
    size = path.stat().st_size
    if relative_path == "model.int8.onnx":
        return size >= MIN_MODEL_BYTES
    return size > 0


def _is_ready(model_dir: Path) -> bool:
    """檢查模型是否已完整就緒。"""
    return all(_file_ok(name, model_dir / name) for name in REQUIRED_FILES)


def _print_progress(name: str, received: int, total: int) -> None:
    """在互動終端顯示下載進度；輸出被重導向時保持安靜。"""
    if not sys.stdout.isatty():
        return
    if total > 0:
        percent = received * 100.0 / total
        text = (
            f"  下載 {name}：{percent:5.1f}% "
            f"（{_format_size(received)} / {_format_size(total)}）"
        )
    else:
        text = f"  下載 {name}：{_format_size(received)}"
    print("\r" + text.ljust(72), end="", flush=True)


def _download_file(url: str, dest: Path, timeout: int = 60) -> None:
    """串流下載單一檔案，先寫入 .part，完成後再原子替換。"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "cantonese-voice-input/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, part.open("wb") as out:
            total = int(response.headers.get("Content-Length") or 0)
            received = 0
            last_update = 0.0
            while True:
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                out.write(chunk)
                received += len(chunk)
                now = time.monotonic()
                if now - last_update >= 0.3:
                    _print_progress(dest.name, received, total)
                    last_update = now
            _print_progress(dest.name, received, total)
        if total > 0 and received != total:
            raise OSError(f"下載不完整：預期 {total} bytes，實際收到 {received} bytes")
        os.replace(part, dest)
        if sys.stdout.isatty():
            print()
    except Exception:
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _download_from_hf(model_dir: Path, base_url: str) -> None:
    """從 HuggingFace 或鏡像逐檔下載必要檔案及可選測試音檔。"""
    for name in REQUIRED_FILES:
        dest = model_dir / name
        if _file_ok(name, dest):
            print(f"  [略過] {name} 已存在")
            continue
        print(f"  [下載] {name}")
        _download_file(f"{base_url}/{name}", dest)

    for name in OPTIONAL_FILES:
        dest = model_dir / name
        if _file_ok(name, dest):
            continue
        print(f"  [下載] {name}（測試用，可選）")
        try:
            _download_file(f"{base_url}/{name}", dest)
        except Exception as exc:  # 測試音檔失敗不影響核心功能
            print(f"  [提示] 可選測試音檔下載失敗，不影響使用：{exc}")


def _download_from_github(model_dir: Path) -> None:
    """備用方案：下載 GitHub Release 壓縮包，只解壓所需檔案。"""
    archive_path = model_dir.parent / f"{MODEL_NAME}.tar.bz2"
    print("  [下載] GitHub Release 壓縮包（約 1 GB，需時較長）")
    _download_file(GITHUB_ARCHIVE_URL, archive_path, timeout=120)

    try:
        wanted = ("model.int8.onnx", "tokens.txt", "test_wavs/yue.wav")
        found = {name for name in REQUIRED_FILES if _file_ok(name, model_dir / name)}

        with tarfile.open(archive_path, "r|bz2") as archive:
            for member in archive:
                if not member.isfile():
                    continue
                member_name = member.name.replace("\\", "/")
                matched = next(
                    (name for name in wanted if member_name.endswith(name)),
                    None,
                )
                if matched is None or matched in found:
                    continue

                source = archive.extractfile(member)
                if source is None:
                    continue

                dest = model_dir / matched
                dest.parent.mkdir(parents=True, exist_ok=True)
                part = dest.with_name(dest.name + ".part")
                print(f"  [解壓] {matched}")
                with source, part.open("wb") as out:
                    shutil.copyfileobj(source, out, length=CHUNK_SIZE)
                os.replace(part, dest)
                found.add(matched)

                if all(name in found for name in wanted):
                    break

        missing = [name for name in REQUIRED_FILES if not _file_ok(name, model_dir / name)]
        if missing:
            raise RuntimeError(f"壓縮包內找不到必要檔案：{', '.join(missing)}")
    finally:
        try:
            archive_path.unlink(missing_ok=True)
        except OSError:
            pass


def _print_success(model_dir: Path) -> None:
    print("\n模型已就緒：")
    print(f"  {model_dir}")
    print("\n下一步：")
    print("  1. 測試模型（不需麥克風）：")
    wav_path = model_dir / "test_wavs" / "yue.wav"
    display_path = str(wav_path) if os.name == "nt" else shlex.quote(str(wav_path))
    print(
        "     python main.py --test-wav "
        f"{display_path}"
    )
    print("  2. 啟動語音輸入：")
    print("     python main.py")


def main() -> int:
    model_dir = _resolve_model_dir()
    print(f"模型目錄：{model_dir}")

    if _is_ready(model_dir):
        print("模型已存在，略過下載。")
        _print_success(model_dir)
        return 0

    print("開始下載 SenseVoiceSmall（int8，純 CPU 模型）…")
    model_dir.mkdir(parents=True, exist_ok=True)

    errors: list[str] = []
    sources = (
        ("HuggingFace", HF_BASE_URL),
        ("HuggingFace 鏡像（hf-mirror）", HF_MIRROR_BASE_URL),
    )

    for label, base_url in sources:
        print(f"\n[來源] {label}")
        try:
            _download_from_hf(model_dir, base_url)
            if not _is_ready(model_dir):
                raise RuntimeError("下載完成後仍找不到必要檔案")
            _print_success(model_dir)
            return 0
        except Exception as exc:
            errors.append(f"{label}：{exc}")
            print(f"[失敗] {label}：{exc}")
            print("改用下一個來源…")

    print("\n[來源] GitHub Release（備用）")
    try:
        _download_from_github(model_dir)
        if not _is_ready(model_dir):
            raise RuntimeError("解壓完成後仍找不到必要檔案")
        _print_success(model_dir)
        return 0
    except Exception as exc:
        errors.append(f"GitHub Release：{exc}")
        print(f"[失敗] GitHub Release：{exc}")

    print("\n模型下載失敗，請檢查網絡連線、代理或防火牆設定。")
    for error in errors:
        print(f"  - {error}")
    print("\n亦可手動下載以下兩個檔案並放到：")
    print(f"  {model_dir}")
    print(f"  - {HF_BASE_URL}/model.int8.onnx")
    print(f"  - {HF_BASE_URL}/tokens.txt")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
