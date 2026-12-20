"""sherpa-onnx SenseVoiceSmall（int8，純 CPU）語音識別封裝。"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import sherpa_onnx

MODEL_FILENAME = "model.int8.onnx"
TOKENS_FILENAME = "tokens.txt"


class ModelError(Exception):
    """模型檔案缺失或載入失敗。"""


class AsrError(Exception):
    """語音識別過程失敗。"""


class AsrEngine:
    """載入量化 SenseVoiceSmall 模型，並以 CPU 執行離線識別。"""

    def __init__(
        self,
        model_dir: Path,
        language: str,
        use_itn: bool,
        num_threads: int,
        sample_rate: int,
    ) -> None:
        self._sample_rate = sample_rate
        model_path = model_dir / MODEL_FILENAME
        tokens_path = model_dir / TOKENS_FILENAME

        if not model_path.is_file() or model_path.stat().st_size == 0:
            raise ModelError(
                f"找不到模型檔案：{model_path}\n請先在專案目錄執行：python download_model.py"
            )
        if not tokens_path.is_file() or tokens_path.stat().st_size == 0:
            raise ModelError(
                f"找不到詞彙檔：{tokens_path}\n請先在專案目錄執行：python download_model.py"
            )

        try:
            # provider="cpu" 強制使用 CPU；sherpa-onnx 不安裝 CUDA/ROCm 亦可運行。
            self._recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=str(model_path),
                tokens=str(tokens_path),
                num_threads=num_threads,
                provider="cpu",
                language=language,
                use_itn=use_itn,
                debug=False,
                sample_rate=sample_rate,
            )
        except Exception as exc:
            raise ModelError(f"載入語音模型失敗：{exc}") from exc

    def transcribe(self, samples: np.ndarray) -> str:
        """辨識單聲道 float32 音訊，回傳模型原始輸出（未經 OpenCC 處理）。"""
        if samples is None or len(samples) == 0:
            return ""
        audio = np.ascontiguousarray(samples, dtype=np.float32)
        try:
            stream = self._recognizer.create_stream()
            stream.accept_waveform(self._sample_rate, audio)
            self._recognizer.decode_stream(stream)
            return (stream.result.text or "").strip()
        except Exception as exc:
            raise AsrError(f"語音識別失敗：{exc}") from exc
