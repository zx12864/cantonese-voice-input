#!/bin/bash
# macOS 由源碼啟動：先依 DEVELOPMENT.md 建立 .venv 並下載模型，再雙擊此檔。
cd "$(dirname "$0")" || exit 1

if [ ! -x ".venv/bin/python" ]; then
    echo "找不到 .venv。請先依照 DEVELOPMENT.md 的「安裝步驟（macOS）」建立環境及下載模型。"
    if [ -t 0 ]; then
        echo
        read -r -p "按 Enter 鍵關閉…" _
    fi
    exit 1
fi

exec ".venv/bin/python" -u main.py "$@"
