# Windows 離線廣東話語音輸入法

以 **sherpa-onnx + SenseVoiceSmall（int8）** 在純 CPU 上運行的 Windows 桌面語音輸入工具。按住熱鍵說話，放開後自動轉寫成香港繁體文字並貼上到目前視窗；整個識別過程離線進行，不上傳錄音。

> **一般用戶**：無需安裝 Python，直接從 GitHub Releases 下載 `CantoneseVoiceInput.exe`，雙擊即可使用。簡易圖文級教學見 [`使用說明.txt`](使用說明.txt)。

## 功能特點

- **純 CPU、離線運行**：使用量化 `SenseVoiceSmall` int8 模型，不安裝 PyTorch、CUDA 或 ROCm。
- **廣東話專用預設**：語言固定預設為 `yue`，開啟 ITN（自動標點及數字轉換）。
- **香港繁體輸出**：以 `opencc-python-reimplemented` 的 `s2hk` 設定轉換，並清除模型附帶的 `<|yue|>`、`<|NEUTRAL|>` 等標籤。
- **Push-to-Talk 全域熱鍵**：預設按住右邊 `Alt` 說話，放開後轉寫；可改用 `F1`–`F12`（例如 `f9`），在托盤選單即時切換並自動記住。
- **自動上屏**：備份目前剪貼簿文字 → 寫入識別結果 → 模擬 `Ctrl+V` → 延遲 150 ms → 還原原本剪貼簿文字。
- **錯字修正**：以本地 `hotwords.json` 修正常見錯別字及專有名詞，可開關；在托盤開啟檔案修改後，儲存即自動生效。
- **系統托盤提示**：以圖示顏色（藍／紅／橙）及簡短音效提示待命、錄音、轉寫狀態。
- **輕量低延遲**：不引入大型框架；轉寫 5 秒音訊在本機約需 0.1–0.3 秒（視 CPU 而定）。

## 系統需求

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
├─ hotwords.json           # 自訂熱詞修正表
├─ requirements.txt        # 純 CPU 依賴清單
├─ README.md
├─ voice_input/
│  ├─ config.py            # 設定檔載入與驗證
│  ├─ asr.py               # sherpa-onnx SenseVoiceSmall 封裝
│  ├─ audio.py             # sounddevice 錄音（16 kHz / 單聲道 / float32）
│  ├─ text.py              # 標籤清理、s2hk 轉換、熱詞修正
│  ├─ hotkey.py            # Windows 低階鍵盤鉤子（Push-to-Talk）
│  ├─ clipboard.py         # 剪貼簿備份、Ctrl+V 模擬、還原
│  └─ app.py               # 狀態機、托盤圖示、音效、轉寫流程
└─ models/                 # 由 download_model.py 自動建立
   └─ sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/
      ├─ model.int8.onnx
      ├─ tokens.txt
      └─ test_wavs/yue.wav
```

## 安裝步驟（PowerShell）

在開始功能表搜尋 **PowerShell** 或 **Windows Terminal** 開啟終端機，逐行執行：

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

先以專案附帶的粵語測試音檔驗證模型、OpenCC 及熱詞流程：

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

看到「香港繁體結果」即代表模型及文字後處理正常。

## 啟動使用

最簡單：直接雙擊專案資料夾內的 **`啟動語音輸入.bat`**。會開啟一個黑色終端機視窗（可最小化，勿關閉），並在工作列右下角出現麥克風托盤圖示。

亦可在 PowerShell 手動啟動：

```powershell
python main.py
```

啟動後會在工作列右下角出現麥克風托盤圖示，終端機會顯示：

```text
全域熱鍵已註冊：按住「右 Alt」說話，放開後自動轉寫及貼上。
```

使用流程：

1. 用滑鼠點一下要輸入文字的視窗（例如記事本、Word、瀏覽器輸入框）。
2. **按住右邊 `Alt`** 不放，托盤圖示轉為紅色並聽到「叮」一聲，開始說話。
3. **放開右邊 `Alt`**，圖示轉為橙色，程式在 CPU 上轉寫。
4. 轉寫完成後圖示回復藍色並聽到提示音，文字自動貼上到目前游標位置；約 150 ms 後剪貼簿還原為使用前內容。
5. 按住時間少於 `0.4` 秒會自動忽略，不送入模型。

托盤圖示右鍵選單：

- **狀態**：顯示目前狀態（待命／錄音中／轉寫中）。
- **熱鍵**：子選單可選「右 Alt」或「F1」–「F12」，選後即時生效並記入設定檔，毋須重啟。
- **錯字修正**：勾選開關錯字修正（只影響之後的轉寫）。
- **提示音效**：勾選開關提示音。
- **開啟錯字修正檔案**：以記事本開啟 `hotwords.json`；修改後按 `Ctrl+S` 儲存，程式會自動重新載入。
- **退出**：停止熱鍵監聽、關閉麥克風串流並移除托盤圖示。

圖示顏色：藍色＝待命、紅色＝錄音中、橙色＝轉寫中。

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

最快是用托盤選單的 **熱鍵** 子選單。亦可在 `config.json` 把 `hotkey` 改為：

```json
"hotkey": "f9"
```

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
- 在托盤選單按 **開啟錯字修正檔案** 會以記事本開啟檔案；修改後按 `Ctrl+S` 儲存即自動生效（程式每秒檢查檔案變動）。

## 常見問題

**Q：按右 Alt 沒有反應？**
確認程式仍在執行、托盤圖示為藍色，並查看終端機是否有錯誤訊息。如目標視窗以管理員身分執行（例如系統設定、部分遊戲或管理工具），Windows 會阻擋一般權限程式的鍵盤模擬；請同樣以管理員身分開啟 PowerShell 再執行 `python main.py`。

**Q：貼上沒有出現，但終端機已顯示識別結果？**
通常是目標視窗權限較高，或剪貼簿被其他程式暫時鎖定。程式會重試三次並在托盤顯示通知；亦可直接複製終端機顯示的文字。部分遠端桌面或虛擬機環境會限制模擬按鍵。

**Q：右 Alt 與其他快捷鍵衝突？**
右 Alt 已被本程式保留為 Push-to-Talk；所有使用左 Alt 的快捷鍵（如 Alt+Tab、Alt+F4）不受影響。如仍想改用其他鍵，將 `config.json` 的 `hotkey` 改成 `"f9"` 後重啟即可。

**Q：下載模型失敗或很慢？**
`download_model.py` 會自動切換 hf-mirror 及 GitHub Release。如全部失敗，可手動下載以下檔案並放到 `models\sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17\`：

- `https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/model.int8.onnx`
- `https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/main/tokens.txt`

**Q：找不到麥克風或無法錄音？**
到 Windows「設定 → 隱私權與安全性 → 麥克風」確認已允許桌面應用程式使用麥克風，並在「聲音設定」確認預設輸入裝置正常。程式不會因麥克風失敗而崩潰，會在托盤顯示通知，之後再按熱鍵仍會重試。

**Q：托盤沒有顯示圖示？**
Windows 11 可能把新圖示收在右下角「^」隱藏區域，請展開查看。若終端機顯示托盤啟動失敗，請把錯誤訊息回報。

**Q：辨識結果出現簡體或模型標籤？**
正常情況下 `<|yue|>`、`<|NEUTRAL|>` 等標籤及簡體字都會被清除／轉換。請確認 `config.json` 的 `opencc_config` 為 `"s2hk"`，並用 `--test-wav` 驗證。

**Q：可以完全離線使用嗎？**
可以。模型下載完成後，程式運行期間不進行任何網絡連線，錄音及文字只在本機 CPU 處理。

## 設計與私隱說明

- **麥克風串流**：為避免部分音效裝置每次開啟都要延遲約 0.5–0.7 秒，程式啟動後會保持一條 16 kHz 麥克風串流；待命時的音訊在回呼中即時丟棄，不會被複製、儲存或傳送，只有按住熱鍵期間才會收集。退出程式時會關閉串流。
- **剪貼簿**：依需求只備份及還原「文字」格式。如使用前剪貼簿內是圖片或檔案，貼上後會變成空白文字（非文字內容不會保留）。
- **單一實例**：以 Windows 具名 Mutex 防止同時啟動多個托盤實例，避免熱鍵重複觸發。
- **純 CPU**：`sherpa-onnx` 以 `provider="cpu"` 載入模型；依賴清單不包含 PyTorch、CUDA、ROCm 或 GPU 版 ONNX Runtime。

## 打包成單一執行檔（EXE）

已打包版本位於 `dist\CantoneseVoiceInput.exe`，雙擊即可啟動並常駐系統托盤（模型、預設設定及錯字表已內嵌，無需安裝 Python 或命令視窗）。首次啟動會解壓內嵌檔案，需時數秒，並把預設 `config.json` 及 `hotwords.json` 複製到 `%LOCALAPPDATA%\CantoneseVoiceInput\`，之後的設定及錯字修改都儲存在該資料夾。視窗模式下日誌同樣寫入該資料夾的 `app.log`。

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
