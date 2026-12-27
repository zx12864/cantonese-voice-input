"""文字後處理：清除模型標籤、簡體轉香港繁體、熱詞修正。"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from opencc import OpenCC

logger = logging.getLogger(__name__)

# SenseVoice 會在文字前附上 <|yue|><|NEUTRAL|><|Speech|><|withitn|> 等標籤。
_MODEL_TAG_RE = re.compile(r"<\|[^|>]*\|>")


class HotwordsError(Exception):
    """熱詞檔無法讀取或格式錯誤。"""


def _load_replacements(path: Path, converter: OpenCC) -> list[tuple[str, str]]:
    """讀取熱詞表並正規化為香港繁體，回傳依詞長降序排列的替換清單。"""
    try:
        raw_text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise HotwordsError(f"找不到熱詞檔：{path}") from exc
    except OSError as exc:
        raise HotwordsError(f"無法讀取熱詞檔 {path}：{exc}") from exc

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise HotwordsError(
            f"hotwords.json 格式錯誤（第 {exc.lineno} 行，第 {exc.colno} 欄）：{exc.msg}"
        ) from exc

    if not isinstance(data, dict):
        raise HotwordsError("hotwords.json 的最外層必須是 JSON 物件。")

    # 支援兩種格式：
    #   1. {"replacements": {"錯詞": "正詞"}}
    #   2. {"錯詞": "正詞"}（忽略以底線開頭的註解欄位）
    if "replacements" in data:
        mapping = data["replacements"]
        if not isinstance(mapping, dict):
            raise HotwordsError("hotwords.json 的 replacements 必須是 JSON 物件。")
    else:
        mapping = {key: value for key, value in data.items() if not str(key).startswith("_")}

    normalized: dict[str, str] = {}
    for wrong, right in mapping.items():
        if not str(wrong).strip():
            continue
        if not isinstance(wrong, str) or not isinstance(right, str):
            raise HotwordsError("熱詞表的鍵與值都必須是字串。")
        # 鍵與值都先轉為香港繁體，方便直接填寫簡體或繁體錯詞。
        wrong_norm = converter.convert(wrong).strip()
        right_norm = converter.convert(right).strip()
        if not wrong_norm or not right_norm or wrong_norm == right_norm:
            continue
        normalized[wrong_norm] = right_norm

    # 長詞優先，避免短詞先被替換而破壞長詞。
    return sorted(normalized.items(), key=lambda item: len(item[0]), reverse=True)


class TextProcessor:
    """把 SenseVoice 原始輸出整理成可直接上屏的香港繁體文字。"""

    def __init__(self, opencc_config: str, hotwords_path: Path) -> None:
        self._hotwords_path = hotwords_path
        self._replacements: list[tuple[str, str]] = []
        self._replacement_map: dict[str, str] = {}
        self._replacement_pattern: re.Pattern[str] | None = None
        self.hotword_error: str | None = None
        try:
            self._converter = OpenCC(opencc_config)
        except Exception as exc:
            raise ValueError(f"無法載入 OpenCC 設定「{opencc_config}」：{exc}") from exc

        try:
            self.reload_hotwords()
        except HotwordsError as exc:
            # 熱詞檔有問題不應令整個輸入法無法啟動，先停用熱詞並記錄原因。
            self.hotword_error = str(exc)
            logger.warning("熱詞檔載入失敗，已停用熱詞：%s", exc)

    @property
    def hotword_count(self) -> int:
        return len(self._replacements)

    def reload_hotwords(self) -> int:
        """重新載入熱詞檔；失敗時保留原有熱詞並拋出 HotwordsError。"""
        replacements = _load_replacements(self._hotwords_path, self._converter)
        self._replacement_map = dict(replacements)
        # 以單一 regex 一次過替換（長詞已排在前面），避免 A→B、B→C 連環替換。
        self._replacement_pattern = (
            re.compile("|".join(re.escape(wrong) for wrong, _ in replacements))
            if replacements
            else None
        )
        self._replacements = replacements
        self.hotword_error = None
        return len(replacements)

    def clean(self, text: str, *, apply_hotwords: bool = True) -> str:
        """移除模型標籤 → 簡轉香港繁體 → 套用熱詞 → 去除首尾空白。"""
        cleaned = _MODEL_TAG_RE.sub("", text or "")
        cleaned = self._converter.convert(cleaned)
        if apply_hotwords and self._replacement_pattern is not None:
            cleaned = self._replacement_pattern.sub(
                lambda match: self._replacement_map.get(match.group(0), match.group(0)),
                cleaned,
            )
        cleaned = cleaned.strip()
        # 靜音或雜訊有時會被模型輸出成「.」「。」等純標點，不應自動上屏。
        if cleaned and not any(char.isalnum() for char in cleaned):
            return ""
        return cleaned
