# 廣東話語音輸入

按住熱鍵說話，放開後自動轉成香港繁體文字並貼到游標位置。**完全離線、唔使安裝 Python**，Windows 下載一個 exe 雙擊就用得；macOS 可由源碼執行，或用 `build_macos.sh` 建立 `.app`。

> 緣起：開發者實在頂唔順 Windows 嘅廣東話輸入法太爛，所以決定自己開發呢個工具。

## 下載

到 **[Releases](https://github.com/zx12864/cantonese-voice-input/releases/latest)** 下載 Windows 版：

- **`CantoneseVoiceInput.exe`**（約 200 MB）— 單一執行檔，雙擊即可使用
- **`README-zh-HK.txt`** — 簡易文字版教學

macOS 版請在 macOS 上按 [DEVELOPMENT.md 的 macOS 安裝步驟](DEVELOPMENT.md#安裝步驟macos) 由源碼安裝使用；如要建立獨立 `.app`，另安裝 PyInstaller 並執行 `bash build_macos.sh`（見 DEVELOPMENT.md 的「打包」一節），完成後會產生 `dist/CantoneseVoiceInput.app`。建置完成後可把 `.app` 壓縮成 zip／DMG 發佈到 Releases；未經 Apple 公證的版本首次開啟時，請在 Finder 右鍵選「開啟」。

## 系統需求

- Windows 10／11，或 macOS（Apple Silicon 或 Intel）
- 可用的麥克風（系統預設輸入裝置）
- 下載的 exe／建置好的 `.app` 不需要安裝 Python；由源碼執行需要 Python 3.10 或以上（見 [DEVELOPMENT.md](DEVELOPMENT.md)）
- 不需要網絡連線（首次下載模型或建立環境除外）

## 平台差異

| 項目 | Windows | macOS |
| --- | --- | --- |
| 預設熱鍵 | 右 `Alt` | 右 `Option`（⌥） |
| 自動貼上 | `Ctrl+V` | `Cmd+V` |
| 圖示位置 | 右下角工作列（Windows 11 可能收在「^」） | 右上角選單列 |
| 打包版設定、錯字表、日誌 | `%LOCALAPPDATA%\CantoneseVoiceInput\` | `~/Library/Application Support/CantoneseVoiceInput/` |
| 開機自動啟動 | HKCU Run 登錄檔 | `~/Library/LaunchAgents/com.cantonesevoiceinput.plist` |

## 快速開始

1. **Windows：雙擊 `CantoneseVoiceInput.exe`。macOS：開啟 `CantoneseVoiceInput.app`**（由源碼執行則雙擊 `啟動語音輸入.command`）。
   啟動後 Windows 右下角（Windows 11 可能收在「^」隱藏區域，請展開查看）或 macOS 右上角選單列會即時出現**灰色麥克風圖示**，背景載入語音模型約需 5–10 秒；轉為**藍色**即代表可以使用。macOS 首次使用要在「系統設定 → 隱私權與安全性」允許**麥克風**及**輔助使用**；由源碼執行時授權給 Terminal／Python（詳見常見問題）。
2. 用滑鼠**點一下要輸入文字的位置**（例如記事本、Word、瀏覽器輸入框、聊天視窗）。
3. **按住熱鍵**（Windows：右 `Alt`；macOS：右 `Option`）不放，圖示轉為紅色並聽到提示音，開始說話。
4. **放開熱鍵**，圖示轉為橙色（正在辨識），完成後轉回藍色並自動貼上文字。
5. 按住時間少於 0.4 秒會自動忽略，不會輸入文字。

## 托盤圖示顏色

| 顏色 | 狀態 |
| --- | --- |
| 灰色 | 載入中，正在背景載入語音模型（完成後自動轉藍） |
| 藍色 | 待命，可以按熱鍵說話 |
| 紅色 | 錄音中，正在收音 |
| 橙色 | 轉寫中，正在辨識 |

## 托盤選單

Windows 右鍵點擊右下角麥克風圖示；macOS 點擊右上角選單列圖示：

| 選單項目 | 作用 |
| --- | --- |
| 狀態：待命 | 顯示目前狀態 |
| 熱鍵：按住「右 Alt」說話 | 移到這一項會彈出子選單，可選 **右 Alt／右 Option** 或 **F1–F12**，選完即時生效並自動記住 |
| 麥克風：系統預設 | 子選單可選用哪一個麥克風（系統預設或列出的輸入裝置），即時切換並自動記住 |
| 錯字修正 | 勾選／取消，開關錯字修正 |
| 提示音效 | 勾選／取消，開關「叮」等提示音 |
| 編輯錯字修正表… | 開啟圖形化編輯器，新增／修改／刪除錯字規則，儲存後自動生效 |
| 開機自動啟動 | 勾選後，下次開機（macOS 為下次登入）自動常駐托盤 |
| 退出 | 關閉程式並移除托盤圖示 |

macOS 如把 F1–F12 設定為媒體鍵，選用 F 鍵作熱鍵時請按 `Fn`＋該 F 鍵，或在「系統設定 → 鍵盤」開啟「將 F1、F2 等鍵用作標準功能鍵」。

## 錯字修正

模型有時會出同音錯字，可以用「錯字修正」表改正，例如「深水埔」→「深水埗」、「機場快線」→「機場快綫」。

1. 從托盤選單選 **「編輯錯字修正表…」**，會開啟圖形化編輯視窗（毋須接觸 JSON）。
2. 在下方「錯字」填模型常出的寫法，「正確寫法」填想顯示的文字，按 **「新增／更新」**；選取列表項目可載入修改，按 **「刪除選取項目」** 可移除。
3. 按 **「儲存」**，約 1 秒後自動生效，毋須重開程式。

檔案實際位置：

- Windows 打包版：`%LOCALAPPDATA%\CantoneseVoiceInput\hotwords.json`
- macOS `.app`：`~/Library/Application Support/CantoneseVoiceInput/hotwords.json`
- 由源碼執行：專案資料夾內的 `hotwords.json`

進階用家仍可用任何文字編輯器直接修改。

- 填簡體或繁體都可以，程式會先轉成香港繁體再比對。
- 較長的詞會優先替換。
- 如內容格式有問題，程式會通知並暫時停用錯字修正；在編輯器儲存正確內容即可恢復。

## 常見問題

**Q：Windows 按右 `Alt` 沒有反應？**
確認右下角托盤有麥克風圖示、圖示是藍色，並確認已用滑鼠點中要輸入文字的視窗。如果目標程式以管理員身分執行（例如部分系統工具），一般權限程式會被 Windows 阻擋；請右鍵 `CantoneseVoiceInput.exe` 選「以管理員身分執行」。

**Q：macOS 按右 `Option` 沒有反應？**
確認右上角選單列有藍色麥克風圖示，並已點中要輸入文字的視窗。到「系統設定 → 隱私權與安全性 → **輔助使用**」開啟 `CantoneseVoiceInput.app`；如仍不行，亦在「**輸入監控**」開啟它，然後重新啟動程式。由源碼（`python main.py`）執行時要授權給 Terminal／Python 或目前使用的終端機，改完權限後同樣要重開。

**Q：說完話但沒有文字貼上？**
圖示轉回藍色代表已辨識完成。部分權限較高的視窗可能無法自動貼上：

- Windows：查看日誌 `%LOCALAPPDATA%\CantoneseVoiceInput\app.log`，並確認「設定 → 隱私權與安全性 → 麥克風」已允許桌面程式使用麥克風。
- macOS：確認「麥克風」及「輔助使用」已允許本程式；`.app` 的日誌在 `~/Library/Application Support/CantoneseVoiceInput/app.log`，由源碼執行時訊息會顯示於終端機（或 `啟動語音輸入.command` 的 Terminal 視窗）。

**Q：雙擊兩次沒有反應？**
程式只允許同時執行一個。第二次開啟會提示「程式已在執行中」，請查看托盤圖示（Windows 在右下角或「^」隱藏區域；macOS 在右上角選單列）。

**Q：可以改熱鍵嗎？**
可以。托盤選單 →「熱鍵」→ 選「右 Alt／右 Option」或「F1」–「F12」，即時生效並會記住，下次開啟不用再設定。

**Q：電腦有多個麥克風，怎樣選擇？**
托盤選單 →「麥克風」→ 選擇要用的麥克風（或「系統預設」），即時切換並會記住。若選中的麥克風之後被拔除，程式會自動改用系統預設。

**Q：想開機自動啟動？**
托盤選單 → 勾選「開機自動啟動」，下次開機（macOS 為下次登入）就會自動常駐。macOS 如系統設定「一般 → 登入項目與延伸功能」列出本程式，請保持允許。

**Q：如何完全移除？**
先從托盤選單選「退出」：

- Windows：刪除 `CantoneseVoiceInput.exe`。如需一併清除設定及錯字表，可刪除資料夾 `%LOCALAPPDATA%\CantoneseVoiceInput`。
- macOS：把 `CantoneseVoiceInput.app` 移到垃圾桶，再按需要刪除 `~/Library/Application Support/CantoneseVoiceInput`；如曾開啟自動啟動，亦刪除 `~/Library/LaunchAgents/com.cantonesevoiceinput.plist`。
- 由源碼執行：刪除專案內的 `.venv`、`models` 及（如需要）設定、錯字表與日誌檔。

## 私隱

- 錄音只在按住熱鍵期間收集，辨識全程在本機 CPU 進行，**不會上傳任何錄音或文字**。
- 日誌只記錄時間、耗時及字數，不會寫入辨識文字內容。
- 為加快反應，程式啟動後會保持麥克風串流；待命時的音訊會即時丟棄。
- 自動貼上時會先備份剪貼簿文字，經 `Ctrl+V`／`Cmd+V` 貼上後還原；剪貼簿內原本若是圖片或檔案則不會保留。

---

## 授權

本專案源碼以 MIT License 授權，見 [LICENSE](LICENSE)（Copyright © 2026 Fong Ho Tin）。
第三方元件及模型授權標註見 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

開發者文件（從源碼執行、安裝依賴、重新打包 exe／macOS `.app` 等）請見 [DEVELOPMENT.md](DEVELOPMENT.md)。
純文字簡易教學見 [使用說明.txt](使用說明.txt)。

## 鳴謝

- [@dev1virtuoso](https://github.com/dev1virtuoso)：貢獻 macOS 支援（熱鍵、開機自動啟動、設定路徑、錯字編輯器等平台整合），並提供 macOS `.app` 建置。
- 語音識別使用 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 及 SenseVoiceSmall 模型。
