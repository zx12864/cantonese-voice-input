"""錯字修正表圖形化編輯器（tkinter）。

以背景執行緒開啟獨立視窗，不阻塞托盤訊息迴圈。
"""

from __future__ import annotations

import json
import logging
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

logger = logging.getLogger(__name__)

_FONT_FAMILY = "PingFang HK" if sys.platform == "darwin" else "Microsoft JhengHei UI"
_FONT = (_FONT_FAMILY, 12 if sys.platform == "darwin" else 10)
_FONT_TITLE = (_FONT_FAMILY, 13 if sys.platform == "darwin" else 11, "bold")


def _load_file(path: Path) -> tuple[dict[str, str], dict[str, object]]:
    """讀取現有 JSON，回傳 (錯詞對照, 其他頂層欄位)。"""
    pairs: dict[str, str] = {}
    extra: dict[str, object] = {}
    if not path.is_file():
        return pairs, extra
    raw = path.read_text(encoding="utf-8-sig")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("hotwords.json 的最外層必須是 JSON 物件。")
    if isinstance(data.get("replacements"), dict):
        mapping = data["replacements"]
    else:
        mapping = {k: v for k, v in data.items() if not str(k).startswith("_")}
    for wrong, right in mapping.items():
        if isinstance(wrong, str) and isinstance(right, str):
            if wrong.strip() and right.strip():
                pairs[wrong.strip()] = right.strip()
    for key, value in data.items():
        if str(key).startswith("_"):
            extra[key] = value
    return pairs, extra


def _save_file(path: Path, pairs: dict[str, str], extra: dict[str, object]) -> None:
    payload: dict[str, object] = dict(extra)
    payload["replacements"] = pairs
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


class _EditorWindow:
    def __init__(self, root: tk.Tk, path: Path, pairs: dict[str, str], extra: dict[str, object]) -> None:
        self._root = root
        self._path = path
        self._pairs = pairs
        self._extra = extra
        self._dirty = False

        root.title("錯字修正表")
        root.geometry("620x520")
        root.minsize(520, 420)
        root.option_add("*Font", _FONT)
        root.option_add("*TCombobox*Listbox.font", _FONT)

        header = ttk.Label(
            root,
            text="左邊填模型常出的錯字，右邊填正確寫法。改完按「儲存」約 1 秒後自動生效。",
            font=_FONT,
            wraplength=580,
            justify="left",
        )
        header.pack(fill="x", padx=14, pady=(12, 8))

        table_frame = ttk.Frame(root)
        table_frame.pack(fill="both", expand=True, padx=14)

        self._tree = ttk.Treeview(
            table_frame,
            columns=("wrong", "right"),
            show="headings",
            height=12,
            selectmode="browse",
        )
        self._tree.heading("wrong", text="錯字")
        self._tree.heading("right", text="正確寫法")
        self._tree.column("wrong", width=260, anchor="w")
        self._tree.column("right", width=260, anchor="w")
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=scrollbar.set)
        self._tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self._tree.bind("<<TreeviewSelect>>", self._on_select)

        form = ttk.LabelFrame(root, text="新增或修改")
        form.pack(fill="x", padx=14, pady=(12, 6))

        ttk.Label(form, text="錯字（模型常出的寫法）").grid(row=0, column=0, sticky="w", padx=10, pady=(8, 2))
        self._entry_wrong = ttk.Entry(form)
        self._entry_wrong.grid(row=1, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 6))

        ttk.Label(form, text="正確寫法").grid(row=2, column=0, sticky="w", padx=10, pady=(2, 2))
        self._entry_right = ttk.Entry(form)
        self._entry_right.grid(row=3, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 8))
        form.columnconfigure(0, weight=1)

        buttons = ttk.Frame(root)
        buttons.pack(fill="x", padx=14, pady=(4, 10))
        ttk.Button(buttons, text="新增／更新", command=self._add_or_update).pack(side="left")
        ttk.Button(buttons, text="刪除選取項目", command=self._delete_selected).pack(side="left", padx=(8, 0))
        ttk.Button(buttons, text="關閉", command=self._close).pack(side="right")
        ttk.Button(buttons, text="儲存", command=self._save).pack(side="right", padx=(0, 8))

        self._status = ttk.Label(root, text=str(path), foreground="#555555")
        self._status.pack(fill="x", padx=14, pady=(0, 8))

        root.protocol("WM_DELETE_WINDOW", self._close)
        self._refresh_tree()
        root.after(50, self._raise_window)

    def _raise_window(self) -> None:
        try:
            self._root.lift()
            self._root.focus_force()
            if sys.platform == "darwin":
                self._root.attributes("-topmost", True)
                self._root.after(250, self._release_topmost)
            self._entry_wrong.focus_set()
        except tk.TclError:
            pass

    def _release_topmost(self) -> None:
        try:
            self._root.attributes("-topmost", False)
        except tk.TclError:
            pass

    def _refresh_tree(self, select_wrong: str | None = None) -> None:
        self._tree.delete(*self._tree.get_children())
        for wrong, right in self._pairs.items():
            self._tree.insert("", "end", iid=wrong, values=(wrong, right))
        if select_wrong and select_wrong in self._pairs:
            self._tree.selection_set(select_wrong)
            self._tree.see(select_wrong)

    def _on_select(self, _event: object = None) -> None:
        selection = self._tree.selection()
        if not selection:
            return
        wrong = selection[0]
        right = self._pairs.get(wrong, "")
        self._entry_wrong.delete(0, "end")
        self._entry_wrong.insert(0, wrong)
        self._entry_right.delete(0, "end")
        self._entry_right.insert(0, right)

    def _add_or_update(self) -> None:
        wrong = self._entry_wrong.get().strip()
        right = self._entry_right.get().strip()
        if not wrong or not right:
            messagebox.showwarning("資料不完整", "請輸入「錯字」及「正確寫法」。", parent=self._root)
            return
        if wrong == right:
            messagebox.showwarning("資料重複", "錯字和正確寫法相同，毋須新增。", parent=self._root)
            return
        self._pairs[wrong] = right
        self._dirty = True
        self._refresh_tree(select_wrong=wrong)
        self._status.configure(text=f"已修改（未儲存）｜{self._path}")

    def _delete_selected(self) -> None:
        selection = self._tree.selection()
        if not selection:
            messagebox.showinfo("未選取項目", "請先在列表選取要刪除的項目。", parent=self._root)
            return
        wrong = selection[0]
        if not messagebox.askyesno("刪除確認", f"確定刪除「{wrong}」這條規則？", parent=self._root):
            return
        self._pairs.pop(wrong, None)
        self._dirty = True
        self._entry_wrong.delete(0, "end")
        self._entry_right.delete(0, "end")
        self._refresh_tree()
        self._status.configure(text=f"已修改（未儲存）｜{self._path}")

    def _save(self) -> None:
        try:
            _save_file(self._path, self._pairs, self._extra)
        except Exception as exc:
            messagebox.showerror("儲存失敗", f"無法儲存錯字修正表：\n{exc}", parent=self._root)
            return
        self._dirty = False
        self._status.configure(text=f"已儲存（{len(self._pairs)} 條規則），約 1 秒後自動生效。")
        logger.info("錯字修正表已儲存：%s（%d 條規則）", self._path, len(self._pairs))

    def _close(self) -> None:
        if self._dirty and not messagebox.askyesno(
            "未儲存的修改",
            "有修改尚未儲存，確定關閉？",
            parent=self._root,
        ):
            return
        try:
            self._root.destroy()
        except tk.TclError:
            pass


def run_editor(path: Path) -> None:
    """開啟編輯器並阻塞至視窗關閉（供命令列或背景執行緒使用）。"""
    try:
        pairs, extra = _load_file(path)
    except Exception as exc:
        logger.error("無法讀取錯字修正表：%s", exc)
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("讀取失敗", f"無法讀取錯字修正表：\n{exc}\n\n檔案：{path}", parent=root)
            root.destroy()
        except Exception:
            pass
        return

    try:
        root = tk.Tk()
    except Exception as exc:
        logger.error("無法開啟圖形編輯器：%s", exc)
        return
    _EditorWindow(root, path, pairs, extra)
    try:
        root.mainloop()
    except Exception:
        logger.exception("錯字修正表編輯器發生錯誤。")


def open_editor(path: Path) -> threading.Thread:
    """在背景執行緒開啟編輯器視窗並回傳該執行緒。"""
    thread = threading.Thread(target=run_editor, args=(path,), name="hotwords-editor", daemon=True)
    thread.start()
    return thread
