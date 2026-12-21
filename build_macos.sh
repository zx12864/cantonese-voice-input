#!/bin/bash
# 在 macOS 上建立 dist/CantoneseVoiceInput.app（不須事先手動打包）。
set -euo pipefail
cd "$(dirname "$0")"
PROJECT_DIR="$(pwd)"

PYTHON="${PYTHON:-.venv/bin/python}"
MODEL_DIR="models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
APP_BUNDLE="dist/CantoneseVoiceInput.app"

if [ ! -x "$PYTHON" ]; then
    echo "找不到 $PYTHON。請先建立虛擬環境並安裝 requirements.txt（見 DEVELOPMENT.md）。"
    exit 1
fi
if ! "$PYTHON" -c "import PyInstaller" >/dev/null 2>&1; then
    echo "尚未安裝 PyInstaller。請先執行：$PYTHON -m pip install pyinstaller"
    exit 1
fi
if [ ! -f "$MODEL_DIR/model.int8.onnx" ] || [ ! -f "$MODEL_DIR/tokens.txt" ]; then
    echo "找不到模型。請先執行：$PYTHON download_model.py"
    exit 1
fi

"$PYTHON" -m PyInstaller \
    --noconfirm \
    --clean \
    --onedir \
    --windowed \
    --name CantoneseVoiceInput \
    --specpath build \
    --osx-bundle-identifier com.cantonesevoiceinput \
    --add-data "$PROJECT_DIR/config.json:." \
    --add-data "$PROJECT_DIR/hotwords.json:." \
    --add-data "$PROJECT_DIR/$MODEL_DIR:$MODEL_DIR" \
    --collect-all sherpa_onnx \
    --collect-data opencc \
    --hidden-import pystray._darwin \
    --hidden-import pynput.keyboard._darwin \
    --hidden-import pynput.mouse._darwin \
    "$PROJECT_DIR/main.py"

# PyInstaller 的命令列沒有加入自訂 Info.plist 鍵的選項；麥克風用途說明是
# macOS 麥克風權限提示的必要資料。改動 Info.plist 後重新 ad-hoc 簽名。
INFO_PLIST="$APP_BUNDLE/Contents/Info.plist"
if [ ! -f "$INFO_PLIST" ]; then
    echo "找不到 $INFO_PLIST，打包結果不完整。"
    exit 1
fi
/usr/libexec/PlistBuddy -c "Delete :NSMicrophoneUsageDescription" "$INFO_PLIST" >/dev/null 2>&1 || true
/usr/libexec/PlistBuddy -c "Add :NSMicrophoneUsageDescription string '需要使用麥克風收音，才能將語音轉成文字。'" "$INFO_PLIST"
codesign --force --deep --sign - "$APP_BUNDLE"

echo
echo "完成：$APP_BUNDLE"
echo "開啟方式：open \"$APP_BUNDLE\""
echo "發佈前可壓縮：ditto -c -k --keepParent \"$APP_BUNDLE\" dist/CantoneseVoiceInput-macOS.zip"
