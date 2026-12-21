# 第三方元件及授權標註

本專案（CantoneseVoiceInput）使用或隨 Windows 執行檔／macOS `.app` 一併發佈以下第三方元件。
各元件的著作權及授權條款均屬原作者所有；完整授權條文已收錄於 [`licenses/`](licenses/) 資料夾。

## 執行時元件（已包含於 `CantoneseVoiceInput.exe` 或 macOS `.app`）

| 元件 | 版本 | 授權 | 用途 / 說明 |
| --- | --- | --- | --- |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (`sherpa-onnx` / `sherpa-onnx-core`) | 2.0.4 | Apache-2.0 | 離線語音識別引擎及 Python 綁定 |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) (`onnxruntime.dll`) | 隨 sherpa-onnx 2.0.4 內附 | MIT | 推論執行引擎 |
| [SenseVoiceSmall](https://huggingface.co/FunAudioLLM/SenseVoiceSmall) int8 模型（經 [sherpa-onnx 版本](https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17) 重新封裝） | 2024-07-17 | [FunASR Model License v1.1](licenses/FunASR-MODEL-LICENSE.txt) | 語音識別模型；原始模型由 Alibaba DAMO Academy / FunAudioLLM 開發，需保留出處標註 |
| [NumPy](https://numpy.org/) | 2.5.5 | BSD-3-Clause（含其他開源元件授權，見 `numpy-LICENSE.txt`） | 音訊陣列運算 |
| [sounddevice](https://github.com/spatialaudio/python-sounddevice) | 0.5.6 | MIT | 麥克風錄音封裝 |
| [PortAudio](https://www.portaudio.com/) | 隨 sounddevice 內附 | MIT | 音效裝置存取 |
| [opencc-python-reimplemented](https://github.com/yichen0831/opencc-python) | 0.1.7 | Apache-2.0 | 簡體轉香港繁體（OpenCC） |
| [pystray](https://github.com/moses-palmer/pystray) | 0.19.5 | LGPL-3.0 | 系統托盤圖示及選單（macOS 使用 PyObjC AppKit 後端） |
| [Pillow](https://python-pillow.org/) | 13.0.0 | MIT-CMU（HPND） | 托盤圖示繪製 |
| [pynput](https://github.com/moses-palmer/pynput) | 1.8.2 | LGPL-3.0 | 模擬 Ctrl+V／Cmd+V 按鍵（macOS 使用 PyObjC Quartz 後端） |
| [pyperclip](https://github.com/asweigart/pyperclip) | 1.11.0 | BSD-3-Clause | 剪貼簿讀寫 |
| [PyObjC](https://github.com/ronaldoussoren/pyobjc)（`pyobjc-core`、`pyobjc-framework-Cocoa`、`pyobjc-framework-Quartz`、`pyobjc-framework-ApplicationServices` 等） | 隨 pip 安裝（macOS） | MIT | macOS 的選單列圖示、Quartz 全域熱鍵、權限檢查及模擬按鍵 |
| [cffi](https://cffi.readthedocs.io/) | 2.1.1 | MIT-0 | sounddevice 依賴 |
| [pycparser](https://github.com/eliben/pycparser) | 3.12 | BSD-3-Clause | cffi 依賴 |
| [six](https://github.com/benjaminp/six) | 1.17.0 | MIT | pystray 依賴 |
| [Python](https://www.python.org/) 執行環境 | 3.14.10（Windows）；macOS 依建置用 Python | PSF-2.0 | 程式執行環境（經 PyInstaller 打包） |
| [Tcl/Tk](https://www.tcl.tk/)（`tkinter`） | 9.0（Windows）；macOS 依 Python 版本 | Tcl/Tk License（BSD 風格） | 錯字修正表圖形編輯器 |

## 打包工具

| 元件 | 版本 | 授權 | 說明 |
| --- | --- | --- | --- |
| [PyInstaller](https://pyinstaller.org/) | 6.22.3 | GPL-2.0-or-later，附 Bootloader Exception | 把 Python 程式打包成 Windows 單一 exe 或 macOS `.app`；依其例外條款，打包出的成品不須以 GPL 授權 |

## 版權與 LGPL 說明

- **pystray、pynput（LGPL-3.0）**：本專案以動態組合方式使用，並公開完整源碼（本 repository）。LGPL-3.0 全文見：
  - `licenses/pystray-COPYING.LGPL.txt`、`licenses/pystray-COPYING.txt`
  - `licenses/pynput-COPYING.LGPL.txt`
  如要替換或修改這些 LGPL 元件，可直接從源碼重新打包執行檔。
- **Apache-2.0 元件**（sherpa-onnx、opencc-python-reimplemented）：已附上授權全文及 NOTICE（`licenses/opencc-NOTICE.txt`）。
- **MIT / BSD 元件**：已附上原始著作權及授權全文於 `licenses/`。
- **PyObjC（MIT）**：只隨 macOS 版安裝；用來存取系統的 AppKit、Quartz 及 ApplicationServices 框架。授權全文見 `licenses/pyobjc-LICENSE.txt`。
- **模型**：SenseVoiceSmall 模型權重採用 FunASR Model License v1.1，並非 Apache-2.0；本專案保留 FunAudioLLM / Alibaba DAMO Academy 的出處標註。

## 授權全文索引

| 檔案 | 對應元件 |
| --- | --- |
| `licenses/sherpa-onnx-LICENSE.txt` | sherpa-onnx（Apache-2.0） |
| `licenses/onnxruntime-LICENSE.txt` | ONNX Runtime（MIT） |
| `licenses/FunASR-MODEL-LICENSE.txt` | SenseVoiceSmall 模型（FunASR Model License v1.1） |
| `licenses/numpy-LICENSE.txt` | NumPy |
| `licenses/sounddevice-LICENSE.txt` | sounddevice |
| `licenses/portaudio-LICENSE.txt` | PortAudio |
| `licenses/opencc-python-reimplemented-LICENSE.txt`、`licenses/opencc-NOTICE.txt` | opencc-python-reimplemented |
| `licenses/pystray-COPYING.LGPL.txt`、`licenses/pystray-COPYING.txt` | pystray（LGPL-3.0） |
| `licenses/Pillow-LICENSE.txt` | Pillow |
| `licenses/pynput-COPYING.LGPL.txt` | pynput（LGPL-3.0） |
| `licenses/pyperclip-LICENSE.txt` | pyperclip |
| `licenses/pyobjc-LICENSE.txt` | PyObjC（含 pyobjc-core 及各 framework 套件） |
| `licenses/cffi-LICENSE.txt` | cffi |
| `licenses/pycparser-LICENSE.txt` | pycparser |
| `licenses/six-LICENSE.txt` | six |
| `licenses/Python-LICENSE.txt` | Python |
| `licenses/Tcl-Tk-LICENSE.txt` | Tcl/Tk |
| `licenses/pyinstaller-COPYING.txt` | PyInstaller |

> 本文件只為方便標註第三方元件，不構成法律意見。如作商業發佈，建議按實際使用情況再檢視各授權條款。
