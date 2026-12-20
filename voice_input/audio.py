"""麥克風錄音：16 kHz、單聲道、float32。"""

from __future__ import annotations

import logging
import threading

import numpy as np
import sounddevice as sd

logger = logging.getLogger(__name__)


class AudioError(Exception):
    """無法開啟或操作麥克風。"""


class AudioRecorder:
    """維持一條 16 kHz 單聲道 float32 麥克風串流，按住時收集音訊，放開時取出。

    為避免部分音效裝置「每次開啟串流都要等 0.5–0.7 秒才開始回呼」，
    串流在啟動時開啟後會一直保持，待命期間的音訊在回呼中直接丟棄，
    不會被複製、儲存或傳送；只有開始錄音後才會收集。
    """

    def __init__(self, sample_rate: int, max_seconds: float) -> None:
        self._sample_rate = sample_rate
        self._max_samples = max(1, int(sample_rate * max_seconds))
        self._frames: list[np.ndarray] = []
        self._captured = 0
        self._recording = False
        self._lock = threading.Lock()
        self._stream_lock = threading.Lock()
        self._stream: sd.InputStream | None = None
        self._status_warned = False

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._recording

    def _callback(self, indata: np.ndarray, frames: int, time_info: object, status: object) -> None:
        """音訊回呼：只在錄音狀態下複製資料，其餘時間立即返回。"""
        if status and not self._status_warned:
            self._status_warned = True
            logger.warning("麥克風狀態提示：%s", status)

        with self._lock:
            if not self._recording:
                return
            remaining = self._max_samples - self._captured
            if remaining <= 0:
                return
            chunk = indata[:remaining, 0].astype(np.float32, copy=True)
            self._frames.append(chunk)
            self._captured += len(chunk)

    def _close_stream_locked(self) -> None:
        """關閉目前串流；呼叫前必須已持有 _stream_lock。"""
        stream = self._stream
        self._stream = None
        if stream is None:
            return
        try:
            stream.stop()
        except Exception as exc:
            logger.debug("停止麥克風串流時出現提示：%s", exc)
        try:
            stream.close()
        except Exception as exc:
            logger.debug("關閉麥克風串流時出現提示：%s", exc)

    def _ensure_stream(self) -> None:
        """確保麥克風串流已開啟並在運行；失敗時拋出 AudioError。"""
        with self._stream_lock:
            if self._stream is not None and self._stream.active:
                return
            if self._stream is not None:
                self._close_stream_locked()

            stream: sd.InputStream | None = None
            try:
                # 不固定 blocksize，交由 PortAudio 採用裝置原生緩衝大小，降低啟動延遲。
                stream = sd.InputStream(
                    samplerate=self._sample_rate,
                    channels=1,
                    dtype="float32",
                    callback=self._callback,
                )
                stream.start()
            except Exception as exc:
                if stream is not None:
                    try:
                        stream.close()
                    except Exception:
                        pass
                raise AudioError(f"無法開啟麥克風：{exc}") from exc
            self._stream = stream

    def prepare(self) -> None:
        """在程式啟動時預先開啟麥克風串流；失敗只記錄除錯訊息，不阻止程式啟動。"""
        try:
            self._ensure_stream()
        except AudioError as exc:
            logger.debug("預先開啟麥克風失敗，正式錄音時再嘗試：%s", exc)

    def start(self) -> None:
        """開始收集音訊；若尚未有串流會即時嘗試開啟，失敗時拋出 AudioError。"""
        with self._lock:
            if self._recording:
                raise AudioError("麥克風錄音已在進行中。")

        self._ensure_stream()
        self._status_warned = False
        with self._lock:
            self._frames = []
            self._captured = 0
            self._recording = True

    def stop(self) -> np.ndarray:
        """停止收集並回傳一維 float32 音訊（可能為空陣列）；麥克風串流保持開啟。"""
        with self._lock:
            if not self._recording:
                return np.empty(0, dtype=np.float32)
            self._recording = False
            frames = self._frames
            self._frames = []
            self._captured = 0

        if not frames:
            return np.empty(0, dtype=np.float32)
        audio = np.concatenate(frames).astype(np.float32, copy=False)
        return np.ascontiguousarray(audio)

    def cancel(self) -> None:
        """取消目前錄音並丟棄已收集的音訊；麥克風串流保持開啟。"""
        with self._lock:
            self._recording = False
            self._frames = []
            self._captured = 0

    def close(self) -> None:
        """關閉麥克風串流；程式退出時呼叫。"""
        self.cancel()
        with self._stream_lock:
            self._close_stream_locked()
