# 開發者文件

面向一般用戶的下載及使用教學請見 [README.md](README.md)。

## 功能特點

- **純 CPU、離線運行**：使用量化 `SenseVoiceSmall` int8 模型，不安裝 PyTorch、CUDA 或 ROCm。
- **廣東話專用預設**：語言固定預設為 `yue`，開啟 ITN（自動標點及數字轉換）。
- **香港繁體輸出**：以 `opencc-python-reimplemented` 的 `s2hk` 設定轉換，並清除模型附帶的 `<|yue|>`、`<|NEUTRAL|>` 等標籤。
- **Push-to-Talk 全域熱鍵**：預設按住右邊 `Alt` 說話，放開後轉寫；可改用 `F1`–`F12`（例如 `f9`），在托盤選單即時切換並自動記住。
- **自動上屏**：備份目前剪貼簿文字 → 寫入識別結果 → 模擬 `Ctrl+V` → 延遲 150 ms → 還原原本剪貼簿文字。
- **錯字修正**：以本地 `hotwords.json` 修正常見錯別字及專有名詞，可開關；內建 Tk 圖形化編輯器，修改後儲存會自動重新載入。
- **麥克風選擇**：托盤子選單可即時切換輸入裝置並記入設定。
- **開機自動啟動**：托盤勾選項，寫入 HKCU Run 登錄檔。
- **系統托盤提示**：以圖示顏色（藍／紅／橙）及簡短音效提示待命、錄音、轉寫狀態。
- **輕量低延遲**：不引入大型框架；轉寫 5 秒音訊在本機約需 0.1–0.3 秒（視 CPU 而定）。

## 系統需求（開發環境）

- Windows 10 或 Windows 11
- Python 3.10 或以上（本專案以 Python 3.14 驗證）
- 可用的麥克風（或系統預設輸入音效裝置）
- 首次下載模型約需 230 MB 磁碟空間及網絡連線；之後可完全離線使用

## 專案結構

```text
cantonese-voice-input/
├─ 啟動語音輸入.bat        # 雙擊即可啟動（使用 .venv 內的 Python）
├─ main.py                 # 主程式入口（托盤模式／--test-wav 測試模式）
├─ download_model.py       # 下載 SenseVoiceSmall int8 模型到 ./models/
├─ config.json             # 熱鍵、語言、CPU 執行緒、音效等設定
├─ hotwords.json           # 自訂錯字修正表
├─ requirements.txt        # 純 CPU 依賴清單
├─ README.md               # 一般用戶使用說明
├─ 使用說明.txt            # 純文字簡易教學
├─ DEVELOPMENT.md          # 本文件
├─ voice_input/
│  ├─ config.py            # 設定檔載入、驗證及使用者資料夾初始化
│  ├─ asr.py               # sherpa-onnx SenseVoiceSmall 封裝
│  ├─ audio.py             # sounddevice 錄音（16 kHz / 單聲道 / float32）
│  ├─ text.py              # 標籤清理、s2hk 轉換、錯字修正
│  ├─ hotkey.py            # Windows 低階鍵盤鉤子（Push-to-Talk）
│  ├─ clipboard.py         # 剪貼簿備份、Ctrl+V 模擬、還原
│  ├─ autostart.py         # 開機自動啟動（HKCU Run 登錄檔）
│  ├─ hotwords_editor.py   # 錯字修正表 Tk 圖形化編輯器
│  └─ app.py               # 狀態機、托盤圖示、音效、轉寫流程
└─ models/                 # 由 download_model.py 自動建立（不納入 git）
   └─ sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/
      ├─ model.int8.onnx
      ├─ tokens.txt
      └─ test_wavs/yue.wav
```

## 安裝步驟（PowerShell）

```powershell
cd cantonese-voice-input

# 1. 確認 Python 版本（應為 3.10 或以上）
python --version

# 2. 建立並啟用虛擬環境
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 若出現「執行原則」錯誤，先執行下一行再重新啟用：
# Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
# .\.venv\Scripts\Activate.ps1

# 3. 安裝純 CPU 依賴
python -m pip install --upgrade pip
pip install -r requirements.txt

# 4. 下載量化模型（已存在會自動略過）
python download_model.py
```

> 如電腦同時安裝多個 Python 版本，可用 `py -3.14 -m venv .venv` 指定版本。
> 如不想啟用虛擬環境，可直接用 `.\.venv\Scripts\python.exe` 取代下文所有 `python` 指令。

模型下載會依次嘗試 **HuggingFace → hf-mirror 鏡像 → GitHub Release 壓縮包**。正常情況只下載 `model.int8.onnx`、`tokens.txt` 及測試音檔（約 230 MB），不會下載 1 GB 的完整壓縮包。

## 測試模型（不需麥克風）

```powershell
python main.py --test-wav .\models\sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17\test_wavs\yue.wav
```

預期輸出類似：

```text
音訊長度：5.15 秒
轉寫耗時：0.11 秒（CPU，4 執行緒）
模型原始輸出：呢几个字都表达唔到我想讲嘅意思。
香港繁體結果：呢幾個字都表達唔到我想講嘅意思。
```

## 啟動使用

雙擊 **`啟動語音輸入.bat`**，或：

```powershell
python main.py
```

其他命令列選項：

```powershell
# 直接開啟錯字修正表圖形編輯器（不啟動托盤）
python main.py --edit-hotwords

# 不啟動托盤及麥克風，用測試音檔驗證模型
python main.py --test-wav .\models\sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17\test_wavs\yue.wav
```

## 設定說明（`config.json`）

熱鍵可在托盤選單即時切換；其他設定修改後需退出並重新啟動程式。打包版的使用者設定及錯字表位於 `%LOCALAPPDATA%\CantoneseVoiceInput\`（首次啟動自動建立）。

| 欄位 | 預設值 | 說明 |
| --- | --- | --- |
| `hotkey` | `"right alt"` | Push-to-Talk 熱鍵。支援 `"right alt"`、`"f1"`–`"f12"`；亦接受 `"right_alt"`、`"alt_r"`。 |
| `model_dir` | `models/sherpa-onnx-...` | 模型資料夾，相對路徑以 `config.json` 所在資料夾為基準。 |
| `language` | `"yue"` | 識別語言：`auto`、`zh`、`en`、`ja`、`ko`、`yue`。 |
| `use_itn` | `true` | 開啟 ITN（自動標點、數字轉換）。 |
| `num_threads` | `4` | ONNX Runtime CPU 執行緒數，可按 CPU 核心數調整。 |
| `sample_rate` | `16000` | 取樣率；SenseVoiceSmall 只支援 16000 Hz，請勿修改。 |
| `min_record_seconds` | `0.4` | 最短錄音秒數；不足此值自動忽略。 |
| `max_record_seconds` | `60.0` | 單次最長錄音秒數；超出部分會被截斷。 |
| `paste_delay_ms` | `150` | 模擬 `Ctrl+V` 後等待多久才還原剪貼簿（毫秒）。 |
| `opencc_config` | `"s2hk"` | OpenCC 轉換設定，將簡體轉為香港繁體。 |
| `sound_enabled` | `true` | 啟動時是否開啟提示音效。 |
| `hotwords_enabled` | `true` | 啟動時是否開啟錯字修正。 |
| `hotwords_file` | `"hotwords.json"` | 錯字修正表檔案路徑。 |
| `input_device` | `""` | 麥克風名稱；空字串代表系統預設。一般可在托盤「麥克風」子選單更改，毋須手改。 |

熱鍵（右 Alt 或所選 F 鍵）在程式運行期間會被攔截，不會傳到目前視窗，避免右 Alt 放開時啟動選單列而令貼上失效。左 Alt 不受影響；若同時按住左 Ctrl 再按右 Alt（AltGr 組合鍵），事件會照常放行，不會觸發錄音。

## 錯字修正表格式（`hotwords.json`）

```json
{
  "_comment": "註解欄位會被忽略",
  "replacements": {
    "深水埔": "深水埗",
    "機場快線": "機場快綫",
    "whats app": "WhatsApp"
  }
}
```

- `key` 是模型常見輸出，`value` 是修正後文字。
- 鍵與值都會先經 `s2hk` 轉換，因此填寫簡體或繁體均可。
- 較長詞彙會優先替換，避免短詞先被改寫。
- 亦支援省略 `replacements` 外層、直接把「錯詞：正詞」放在最外層的寫法（底線開頭的欄位會被忽略）。
- 程式每秒檢查檔案變動，儲存後自動重新載入。

## 打包成單一執行檔（EXE）

已打包版本位於 `dist\CantoneseVoiceInput.exe`（不納入 git；發佈於 GitHub Releases），雙擊即可啟動並常駐系統托盤。首次啟動會解壓內嵌檔案，需時數秒，並把預設 `config.json` 及 `hotwords.json` 複製到 `%LOCALAPPDATA%\CantoneseVoiceInput\`。視窗模式下日誌同樣寫入該資料夾的 `app.log`。

重新打包（先執行 `pip install pyinstaller`）：

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name CantoneseVoiceInput --icon build\app.ico --add-data "config.json;." --add-data "hotwords.json;." --add-data "models\sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17;models\sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17" --collect-all sherpa_onnx --collect-data opencc --hidden-import pystray._win32 --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 --hidden-import sounddevice main.py
```

（圖示可用 `.\.venv\Scripts\python.exe build\make_icon.py` 重新生成。）

## 清理

```powershell
# 在專案資料夾內
Remove-Item -Recurse -Force .venv
Remove-Item -Recurse -Force models
```

刪除後重新執行安裝步驟即可重新建立環境。

## 第三方元件及授權

本專案使用之第三方套件、模型及授權全文見 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 及 `licenses/` 資料夾。新增依賴時請同步更新這兩處。
