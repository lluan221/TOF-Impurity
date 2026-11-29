"""「序列清洗」页 (CleanTabMixin).

把带 α/β/γ、alpha/beta/gamma、位置编号的文本清洗成可直接解析的序列,
并可一键填入「杂质解析」页的序列框.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from ..sequence import clean_sequence
from .constants import _FONT, _FONT_FAMILY


class CleanTabMixin:
    def _build_clean_panel(self, parent: ttk.Frame) -> None:
        frame = ttk.Frame(parent, padding=8)
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            frame,
            text="粘贴带装饰的序列文本 (如 α-MSH(1-13)、beta-Ala、gamma-Glu):",
            font=_FONT).grid(row=0, column=0, sticky=tk.W)

        paned = ttk.Panedwindow(frame, orient=tk.HORIZONTAL)
        paned.grid(row=1, column=0, sticky=tk.NSEW, pady=(6, 6))
        left = ttk.Frame(paned, padding=(0, 0, 4, 0))
        right = ttk.Frame(paned, padding=(4, 0, 0, 0))
        paned.add(left, weight=1)
        paned.add(right, weight=1)

        ttk.Label(left, text="原文:").pack(anchor=tk.W)
        self.clean_input = tk.Text(left, wrap=tk.WORD, font=_FONT, undo=True,
                                   height=18)
        in_sb = ttk.Scrollbar(left, orient=tk.VERTICAL,
                              command=self.clean_input.yview)
        self.clean_input.configure(yscrollcommand=in_sb.set)
        self.clean_input.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        in_sb.pack(side=tk.RIGHT, fill=tk.Y)

        ttk.Label(right, text="清洗结果 (可直接修改):").pack(anchor=tk.W)
        self.clean_output = tk.Text(right, wrap=tk.WORD, font=_FONT, undo=True,
                                    height=18)
        out_sb = ttk.Scrollbar(right, orient=tk.VERTICAL,
                               command=self.clean_output.yview)
        self.clean_output.configure(yscrollcommand=out_sb.set)
        self.clean_output.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        out_sb.pack(side=tk.RIGHT, fill=tk.Y)

        btns = ttk.Frame(frame)
        btns.grid(row=2, column=0, sticky=tk.W)
        ttk.Button(btns, text="清  洗", command=self._on_clean).pack(
            side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text="清洗并作为杂质解析序列 →",
                   command=self._on_clean_to_analyze).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text="复制结果", command=self._on_copy_clean).pack(
            side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text="清空", command=self._on_clear_clean).pack(
            side=tk.LEFT)

        ttk.Label(
            frame,
            text="规则: 去掉希腊字母/英文写法/位置编号; 保留 Ac-/des-/D-/L-、"
                 "括号内真实侧链、小数 (分子量) 和残基内数字 (C20 / H2N).\n"
                 "多行输入逐行清洗; 「清洗并作为杂质解析序列」取第一条非空结果。",
            font=(_FONT_FAMILY, 8), foreground="#666",
            justify=tk.LEFT).grid(row=3, column=0, sticky=tk.W, pady=(6, 0))

        frame.rowconfigure(1, weight=1)
        frame.columnconfigure(0, weight=1)

    # ------------------------------------------------------------
    # 回调
    # ------------------------------------------------------------
    def _clean_current_text(self) -> str:
        raw = self.clean_input.get("1.0", "end-1c")
        cleaned = clean_sequence(raw)
        self.clean_output.delete("1.0", tk.END)
        self.clean_output.insert("1.0", cleaned)
        return cleaned

    def _on_clean(self) -> None:
        raw = self.clean_input.get("1.0", "end-1c")
        if not raw.strip():
            self._set_status("序列清洗: 请先粘贴原文。", error=True)
            return
        cleaned = self._clean_current_text()
        n_in = len([ln for ln in raw.splitlines() if ln.strip()])
        n_out = len(cleaned.splitlines()) if cleaned else 0
        self._set_status(
            f"序列清洗: {n_in} 行 → {n_out} 行"
            + ("" if cleaned else " (全部被清洗, 结果为空)"))

    def _on_clean_to_analyze(self) -> None:
        # 优先用右侧结果框 (允许用户手工修正); 为空时才回退到清洗原文.
        cleaned = self.clean_output.get("1.0", "end-1c")
        if not cleaned.strip():
            cleaned = self._clean_current_text()
        lines = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
        if not lines:
            messagebox.showwarning(
                "没有可用序列",
                "清洗结果为空, 无法填入「杂质解析」。\n"
                "请检查原文是否包含可识别的序列。")
            self._set_status("序列清洗: 结果为空, 未填入。", error=True)
            return
        seq = lines[0]
        self.var_seq.set(seq)
        self.notebook.select(0)
        self.entry_seq.focus_set()
        extra = "" if len(lines) == 1 else f" (只取第 1 条, 共 {len(lines)} 条)"
        self._set_status(f"已填入杂质解析序列: {seq}{extra}")

    def _on_copy_clean(self) -> None:
        text = self.clean_output.get("1.0", "end-1c")
        if not text.strip():
            self._set_status("序列清洗: 没有可复制的结果。", error=True)
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self._set_status("序列清洗: 结果已复制到剪贴板。")

    def _on_clear_clean(self) -> None:
        self.clean_input.delete("1.0", tk.END)
        self.clean_output.delete("1.0", tk.END)
        self._set_status("序列清洗: 已清空。")
