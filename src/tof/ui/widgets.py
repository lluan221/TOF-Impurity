"""共享 GUI 控件."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Dict

from .constants import _FONT


class SearchControls:
    """氨基酸缺失 / 插入 / 副产物 + K/I/M + 缺失模式.

    主面板和批量导入对话框共用，避免两套控件慢慢分叉。
    调用方负责把 `self.frame` 放到合适位置。
    """

    def __init__(self, parent, *, loss: bool = True,
                 insertion: bool = False, byproduct: bool = True) -> None:
        self.var_loss = tk.BooleanVar(value=loss)
        self.var_loss_count = tk.StringVar(value="1")
        self.var_loss_mode = tk.StringVar(value="subset")
        self.var_insertion = tk.BooleanVar(value=insertion)
        self.var_insertion_count = tk.StringVar(value="1")
        self.var_insertion_mode = tk.StringVar(value="按位置")
        self.var_byproduct = tk.BooleanVar(value=byproduct)
        self.var_byproduct_count = tk.StringVar(value="1")

        self.frame = ttk.Frame(parent)
        self.frame.columnconfigure(2, weight=1)

        # 行 0: 氨基酸缺失
        ttk.Checkbutton(self.frame, text="氨基酸缺失",
                        variable=self.var_loss,
                        command=self.update_state).grid(
            row=0, column=0, sticky=tk.W)
        ttk.Label(self.frame, text="K≤").grid(
            row=0, column=1, sticky=tk.E, padx=(8, 2))
        self.cmb_loss_count = ttk.Combobox(
            self.frame, textvariable=self.var_loss_count,
            values=tuple(str(i) for i in range(1, 11)),
            state="readonly", width=3, font=_FONT)
        self.cmb_loss_count.grid(row=0, column=2, sticky=tk.W)
        ttk.Label(self.frame, text="模式").grid(
            row=0, column=3, sticky=tk.E, padx=(8, 2))
        self.cmb_loss_mode = ttk.Combobox(
            self.frame, textvariable=self.var_loss_mode,
            values=("subset", "truncation"), state="readonly",
            width=10, font=_FONT)
        self.cmb_loss_mode.grid(row=0, column=4, sticky=tk.W)

        # 行 1: 氨基酸插入
        ttk.Checkbutton(self.frame, text="氨基酸插入",
                        variable=self.var_insertion,
                        command=self.update_state).grid(
            row=1, column=0, sticky=tk.W)
        ttk.Label(self.frame, text="I≤").grid(
            row=1, column=1, sticky=tk.E, padx=(8, 2))
        self.cmb_insertion_count = ttk.Combobox(
            self.frame, textvariable=self.var_insertion_count,
            values=tuple(str(i) for i in range(1, 13)),
            state="readonly", width=3, font=_FONT)
        self.cmb_insertion_count.grid(row=1, column=2, sticky=tk.W)
        ttk.Label(self.frame, text="方式").grid(
            row=1, column=3, sticky=tk.E, padx=(8, 2))
        self.cmb_insertion_mode = ttk.Combobox(
            self.frame, textvariable=self.var_insertion_mode,
            values=("按位置", "按计数(可重复)"), state="readonly",
            width=14, font=_FONT)
        self.cmb_insertion_mode.grid(row=1, column=4, sticky=tk.W)

        # 行 2: 副产物叠加
        ttk.Checkbutton(self.frame, text="副产物叠加",
                        variable=self.var_byproduct,
                        command=self.update_state).grid(
            row=2, column=0, sticky=tk.W)
        ttk.Label(self.frame, text="M≤").grid(
            row=2, column=1, sticky=tk.E, padx=(8, 2))
        self.cmb_byproduct_count = ttk.Combobox(
            self.frame, textvariable=self.var_byproduct_count,
            values=tuple(str(i) for i in range(1, 6)),
            state="readonly", width=3, font=_FONT)
        self.cmb_byproduct_count.grid(row=2, column=2, sticky=tk.W)

        # 插入方式变化 → 调整 I 的可选范围 (按位置 1..5 / 按计数 1..12)
        self.var_insertion_mode.trace_add("write",
                                          lambda *_: self.update_state())
        self.update_state()

    def update_state(self) -> None:
        """勾选状态 → Combobox 启用/禁用; 插入方式 → I 的范围."""
        loss_state = "readonly" if self.var_loss.get() else "disabled"
        ins_state = "readonly" if self.var_insertion.get() else "disabled"
        by_state = "readonly" if self.var_byproduct.get() else "disabled"
        self.cmb_loss_count.configure(state=loss_state)
        self.cmb_loss_mode.configure(state=loss_state)
        self.cmb_insertion_count.configure(state=ins_state)
        self.cmb_insertion_mode.configure(state=ins_state)
        self.cmb_byproduct_count.configure(state=by_state)

        if self.var_insertion_mode.get().startswith("按计数"):
            self.cmb_insertion_count.configure(
                values=tuple(str(i) for i in range(1, 13)))
        else:
            self.cmb_insertion_count.configure(
                values=tuple(str(i) for i in range(1, 6)))
            try:
                if int(self.var_insertion_count.get()) > 5:
                    self.var_insertion_count.set("5")
            except (ValueError, TypeError):
                pass

    def params(self) -> Dict[str, object]:
        """当前选择 → analyze / batch_analyze 可用的参数字典."""
        return {
            "search_aa_loss": bool(self.var_loss.get()),
            "aa_loss_count": self.var_loss_count.get(),
            "aa_loss_mode": self.var_loss_mode.get(),
            "search_aa_insertion": bool(self.var_insertion.get()),
            "aa_insertion_count": self.var_insertion_count.get(),
            "aa_insertion_mode": ("count"
                                  if self.var_insertion_mode.get().startswith("按计数")
                                  else "positional"),
            "search_byproduct": bool(self.var_byproduct.get()),
            "byproduct_max_count": self.var_byproduct_count.get(),
        }
