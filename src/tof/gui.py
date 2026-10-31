"""Tkinter GUI: 单窗口解析界面 (v6.0).

公开 API: ``main``.

v4.9 相对 v4.8 改动:
- 组合搜索改为 3 个 Checkbutton (氨基酸缺失/插入/副产物叠加) + 3 个 K/M Combobox,
  替代 v4.8 的 7 个独立 Checkbutton; 修复 cb_frame 与 sub_multi_loss 同 row=11 的布局重叠 bug
- K 范围扩大: 缺失 1..10 (原 v4.7/4.8 限 1..6), 插入/副产物 1..5
- 新增 "Piperidine amide (Asp/Glu)" 修饰 (Fmoc 脱保护副反应)

v4.8 相对 v4.7 改动:
- 组合搜索改为 7 个独立 Checkbutton, 替代 v4.7 的 5 档 Combobox; multi_loss 控件默认隐藏
- 主窗口 1100x680 → 1100x800, 适配新控件
- 列表去掉名称列 (描述+类别已含该信息)

v4.7 相对 v4.6 改动:
- 新增 combo_mode="multi_loss": 多 AA 缺失 (截断/任意子集) + 多修饰组合
- 输入区新增 4 个控件: 缺失模式 Combobox / 缺失 AA 数 Entry / 修饰数 Entry / 候选数估算 Label
- 默认 disabled; 选 multi_loss 时自动启用并实时刷新估算
- 标题栏下方加单同位素峰提示条 (浅黄底深棕字加粗, 左对齐)

设计:
- 输入区 (左, 固定宽) + 结果区 (右, 自适应) + 状态栏 (下)
- 结果区: 顶部筛选栏 + Treeview
- "解析" / "下一个杂质" / 导出 (菜单或按钮)
- 复用 SessionState 跨迭代, 仅 m/z + 电荷在 "下一个杂质" 时变
- 字体 Microsoft YaHei 10pt (CJK)
"""
from __future__ import annotations

import math
import os
import sys
import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .analyze import AnalysisResult, analyze
from .cli import SessionState
from .importers import batch_analyze, parse_csv
from .modifications import FREE_SIDE_CHAIN
from .parse import parse_complex_sequence
from .report import (
    export_to_csv,
    export_to_csv_multi,
    export_to_json,
    export_to_json_multi,
    result_to_rows,
)
from .residues import AA_1TO3
from .sequence import sequence_mass
from .spps import (
    SppsResult,
    common_protections,
    export_spps_csv,
    format_sequence,
    is_protection,
    known_protections,
    parse_spps,
    spps_cycles,
)


# 字体 (Win10/11 显式指定 CJK, 避免 ttk 默认 fallback 出方块)
_FONT_FAMILY = "Microsoft YaHei"
_FONT_SIZE = 10
_FONT_TITLE = (_FONT_FAMILY, 14, "bold")
_FONT = (_FONT_FAMILY, _FONT_SIZE)
_FONT_HEADING = (_FONT_FAMILY, _FONT_SIZE, "bold")

# Treeview 列定义 (cid, 显示标题, 宽度, 锚点)
# v4.8: 名称与描述高度重复, 删名称; 类别已包含名称信息 (单氨基酸-添加/缺失 等).
_TREE_COLS: List[Tuple[str, str, int, str]] = [
    ("matched", "匹配", 6, "center"),
    ("category", "类别", 16, "w"),
    ("description", "描述", 60, "w"),
    ("delta_m", "Δm (Da)", 12, "e"),
    ("deviation", "偏差 (Da)", 12, "e"),
]

# 数值列 (点击表头时按 float 排)
_NUMERIC_COLS = {"delta_m", "deviation"}

# TSV 表头 (复制用)
_TSV_HEADERS = ["匹配", "类别", "描述", "Δm (Da)", "偏差 (Da)"]

# SPPS 逐 cycle 表格 (cid, 显示标题, 宽度, 锚点)
# "prot" 列可双击下拉改保护基 (下拉优先于序列里手写的)
_SPPS_COLS: List[Tuple[str, str, int, str]] = [
    ("cycle", "Cycle", 55, "center"),
    ("residue", "接上残基", 90, "center"),
    ("prot", "保护基", 90, "center"),
    ("seq", "累计序列 (N→C)", 230, "w"),
    ("mass_bare", "裸肽质量 (Da)", 120, "e"),
    ("delta_bare", "Δ 裸肽 (Da)", 110, "e"),
    ("mass_fmoc", "带Fmoc (Da)", 120, "e"),
    ("delta_fmoc", "Δ 带Fmoc (Da)", 115, "e"),
    ("mass_mid", "带Fmoc+侧链 (Da)", 140, "e"),
    ("delta_mid", "Δ 带Fmoc+侧链 (Da)", 140, "e"),
]
_SPPS_COL_TITLE = {cid: title for cid, title, _w, _a in _SPPS_COLS}
_SPPS_COL_WIDTH = {cid: w for cid, _t, w, _a in _SPPS_COLS}
_SPPS_COL_ANCHOR = {cid: a for cid, _t, _w, a in _SPPS_COLS}

# 显示模式 → 可见列 (裸肽 / 带Fmoc / 带Fmoc+侧链 / 全部)
_SPPS_MODES: Dict[str, Tuple[str, ...]] = {
    "裸肽": ("cycle", "residue", "prot", "seq", "mass_bare", "delta_bare"),
    "带Fmoc": ("cycle", "residue", "prot", "seq", "mass_fmoc", "delta_fmoc"),
    "带Fmoc+侧链": ("cycle", "residue", "prot", "seq", "mass_mid", "delta_mid"),
    "全部": ("cycle", "residue", "prot", "seq",
             "mass_bare", "delta_bare", "mass_fmoc", "delta_fmoc",
             "mass_mid", "delta_mid"),
}
_SPPS_DEFAULT_MODE = "全部"


def _sort_key(col: str):
    """生成 _all_rows 行的排序 key. 数值列用 float, 其它用 str."""
    def key(r: dict):
        v = r.get(col)
        if col in _NUMERIC_COLS:
            try:
                return float(v)
            except (TypeError, ValueError):
                return 0.0
        return str(v) if v is not None else ""
    return key


class App(tk.Tk):
    """主窗口. 用法: ``App().mainloop()``."""

    def __init__(self) -> None:
        super().__init__()
        self.title("TOF-Impurity v6.0 — 多肽质谱杂质解析")
        self.geometry("1280x720")
        self.minsize(1000, 540)

        self.state = SessionState()
        self.results: List[AnalysisResult] = []
        self.timestamps: List[str] = []
        self._sort_state: dict = {}  # col -> "asc"/"desc"
        self._busy: bool = False    # 防重复点「解析」造成历史里多一条幽灵记录 (BUG #50)

        # SPPS 逐 cycle (第二页签)
        self._spps_result: Optional[SppsResult] = None
        self._spps_prot: Dict[int, str] = {}   # 表格下拉改的保护基 (残基下标 → token)
        self._spps_src_seq: str = ""            # 生成当前结果的序列文本 (判断用户是否手改过)

        # v4.5: 筛选状态
        self._all_rows: List[dict] = []         # 当前解析的全部候选 (过滤源)
        self._filtered_rows: List[dict] = []     # 当前显示的 (过滤后)
        self._var_filter_text: tk.StringVar = tk.StringVar(value="")
        self._var_filter_cat: tk.StringVar = tk.StringVar(value="全部")
        self._var_filter_matched: tk.BooleanVar = tk.BooleanVar(value=False)

        self._apply_font()
        self._build_menu()
        self._build_ui()
        self._bind_keys()

    # ============================================================
    # 时间戳辅助
    # ============================================================

    @staticmethod
    def _now_str() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # ============================================================
    # UI 构建
    # ============================================================

    def _apply_font(self) -> None:
        """设置全局 CJK 字体."""
        style = ttk.Style(self)
        available = style.theme_names()
        for theme in ("vista", "winnative", "clam"):
            if theme in available:
                style.theme_use(theme)
                break
        style.configure(".", font=_FONT)
        style.configure("Treeview", font=_FONT, rowheight=22)
        style.configure("Treeview.Heading", font=_FONT_HEADING)
        style.configure("TLabel", font=_FONT)
        style.configure("TButton", font=_FONT)
        style.configure("TCheckbutton", font=_FONT)
        style.configure("TMenubutton", font=_FONT)
        style.configure("Status.TLabel", font=_FONT, foreground="#444")
        # 单同位素峰提示条 (浅黄底 + 深棕字, 醒目 best practice 提示)
        style.configure("Hint.TFrame", background="#FFF8E1")
        style.configure("Hint.TLabel", background="#FFF8E1", foreground="#5D4037", font=_FONT_HEADING)

    def _build_menu(self) -> None:
        """菜单栏: 文件 / 编辑 / 帮助."""
        menubar = tk.Menu(self)

        # 文件
        m_file = tk.Menu(menubar, tearoff=False)
        m_file.add_command(label="导入 CSV (批量解析)...",
                           command=self._on_import_csv,
                           accelerator="Ctrl+I")
        m_file.add_separator()
        m_file.add_command(label="导出合并 CSV...",
                           command=lambda: self._on_export("csv"),
                           accelerator="Ctrl+E")
        m_file.add_command(label="导出合并 JSON...",
                           command=lambda: self._on_export("json"))
        m_file.add_separator()
        m_file.add_command(label="导出当前结果 CSV",
                           command=lambda: self._on_export_current("csv"),
                           accelerator="Ctrl+Shift+E")
        m_file.add_command(label="导出当前结果 JSON",
                           command=lambda: self._on_export_current("json"),
                           accelerator="Ctrl+Shift+J")
        m_file.add_separator()
        m_file.add_command(label="清空历史",
                           command=self._on_clear_history,
                           accelerator="Ctrl+L")
        m_file.add_separator()
        m_file.add_command(label="退出", command=self.destroy)
        menubar.add_cascade(label="文件", menu=m_file)

        # 编辑
        m_edit = tk.Menu(menubar, tearoff=False)
        m_edit.add_command(label="复制选中行 (TSV)",
                           command=self._copy_selection,
                           accelerator="Ctrl+C")
        m_edit.add_command(label="复制全部行 (TSV)",
                           command=self._copy_all,
                           accelerator="Ctrl+Shift+C")
        m_edit.add_command(label="全选",
                           command=self._select_all,
                           accelerator="Ctrl+A")
        menubar.add_cascade(label="编辑", menu=m_edit)

        # 帮助
        m_help = tk.Menu(menubar, tearoff=False)
        m_help.add_command(label="杂质索引 (Yang 2016)...", command=self._show_yang_index)
        m_help.add_separator()
        m_help.add_command(label="关于 TOF-Impurity", command=self._show_about)
        menubar.add_cascade(label="帮助", menu=m_help)

        self.config(menu=menubar)

    def _build_ui(self) -> None:
        """创建窗口组件.

        根布局用 grid (标题 / Notebook / 状态栏 三行):
        pack 时状态栏会被 Notebook 的请求高度挤掉 (Notebook 多一层标签栏,
        请求高度超过窗口 → 最后 pack 的 BOTTOM widget 拿到 0 高度).
        grid 保证状态栏永远拿到自己的请求高度, Notebook 用剩余空间.
        """
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # 顶部标题栏
        ttk.Label(self, text="TOF-Impurity v6.0 — 多肽质谱杂质解析",
                  font=_FONT_TITLE).grid(row=0, column=0, sticky=tk.EW, pady=(8, 4))

        # 主体: Notebook (杂质解析 / SPPS 逐 cycle)
        nb = ttk.Notebook(self)
        nb.grid(row=1, column=0, sticky=tk.NSEW, padx=8, pady=4)
        self.notebook = nb
        tab_main = ttk.Frame(nb)
        tab_spps = ttk.Frame(nb)
        nb.add(tab_main, text="杂质解析")
        nb.add(tab_spps, text="SPPS 逐 cycle")

        # 单同位素峰提示条 (浅黄, 加粗, 醒目) — 只对「杂质解析」页有意义
        hint_frame = ttk.Frame(tab_main, style="Hint.TFrame", padding=(12, 8))
        hint_label = ttk.Label(hint_frame,
                  text="💡 m/z 应取该色谱峰的【单同位素峰】(同位素簇最左侧的第一个峰), "
                       "而非同位素簇中心或最大峰, 否则 Δm 会偏离整 1 Da 的倍数.",
                  style="Hint.TLabel",
                  justify=tk.LEFT,
                  wraplength=1000)
        hint_label.pack(side=tk.LEFT, fill=tk.X, expand=True)
        hint_frame.pack(side=tk.TOP, fill=tk.X, padx=8, pady=(0, 6))

        # 杂质解析: 左右分栏
        body = ttk.Panedwindow(tab_main, orient=tk.HORIZONTAL)
        body.pack(fill=tk.BOTH, expand=True)

        self._build_input_panel(body)
        self._build_result_panel(body)

        # SPPS 逐 cycle
        self._build_spps_panel(tab_spps)

        # 底部状态栏
        self.status_var = tk.StringVar(value="就绪。输入序列或分子量 + 实测 m/z, 点击「解析」。")
        self.status_label = ttk.Label(self, textvariable=self.status_var,
                                      style="Status.TLabel", anchor=tk.W,
                                      relief=tk.SUNKEN, padding=(8, 2))
        self.status_label.grid(row=2, column=0, sticky=tk.EW)

        # 启动后焦点放到序列输入框
        self.entry_seq.focus_set()

    # ============================================================
    # SPPS 逐 cycle 页
    # ============================================================

    def _build_spps_panel(self, parent: ttk.Frame) -> None:
        """SPPS 逐 cycle 计算页: 输入序列 → 逐 cycle 精确分子量表."""
        frame = ttk.Frame(parent, padding=8)
        frame.pack(fill=tk.BOTH, expand=True)

        # 输入行
        ttk.Label(frame, text="序列:").grid(row=0, column=0, sticky=tk.W)
        self.var_spps_seq = tk.StringVar(value="H-Gly-Phe-Leu-Lys-OH")
        self.entry_spps_seq = ttk.Entry(frame, textvariable=self.var_spps_seq, font=_FONT)
        self.entry_spps_seq.grid(row=0, column=1, sticky=tk.EW, padx=(6, 8))

        self.var_spps_auto = tk.BooleanVar(value=True)
        ttk.Checkbutton(frame, text="自动套用侧链保护基",
                        variable=self.var_spps_auto).grid(row=0, column=2, sticky=tk.W)
        self.var_spps_auto.trace_add("write",
                                     lambda *_: self._spps_recalc(quiet=True))

        ttk.Label(frame, text="显示:").grid(row=0, column=3, sticky=tk.E, padx=(12, 4))
        self.var_spps_mode = tk.StringVar(value=_SPPS_DEFAULT_MODE)
        self.cmb_spps_mode = ttk.Combobox(frame, textvariable=self.var_spps_mode,
                                          values=tuple(_SPPS_MODES.keys()),
                                          state="readonly", width=12, font=_FONT)
        self.cmb_spps_mode.grid(row=0, column=4, sticky=tk.W)
        self.var_spps_mode.trace_add("write", lambda *_: self._spps_refresh_columns())

        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=0, column=5, sticky=tk.E, padx=(12, 0))
        ttk.Button(btn_frame, text="计  算", command=self._spps_on_calc).pack(
            side=tk.LEFT, padx=(0, 4))
        ttk.Button(btn_frame, text="导出 CSV", command=self._spps_on_export).pack(
            side=tk.LEFT, padx=(0, 4))
        ttk.Button(btn_frame, text="填入杂质解析 →",
                   command=self._spps_fill_to_main).pack(side=tk.LEFT)

        # 说明行
        ttk.Label(frame,
                  text="cycle 1 = C 端残基 (SPPS 从 C 端往 N 端接)。"
                       "裸肽 = 完全脱保护+完全裂解 (对应截短杂质峰); "
                       "带Fmoc = 只带 N 端 Fmoc; 带Fmoc+侧链 = 偶联完未脱保护。\n"
                       "双击「保护基」列 → 下拉改该残基的侧链保护基 (按侧链官能团给候选: "
                       "胺/咪唑/吲哚/胍基/巯基/羟基/羧基/酰胺; 侧链无官能团的残基 "
                       "Phe/Leu/Ile/Val/Met/Ala/Gly/Pro 等不弹下拉), "
                       "优先于序列里手写的 (选 Free 或清空 = 显式不加保护基); "
                       "双击其它列 → 把该 cycle 的截短序列填进「杂质解析」页 "
                       "(保留侧链残基, 剥掉保护基)。\n"
                       "候选表 = data/modifications.csv 的 side_chain_prot 行 applies_to 列 "
                       "(写明该保护基能保护哪些残基); 下拉框可手输自定义 token (须在保护基表里)。",
                  foreground="#444", justify=tk.LEFT).grid(row=1, column=0, columnspan=6,
                                                          sticky=tk.W, pady=(6, 4))

        # 结果表
        tree_frame = ttk.Frame(frame)
        tree_frame.grid(row=2, column=0, columnspan=6, sticky=tk.NSEW)
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)

        cols = _SPPS_MODES[_SPPS_DEFAULT_MODE]
        self.spps_tree = ttk.Treeview(tree_frame, columns=cols, show="headings")
        vsb = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.spps_tree.yview)
        # 「全部」模式 10 列 (~1210px) 在窄窗口放不下 → 配横向滚动条
        hsb = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL, command=self.spps_tree.xview)
        self.spps_tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.spps_tree.grid(row=0, column=0, sticky=tk.NSEW)
        vsb.grid(row=0, column=1, sticky=tk.NS)
        hsb.grid(row=1, column=0, sticky=tk.EW)
        for cid in cols:
            self.spps_tree.heading(cid, text=_SPPS_COL_TITLE[cid])
            self.spps_tree.column(cid, width=_SPPS_COL_WIDTH[cid],
                                  anchor=_SPPS_COL_ANCHOR[cid])
        # 双击: 保护基列 → 下拉编辑; 其它列 → 填入杂质解析页
        self.spps_tree.bind("<Double-Button-1>", self._spps_on_tree_dblclick)

        frame.rowconfigure(2, weight=1)
        frame.columnconfigure(1, weight=1)

    def _spps_refresh_columns(self) -> None:
        """显示模式变化 → 重建列 + 重填表."""
        tree = self.spps_tree
        items = tree.get_children()
        if items:
            tree.delete(*items)
        cols = _SPPS_MODES.get(self.var_spps_mode.get(), _SPPS_MODES[_SPPS_DEFAULT_MODE])
        tree["columns"] = cols
        for cid in cols:
            tree.heading(cid, text=_SPPS_COL_TITLE[cid])
            tree.column(cid, width=_SPPS_COL_WIDTH[cid],
                        anchor=_SPPS_COL_ANCHOR[cid])
        self._spps_fill()

    def _spps_fill(self) -> None:
        """把当前结果填进表格."""
        tree = self.spps_tree
        items = tree.get_children()
        if items:
            tree.delete(*items)
        res = self._spps_result
        if res is None:
            return
        final_b = res.final_mass_bare
        final_f = res.final_mass_fmoc
        final_m = res.final_mass_intermediate
        cols = _SPPS_MODES.get(self.var_spps_mode.get(), _SPPS_MODES[_SPPS_DEFAULT_MODE])
        for c in res.cycles:
            vals = []
            for cid in cols:
                if cid == "cycle":
                    vals.append(c.cycle)
                elif cid == "residue":
                    vals.append(c.residue)
                elif cid == "prot":
                    vals.append("+".join(c.protections) or "-")
                elif cid == "seq":
                    vals.append(c.sequence)
                elif cid == "mass_bare":
                    vals.append(f"{c.mass_bare:.4f}")
                elif cid == "delta_bare":
                    vals.append(f"{c.mass_bare - final_b:+.4f}")
                elif cid == "mass_fmoc":
                    vals.append(f"{c.mass_fmoc:.4f}")
                elif cid == "delta_fmoc":
                    vals.append(f"{c.mass_fmoc - final_f:+.4f}")
                elif cid == "mass_mid":
                    vals.append(f"{c.mass_intermediate:.4f}")
                elif cid == "delta_mid":
                    vals.append(f"{c.mass_intermediate - final_m:+.4f}")
            tree.insert("", tk.END, values=vals)

    def _spps_on_calc(self) -> None:
        """按当前输入算逐 cycle 分子量."""
        self._spps_recalc()

    def _spps_recalc(self, quiet: bool = False) -> None:
        """按序列框文本 + 自动保护基开关重算并填表.

        quiet=True 时不弹错误框 (自动开关触发时用), 只更新状态栏.
        """
        seq = self.var_spps_seq.get()
        try:
            res = spps_cycles(seq, auto_protection=bool(self.var_spps_auto.get()))
        except (ValueError, KeyError, IndexError) as e:
            self._spps_result = None
            self._spps_prot = {}
            self._spps_src_seq = ""
            self._spps_fill()
            if not quiet:
                messagebox.showerror("SPPS 计算失败", f"序列无效:\n{e}\n\n输入: {seq}")
            self.status_var.set(f"SPPS: 序列无效 — {e}")
            return
        self._spps_result = res
        self._spps_prot = {}
        self._spps_src_seq = seq
        self._spps_refresh_columns()
        self.status_var.set(
            f"SPPS: {len(res.cycles)} 个 cycle | 终产物裸肽 {res.final_mass_bare:.4f} Da"
            f" | 带Fmoc {res.final_mass_fmoc:.4f} Da"
            f" | 带Fmoc+侧链 {res.final_mass_intermediate:.4f} Da"
            f" | {res.n_term} / {res.c_term}")

    # -------- 保护基下拉 (表格单元格内编辑) --------

    def _spps_on_tree_dblclick(self, event) -> None:
        """双击表格: 保护基列 → 下拉改保护基; 其它列 → 填入杂质解析页."""
        tree = self.spps_tree
        if tree.identify_region(event.x, event.y) != "cell":
            return
        col = tree.identify_column(event.x)
        iid = tree.identify_row(event.y)
        if not col or not iid:
            return
        cid = tree["columns"][int(col.lstrip("#")) - 1]
        if cid == "prot":
            self._spps_open_prot_editor(iid)
        else:
            self._spps_fill_to_main(iid)

    def _spps_row_for_cycle(self, cycle: int) -> Optional[str]:
        """按 cycle 号找当前表格行 (重算后 iid 会变, 不能沿用旧 iid)."""
        for iid in self.spps_tree.get_children():
            try:
                if int(self.spps_tree.item(iid, "values")[0]) == cycle:
                    return iid
            except (ValueError, TypeError, IndexError):
                continue
        return None

    def _spps_open_prot_editor(self, iid: str) -> None:
        """在「保护基」单元格里弹出下拉框 (该残基常用保护基 + Free + 自定义输入).

        侧链没有反应性官能团的残基 (Phe/Leu/Ile/Val/Met/Ala/Gly/Pro ...) 不弹下拉;
        侧链已被接枝基团占用的残基 (Lys(AEEA-gGlu)) 也不再弹 (官能团已被占).
        """
        tree = self.spps_tree
        res = self._spps_result
        if res is None:
            return
        try:
            cycle = int(tree.item(iid, "values")[0])
        except (ValueError, TypeError, IndexError):
            return

        # v6.0 BUG #65: 用户改了序列文本但没点「计算」时, 表格是旧的.
        # 先按文本重算, 再按 cycle 号找新行 —— 否则保护基会写到旧下标对应的
        # 另一个残基上 (旧表 idx 3 = Lys, 新文本 idx 3 = Phe).
        if self.var_spps_seq.get() != self._spps_src_seq:
            self._spps_recalc(quiet=True)
            if self._spps_result is None:
                self.status_var.set("序列无效, 请先修正后再改保护基。")
                return
            fresh_iid = self._spps_row_for_cycle(cycle)
            if fresh_iid is None:
                self.status_var.set(
                    f"当前序列没有 cycle {cycle}, 不能改保护基。")
                return
            iid = fresh_iid
            res = self._spps_result

        parse = res.parse
        n = len(parse.main_chain)
        idx = n - cycle
        if not (0 <= idx < n):
            return
        aa = parse.main_chain[idx]

        # v6.0 BUG #66: 侧链已被接枝基团占用 → 该官能团不空着, 不给候选
        occupied = parse.side_chains.get(idx)
        if occupied:
            self.status_var.set(
                f"{aa} 的侧链已被 {'-'.join(occupied)} 占用, 不能再加保护基。")
            return

        candidates = common_protections(aa)
        if not candidates:
            self.status_var.set(
                f"{aa} 的侧链没有可保护的基团 (无反应性官能团), 不提供保护基下拉。")
            return
        # Free = 显式去掉保护基 (自动保护基不再覆盖)
        values = list(candidates)
        if FREE_SIDE_CHAIN not in values:
            values.append(FREE_SIDE_CHAIN)
        bbox = tree.bbox(iid, "prot")
        if not bbox:
            return
        x, y, w, h = bbox
        cb = ttk.Combobox(tree, values=values,
                          state="normal", font=_FONT)
        cb.place(x=x, y=y, width=w, height=h)
        current = res.cycles[cycle - 1].protections
        cb.set(current[0] if current else "")
        cb.focus_set()
        cb.selection_range(0, tk.END)

        done = {"closed": False}

        def finish(commit: bool) -> None:
            if done["closed"]:
                return
            done["closed"] = True
            val = cb.get().strip() if commit else None
            try:
                cb.destroy()
            except tk.TclError:
                pass
            if val is not None:
                self._spps_set_protection(idx, val, expected_aa=aa)

        def commit_later() -> None:
            # 点下拉列表也会失焦 → 延迟提交, 让点选先落到 Combobox 里
            try:
                tree.after(150, lambda: finish(True))
            except tk.TclError:
                finish(True)

        cb.bind("<Return>", lambda e: finish(True))
        cb.bind("<Escape>", lambda e: finish(False))
        cb.bind("<FocusOut>", lambda e: commit_later())
        cb.bind("<<ComboboxSelected>>", lambda e: tree.after(0, lambda: finish(True)))

    def _spps_set_protection(self, idx: int, token: str,
                             expected_aa: Optional[str] = None) -> None:
        """把表格下拉选的保护基写回序列文本 (下拉优先于序列里手写的).

        空串 = 用户要"去掉保护基" → 写 Free 哨兵 (自动保护基不再覆盖).
        expected_aa: 下拉打开时该位置的残基; 文本若已改动且残基变了就拒绝写入.
        """
        if self._spps_result is None:
            return
        token = token.strip()
        if not token:
            token = FREE_SIDE_CHAIN
        if not is_protection(token):
            messagebox.showerror(
                "未知保护基",
                f"'{token}' 不是已知保护基。\n\n"
                f"可用: {', '.join(known_protections())}\n\n"
                f"要加新的: 在 data/modifications.csv 加一行 side_chain_prot "
                f"(token + 质量; applies_to 列写它能保护哪些残基), 重启程序即可。")
            return
        seq = self.var_spps_seq.get()
        try:
            parse = parse_spps(seq)
        except (ValueError, KeyError, IndexError) as e:
            messagebox.showerror("序列无效",
                                 f"序列无效, 改不了保护基:\n{e}\n\n输入: {seq}")
            return
        if not (0 <= idx < len(parse.main_chain)):
            messagebox.showwarning("序列已改动", "序列文本改过了, 请先点「计算」刷新表格。")
            return
        # v6.0 BUG #65: 下标没越界不代表残基还是同一行 (长度相同的改写)
        if expected_aa is not None and parse.main_chain[idx] != expected_aa:
            messagebox.showwarning(
                "序列已改动",
                f"序列第 {idx + 1} 个残基已从 {expected_aa} 改成 "
                f"{parse.main_chain[idx]}, 保护基没有写入。\n\n"
                f"请先点「计算」刷新表格后再改。")
            return
        # 序列文本被手工改过 → 之前的选择作废 (残基位置可能已经变了)
        prot_map = dict(self._spps_prot) if seq == self._spps_src_seq else {}
        prot_map[idx] = token
        self.var_spps_seq.set(format_sequence(parse, prot_map))
        self._spps_recalc()

    def _spps_fill_to_main(self, iid: Optional[str] = None) -> None:
        """把选中 cycle 的截短序列填进「杂质解析」页的序列框 (理论侧)."""
        tree = self.spps_tree
        res = self._spps_result
        if res is None:
            messagebox.showwarning("没有数据", "请先点「计算」生成逐 cycle 分子量。")
            return
        if iid is None:
            sel = tree.selection()
            if not sel:
                messagebox.showwarning("没有选中行", "请先在表格里选中一个 cycle。")
                return
            iid = sel[0]
        values = tree.item(iid, "values")
        if not values:
            return
        try:
            cycle = int(values[0])
        except (ValueError, TypeError, IndexError):
            return

        # v6.0 BUG #65: 文本改过但没点计算 → 表格是旧的, 先按当前文本重算
        if self.var_spps_seq.get() != self._spps_src_seq:
            self._spps_recalc(quiet=True)
            if self._spps_result is None:
                messagebox.showwarning(
                    "序列无效", "当前序列无效, 请先修正并点「计算」。")
                return
            res = self._spps_result

        parse = res.parse
        n = len(parse.main_chain)
        idx = n - cycle
        if not (0 <= idx < n):
            self.status_var.set(
                f"当前序列只有 {n} 个残基, 没有 cycle {cycle}。")
            return
        # cycle < n = 截短片段 (N 端自由氨基); cycle = n = 完整产物 (保留原 N 端修饰)
        # Fmoc- 是保护基 (最终会脱掉) → 填自由氨基, 否则杂质解析页会把 Fmoc 算进去
        prefix = (parse.prefix if (cycle == n and not parse.n_is_protection)
                  else "H-")
        # v6.0 BUG #64: 保留侧链残基 (如 AEEA-gGlu), 只剥掉保护基
        # (Boc/Dde/.../Free), 否则填过去的理论质量比 SPPS 裸肽列少一大截.
        text = format_sequence(parse, {i: "" for i in range(n)},
                               prefix=prefix, start=idx)
        self.var_seq.set(text)
        self.notebook.select(0)
        mass = res.cycles[cycle - 1].mass_bare
        self.status_var.set(
            f"已填入 cycle {cycle} 截短序列 '{text}' (裸肽 {mass:.4f} Da) — "
            f"请在「实测 m/z」填实测峰位, 再点「解析」")
        self.entry_seq.focus_set()

    def _spps_on_export(self) -> None:
        """导出逐 cycle 表到 CSV."""
        res = self._spps_result
        if res is None:
            messagebox.showwarning("没有数据", "请先点「计算」生成逐 cycle 分子量。")
            return
        path = filedialog.asksaveasfilename(
            title="导出 SPPS 逐 cycle 表",
            defaultextension=".csv",
            initialfile="spps_cycles.csv",
            filetypes=[("CSV 文件", "*.csv")],
        )
        if not path:
            return
        try:
            export_spps_csv(res, path)
        except OSError as e:
            messagebox.showerror("导出失败", f"写文件失败:\n{e}")
            self.status_var.set(f"SPPS: 导出失败 — {e}")
            return
        self.status_var.set(f"SPPS: 已导出 {path}")

    def _build_input_panel(self, parent: ttk.Panedwindow) -> None:
        """左侧输入面板."""
        frame = ttk.Frame(parent, padding=8)
        parent.add(frame, weight=0)

        # 序列
        ttk.Label(frame, text="序列 / 分子量 (Da):").grid(row=0, column=0, sticky=tk.W, pady=(0, 2))
        self.var_seq = tk.StringVar(value="GAG")
        self.entry_seq = ttk.Entry(frame, textvariable=self.var_seq, font=_FONT)
        self.entry_seq.grid(row=1, column=0, sticky=tk.EW, pady=(0, 8))

        # 实测 m/z
        ttk.Label(frame, text="实测 m/z:").grid(row=2, column=0, sticky=tk.W, pady=(0, 2))
        self.var_mz = tk.StringVar(value="205.10")
        self.entry_mz = ttk.Entry(frame, textvariable=self.var_mz, font=_FONT)
        self.entry_mz.grid(row=3, column=0, sticky=tk.EW, pady=(0, 8))

        # 电荷数
        ttk.Label(frame, text="电荷数 (正/负整数):").grid(row=4, column=0, sticky=tk.W, pady=(0, 2))
        self.var_charge = tk.StringVar(value="1")
        self.entry_charge = ttk.Entry(frame, textvariable=self.var_charge, font=_FONT)
        self.entry_charge.grid(row=5, column=0, sticky=tk.EW, pady=(0, 8))

        # 容差 (Da)
        ttk.Label(frame, text="容差 (Da):").grid(row=6, column=0, sticky=tk.W, pady=(0, 2))
        self.var_tol = tk.StringVar(value="0.0500")
        self.entry_tol = ttk.Entry(frame, textvariable=self.var_tol, font=_FONT)
        self.entry_tol.grid(row=7, column=0, sticky=tk.EW, pady=(0, 8))

        # 容差 (ppm, 可选)
        ttk.Label(frame, text="容差 (ppm, 可选):").grid(row=8, column=0, sticky=tk.W, pady=(0, 2))
        self.var_ppm = tk.StringVar(value="")
        self.entry_ppm = ttk.Entry(frame, textvariable=self.var_ppm, font=_FONT)
        self.entry_ppm.grid(row=9, column=0, sticky=tk.EW, pady=(0, 8))

        # === v4.9: 组合搜索 (3 个独立 Checkbutton + 3 个 Combobox, 化学意义重组) ===
        # 替代 v4.8 的 7 个独立 Checkbutton. 7-checkbox 已并入这 3 个:
        # - 氨基酸缺失 (subset) → 覆盖 multi_loss K=1..10 + two_aa subset 等价
        # - 氨基酸插入 → 覆盖 peptide_mod +AA + single_aa_mod +AA
        # - 副产物叠加 → 覆盖 single_aa_mod ± + multi_mod K=2..5
        ttk.Label(frame, text="组合搜索 (勾选启用):").grid(
            row=10, column=0, sticky=tk.W, pady=(0, 2))

        # 默认勾 ☑氨基酸缺失 + ☑副产物叠加 (常用杂质场景), 不勾 ☐氨基酸插入 (罕见场景)
        self.var_search_aa_loss = tk.BooleanVar(value=True)
        self.var_search_aa_insertion = tk.BooleanVar(value=False)
        self.var_search_byproduct = tk.BooleanVar(value=True)

        # 参数 StringVar (默认值)
        self.var_aa_loss_count = tk.StringVar(value="1")
        self.var_aa_loss_mode = tk.StringVar(value="subset")
        self.var_aa_insertion_count = tk.StringVar(value="1")
        self.var_byproduct_max_count = tk.StringVar(value="1")

        self.cb_frame = ttk.Frame(frame)
        self.cb_frame.grid(row=11, column=0, sticky=tk.EW)
        self.cb_frame.columnconfigure(2, weight=1)

        # 行 0: 氨基酸缺失
        ttk.Checkbutton(self.cb_frame, text="氨基酸缺失",
                        variable=self.var_search_aa_loss,
                        command=self._on_combo_toggle).grid(
            row=0, column=0, sticky=tk.W)
        ttk.Label(self.cb_frame, text="K=").grid(row=0, column=1, sticky=tk.E, padx=(8, 2))
        self.cmb_aa_loss_count = ttk.Combobox(
            self.cb_frame, textvariable=self.var_aa_loss_count,
            values=tuple(str(i) for i in range(1, 11)),  # K 缺失 1..10
            state="readonly", width=3, font=_FONT)
        self.cmb_aa_loss_count.grid(row=0, column=2, sticky=tk.W)

        # 行 1: 氨基酸插入
        ttk.Checkbutton(self.cb_frame, text="氨基酸插入",
                        variable=self.var_search_aa_insertion,
                        command=self._on_combo_toggle).grid(
            row=1, column=0, sticky=tk.W)
        ttk.Label(self.cb_frame, text="I=").grid(row=1, column=1, sticky=tk.E, padx=(8, 2))
        self.cmb_aa_insertion_count = ttk.Combobox(
            self.cb_frame, textvariable=self.var_aa_insertion_count,
            values=tuple(str(i) for i in range(1, 6)),  # I 插入 1..5
            state="readonly", width=3, font=_FONT)
        self.cmb_aa_insertion_count.grid(row=1, column=2, sticky=tk.W)

        # 行 2: 副产物叠加 (v4.9: inline 全部 43 条修饰, 涵盖 Ac/Boc/Fmoc/piperidine/氧化/盐加合物/二硫键/...; 与 Unimod 独立且去重)
        ttk.Checkbutton(self.cb_frame, text="副产物叠加",
                        variable=self.var_search_byproduct,
                        command=self._on_combo_toggle).grid(
            row=2, column=0, sticky=tk.W)
        ttk.Label(self.cb_frame, text="M=").grid(row=2, column=1, sticky=tk.E, padx=(8, 2))
        self.cmb_byproduct_max_count = ttk.Combobox(
            self.cb_frame, textvariable=self.var_byproduct_max_count,
            values=tuple(str(i) for i in range(1, 6)),  # M 叠加 1..5
            state="readonly", width=3, font=_FONT)
        self.cmb_byproduct_max_count.grid(row=2, column=2, sticky=tk.W)

        # 行 3: 候选数估算 Label (实时刷新)
        self._var_estimate = tk.StringVar(value="候选数估算: —")
        self.lbl_estimate = ttk.Label(self.cb_frame, textvariable=self._var_estimate,
                                      font=_FONT, foreground="#444")
        self.lbl_estimate.grid(row=3, column=0, columnspan=3, sticky=tk.W, pady=(2, 0))

        # 监听: 任一参数变 → 重新估算 + 更新 Combobox 启用状态
        self.var_search_aa_loss.trace_add("write", lambda *_: self._on_combo_toggle())
        self.var_search_aa_insertion.trace_add("write", lambda *_: self._on_combo_toggle())
        self.var_search_byproduct.trace_add("write", lambda *_: self._on_combo_toggle())
        self.var_aa_loss_count.trace_add("write", lambda *_: self._update_candidate_estimate())
        self.var_aa_insertion_count.trace_add("write", lambda *_: self._update_candidate_estimate())
        self.var_byproduct_max_count.trace_add("write", lambda *_: self._update_candidate_estimate())

        # v4.9 兼容: 保留 v4.8 旧 var_search_multi_loss 别名指向新变量 (供旧测试和报告引用)
        self.var_search_multi_loss = self.var_search_aa_loss
        self.var_search_single_aa_mod = self.var_search_byproduct  # v4.8 → v4.9
        self.var_loss_mode = self.var_aa_loss_mode
        self.var_loss_count = self.var_aa_loss_count
        self.var_mod_count = self.var_byproduct_max_count

        # Unimod 扩展数据库 (独立 LabelFrame, 与「组合搜索」视觉分离)
        # v4.9: 同时勾「副产物叠加」时, Unimod 自动跳过 mass 与 inline 重复的条目 (不重复计算)
        unimod_frame = ttk.LabelFrame(frame, text="扩展数据库 (可选)", padding=(8, 4))
        unimod_frame.grid(row=12, column=0, sticky=tk.EW, pady=(8, 8))
        unimod_frame.columnconfigure(0, weight=1)
        self.var_unimod = tk.BooleanVar(value=False)
        ttk.Checkbutton(unimod_frame,
                        text="启用 Unimod 全量修饰库",
                        variable=self.var_unimod).grid(row=0, column=0, sticky=tk.W)

        # 按钮区
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=13, column=0, sticky=tk.EW, pady=(4, 0))
        btn_frame.columnconfigure(0, weight=1)

        ttk.Button(btn_frame, text="解  析", command=self._on_analyze).grid(
            row=0, column=0, sticky=tk.EW, pady=(0, 4))
        ttk.Label(btn_frame, text="(只改 m/z+电荷 = 下一个杂质)", font=(_FONT_FAMILY, 8),
                  foreground="#888").grid(row=1, column=0, sticky=tk.W, pady=(0, 8))

        export_frame = ttk.Frame(btn_frame)
        export_frame.grid(row=2, column=0, sticky=tk.EW)
        export_frame.columnconfigure(0, weight=1)
        export_frame.columnconfigure(1, weight=1)
        ttk.Button(export_frame, text="导出 CSV",
                   command=lambda: self._on_export("csv")).grid(row=0, column=0, sticky=tk.EW, padx=(0, 2))
        ttk.Button(export_frame, text="导出 JSON",
                   command=lambda: self._on_export("json")).grid(row=0, column=1, sticky=tk.EW, padx=(2, 0))

        frame.columnconfigure(0, weight=1)

    def _build_result_panel(self, parent: ttk.Panedwindow) -> None:
        """右侧结果区: 筛选栏 + Treeview."""
        frame = ttk.Frame(parent, padding=(8, 8, 0, 8))
        parent.add(frame, weight=1)

        ttk.Label(frame, text="结果 (点击列标题排序, 右键复制, Ctrl+C 快捷键):").grid(
            row=0, column=0, sticky=tk.W)

        # v4.5: 筛选栏
        filter_bar = ttk.Frame(frame)
        filter_bar.grid(row=1, column=0, sticky=tk.EW, pady=(4, 4))
        filter_bar.columnconfigure(1, weight=1)

        ttk.Label(filter_bar, text="过滤:").grid(row=0, column=0, padx=(0, 4))
        self.entry_filter = ttk.Entry(filter_bar, textvariable=self._var_filter_text,
                                       font=_FONT)
        self.entry_filter.grid(row=0, column=1, sticky=tk.EW, padx=(0, 8))

        ttk.Label(filter_bar, text="类别:").grid(row=0, column=2, padx=(0, 4))
        self.cmb_filter_cat = ttk.Combobox(filter_bar, textvariable=self._var_filter_cat,
                                           values=("全部",), state="readonly",
                                           font=_FONT, width=12)
        self.cmb_filter_cat.grid(row=0, column=3, padx=(0, 8))

        self.chk_filter_matched = ttk.Checkbutton(filter_bar, text="只看匹配",
                                                  variable=self._var_filter_matched)
        self.chk_filter_matched.grid(row=0, column=4, padx=(0, 8))

        ttk.Button(filter_bar, text="清空", command=self._clear_filter,
                   width=6).grid(row=0, column=5)

        # Treeview
        cols = tuple(c[0] for c in _TREE_COLS)
        self.tree = ttk.Treeview(frame, columns=cols, show="headings", height=18,
                                selectmode="extended")
        for cid, label, width, anchor in _TREE_COLS:
            self.tree.heading(cid, text=label,
                              command=lambda c=cid: self._sort_by(c))
            self.tree.column(cid, width=width * 8, anchor=anchor, stretch=True)

        # 行高亮
        self.tree.tag_configure("matched", background="#e6ffe6")
        self.tree.tag_configure("unmatched", background="#ffffff")

        # 垂直滚动条
        vsb = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)

        self.tree.grid(row=2, column=0, sticky="nsew")
        vsb.grid(row=2, column=1, sticky="ns")

        # 右键菜单
        self.context_menu = tk.Menu(self, tearoff=False)
        self.context_menu.add_command(label="复制选中行", command=self._copy_selection)
        self.context_menu.add_command(label="复制全部行", command=self._copy_all)
        self.context_menu.add_separator()
        self.context_menu.add_command(label="全选", command=self._select_all)
        self.tree.bind("<Button-3>", self._show_context_menu)

        # 筛选触发
        self._var_filter_text.trace_add("write", lambda *_: self._apply_filter())
        self._var_filter_cat.trace_add("write", lambda *_: self._apply_filter())
        self._var_filter_matched.trace_add("write", lambda *_: self._apply_filter())

        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(2, weight=1)

    # ============================================================
    # 快捷键绑定
    # ============================================================

    def _bind_keys(self) -> None:
        """全局快捷键.

        注意: Ctrl+C / Ctrl+A 只在 Treeview 获得焦点时绑定, 避免拦截
        Entry 里正常的复制 / 全选文本操作.
        """
        # Treeview 局部绑定 (焦点在表格时生效)
        for seq, fn in [
            ("<Control-c>", self._copy_selection),
            ("<Control-C>", self._copy_selection),
            ("<Control-Shift-c>", self._copy_all),
            ("<Control-Shift-C>", self._copy_all),
            ("<Control-a>", self._select_all),
            ("<Control-A>", self._select_all),
        ]:
            self.tree.bind(seq, lambda _e=None, f=fn: f())

        # 全局绑定 (菜单操作类, 不与文本编辑冲突)
        for seq, fn in [
            ("<Control-e>", lambda e: self._on_export("csv")),
            ("<Control-E>", lambda e: self._on_export("csv")),
            ("<Control-Shift-E>", lambda e: self._on_export_current("csv")),
            ("<Control-Shift-J>", lambda e: self._on_export_current("json")),
            ("<Control-i>", lambda e: self._on_import_csv()),
            ("<Control-I>", lambda e: self._on_import_csv()),
            ("<Control-l>", lambda e: self._on_clear_history()),
            ("<Control-L>", lambda e: self._on_clear_history()),
        ]:
            self.bind_all(seq, lambda _e=None, f=fn: f())

    def _show_context_menu(self, event) -> None:
        """右键弹出菜单."""
        iid = self.tree.identify_row(event.y)
        if iid and iid not in self.tree.selection():
            self.tree.selection_set(iid)
        self.context_menu.tk_popup(event.x_root, event.y_root)

    # ============================================================
    # 复制 / 全选
    # ============================================================

    def _copy_selection(self) -> None:
        """复制 Treeview 当前选中行为 TSV 到剪贴板."""
        selection = self.tree.selection()
        if not selection:
            self._set_status("未选中任何行", error=True)
            return
        tsv = self._build_tsv(selection)
        self._to_clipboard(tsv)
        self._set_status(f"已复制 {len(selection)} 行到剪贴板 (TSV)")

    def _copy_all(self) -> None:
        """复制 Treeview 全部行为 TSV 到剪贴板."""
        all_iids = self.tree.get_children()
        if not all_iids:
            self._set_status("表格为空, 无可复制", error=True)
            return
        tsv = self._build_tsv(all_iids)
        self._to_clipboard(tsv)
        self._set_status(f"已复制全部 {len(all_iids)} 行到剪贴板 (TSV)")

    def _select_all(self) -> None:
        """全选 Treeview 所有行."""
        all_iids = self.tree.get_children()
        if all_iids:
            self.tree.selection_set(all_iids)
        self._set_status(f"已选中 {len(all_iids)} 行")

    def _build_tsv(self, iids: Tuple[str, ...]) -> str:
        """把 iid 列表转为 TSV 字符串 (含表头)."""
        lines = ["\t".join(_TSV_HEADERS)]
        for iid in iids:
            vals = self.tree.item(iid)["values"]
            lines.append("\t".join(str(v) for v in vals))
        return "\n".join(lines) + "\n"

    def _to_clipboard(self, text: str) -> None:
        """写到系统剪贴板."""
        self.clipboard_clear()
        self.clipboard_append(text)
        self.update()

    # ============================================================
    # 筛选
    # ============================================================

    def _clear_filter(self) -> None:
        """一键清空筛选."""
        self._var_filter_text.set("")
        self._var_filter_cat.set("全部")
        self._var_filter_matched.set(False)
        # trace_add 会触发 _apply_filter, 这里显式再调一次保险
        self._apply_filter()

    def _apply_filter(self) -> None:
        """按当前筛选条件刷新 _filtered_rows + Treeview."""
        rows = self._all_rows
        kw = self._var_filter_text.get().strip().lower()
        if kw:
            rows = [r for r in rows
                    if kw in r["name"].lower() or kw in r["description"].lower()]
        cat = self._var_filter_cat.get()
        if cat and cat != "全部":
            rows = [r for r in rows if r["category"] == cat]
        if self._var_filter_matched.get():
            rows = [r for r in rows if r["matched"]]
        # BUG #55: 保留当前列排序 — 筛选不应覆盖列头点击的顺序
        sorted_col, reverse = self._current_sort()
        if sorted_col is not None:
            rows = sorted(rows, key=_sort_key(sorted_col), reverse=reverse)
        self._filtered_rows = rows
        self._refill_treeview()
        self._update_filter_status()

    def _current_sort(self) -> Tuple[Optional[str], bool]:
        """返回 (当前排序列, 是否降序). 多个列被排过时取最后点击的."""
        for col in reversed(list(self._sort_state.keys())):
            if self._sort_state[col] == "desc":
                return col, True
            if self._sort_state[col] == "asc":
                return col, False
        return None, False

    def _update_filter_categories(self) -> None:
        """按当前 _all_rows 的类别刷新类别下拉."""
        cats = ["全部"] + sorted({r["category"] for r in self._all_rows})
        current = self._var_filter_cat.get()
        self.cmb_filter_cat.configure(values=cats)
        # 保留当前选择 (如果还存在), 否则回 "全部"
        if current not in cats:
            self._var_filter_cat.set("全部")

    def _update_filter_status(self) -> None:
        """筛选后状态栏显示 '显示 N / 总 M 条' 或 '全部 N 条'."""
        shown = len(self._filtered_rows)
        total = len(self._all_rows)
        if total == 0:
            return  # 不动状态栏 (留给其他消息)
        active = (self._var_filter_text.get().strip()
                  or self._var_filter_cat.get() != "全部"
                  or self._var_filter_matched.get())
        if active:
            self._set_status(f"过滤生效: 显示 {shown} / 总 {total} 条")
        else:
            # 过滤被清空: 显式更新, 避免残留 "过滤生效" 字样
            self._set_status(f"显示全部 {total} 条")

    # ============================================================
    # 关于对话框
    # ============================================================

    def _show_yang_index(self) -> None:
        """打开 Yang 2016 杂质索引 (PDF 之外的 MD 速查版)."""
        import subprocess
        # 三级回退定位 docs/references/Yang2016_AppI_impurity_index.md
        here = Path(__file__).resolve().parent
        candidates = [
            Path(sys.executable).parent / "docs" / "references" / "Yang2016_AppI_impurity_index.md",
            Path(getattr(sys, "_MEIPASS", "")) / "docs" / "references" / "Yang2016_AppI_impurity_index.md",
            here.parent.parent / "docs" / "references" / "Yang2016_AppI_impurity_index.md",
        ]
        target = None
        for c in candidates:
            try:
                if c.is_file():
                    target = c
                    break
            except OSError:
                continue
        if target is None:
            messagebox.showerror(
                "未找到索引文件",
                "找不到 Yang 2016 杂质索引.\n\n"
                "期望位置:\n  " + "\n  ".join(str(c) for c in candidates) +
                "\n\n请确认 docs/references/Yang2016_AppI_impurity_index.md 存在, "
                "或重新 git pull 拉取仓库.",
            )
            return
        try:
            if sys.platform == "win32":
                os.startfile(str(target))  # noqa: S606  (Windows 内置)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
        except OSError as e:
            messagebox.showerror("打开失败", f"无法打开索引文件:\n{target}\n\n{e}")

    def _show_about(self) -> None:
        """弹关于窗口."""
        win = tk.Toplevel(self)
        win.title("关于 TOF-Impurity")
        win.geometry("560x540")
        win.transient(self)
        win.resizable(False, False)

        from .residues import AA_1TO3, AMINO_ACID_RESIDUE, NONSTD_RESIDUE
        from .modifications import ALL_MODIFICATIONS
        n_std = len(AMINO_ACID_RESIDUE)
        n_non = len(NONSTD_RESIDUE)
        n_1letter = len(AA_1TO3)
        n_mods = len(ALL_MODIFICATIONS)

        info = (
            f"TOF-Impurity v6.0\n"
            f"多肽质谱杂质解析工具\n"
            f"\n"
            f"作者:      Liqiang\n"
            f"更新日期:  {datetime.now().strftime('%Y-%m-%d')}\n"
            f"Python:    {sys.version.split()[0]}\n"
            f"Tk:        {self.tk.call('info', 'patchlevel')}\n"
            f"数据源:    20 标准 + {n_non} 非标 AA, "
            f"{n_1letter} 个 1-letter 码, {n_mods} 个修饰\n"
            f"\n"
            f"v6.0 bug 修复:\n"
            f"  • SPPS 保护基可清空 (写 Free 哨兵, 自动保护基不再覆盖)\n"
            f"  • 填回杂质解析页保留侧链残基, 只剥保护基\n"
            f"  • 文本改动后先重算, 保护基不再写到错残基\n"
            f"  • 侧链已被占用时不再提供保护基候选\n"
            f"  • 批量导入参数对话框按钮不再被裁\n"
            f"  • 测试入口 import 失败计为错误, Skip 单独计数\n"
            f"\n"
            f"v5.4 SPPS 页增强:\n"
            f"  • 三种质量列: 裸肽 / 带Fmoc / 带Fmoc+侧链保护基\n"
            f"  • 表格「保护基」列可双击下拉改 (常用 + 自定义输入), 优先于序列手写\n"
            f"  • 下拉改动实时同步回序列框\n"
            f"  • 双击表格 / 「填入杂质解析」: 把该 cycle 截短序列送进杂质解析页\n"
            f"\n"
            f"v5.3 新增 SPPS 逐 cycle 精确分子量:\n"
            f"  • 新页签「SPPS 逐 cycle」: 按合成顺序 (C→N) 逐 cycle 算精确分子量\n"
            f"  • 两种形式: 裸肽 (脱保护截短肽) / 中间体 (含 Fmoc + 侧链保护基)\n"
            f"  • 侧链保护基默认按 SPPS 惯例自动套, 序列里手写的优先\n"
            f"  • 结果可导出 CSV (含 m/z 与 Δ)\n"
            f"\n"
            f"v5.2 杂质库扩充 + 参考资料:\n"
            f"  • 63 → 69 修饰 (+6): 二甲胺 / Arg→Orn / Cys β-elim / Tyr(Me) / Bn / TFA 共价\n"
            f"  • ATOMIC 扩 F 元素 (TFA covalent modification +CF3CO)\n"
            f"  • 帮助菜单加 '杂质索引 (Yang 2016)' — 打开 docs/references/ 内 MD 速查\n"
            f"\n"
            f"v5.1.1 窗口 + 标签优化:\n"
            f"  • 默认窗口 1280x900 → 1280x720 (适配 1366x768 等小屏)\n"
            f"  • minsize 1000x600 → 1000x540\n"
            f"  • 标签缺N/插N/叠M → K/I/M (3字母全不同, 避免共享 N 字符误读)\n"
            f"\n"
            f"v5.1 杂质库扩充:\n"
            f"  • 43 → 63 修饰 (+20): 缩合剂封端 / 二硫键副产物 / 氧化扩展 / 磷酸 / 糖化 / 烷化\n"
            f"  • ATOMIC 扩 P/Cl/Br 三元素 (Phosphorylation / Tyr-Cl / Tyr-Br)\n"
            f"  • GUI 标签去括号 (氨基酸缺失 / 副产物叠加 / 修饰库)\n"
            f"\n"
            f"v5.0 代码重构:\n"
            f"  • _emit_match helper: 13 处 MatchCandidate 重复构造统一\n"
            f"  • _clamp_int / _ensure_mode helper: v4.8/v4.9 两份 clamp 合一\n"
            f"  • 默认窗口 1100x800 → 1280x900 (Δm/偏差 不再被截断)\n"
            f"\n"
            f"v5.0 打包瘦身:\n"
            f"  • 数据白名单: 砍 unimod.xml (2.4M) + *.json (28K)\n"
            f"  • 二进制精简: 砍 libcrypto/libssl/_ssl (~5.2M)\n"
            f"  • 打包体积 32M → 22-25M\n"
            f"\n"
            f"v4.9 改进:\n"
            f"  • 组合搜索 7-checkbox → 3-checkbox + 3-Combobox (化学意义重组)\n"
            f"  • 修布局 bug: cb_frame 与 sub_multi_loss 不再同 row=11 重叠\n"
            f"  • K 范围扩大: 缺失 1..10 (原 1..6), 插入/副产物 1..5\n"
            f"\n"
            f"v4.9 新功能:\n"
            f"  • Piperidine amide (Asp/Glu): Fmoc 脱保护副反应, +67.08 Da\n"
            f"  • 多 AA 正向插入候选 (_gen_combo_insertion)\n"
            f"\n"
            f"v4.8 改进:\n"
            f"  • 组合搜索改为 7 个独立 Checkbutton (替代 5 档 Combobox)\n"
            f"  • 主窗口 1100x680 → 1100x800, 适配新控件\n"
            f"  • 列表去掉名称列 (描述+类别已含该信息)\n"
            f"\n"
            f"v4.8 新功能:\n"
            f"  • combo_mode='multi_loss': 多 AA 缺失 (截断/任意子集) + 多修饰组合\n"
            f"  • 输入区 4 个新控件 (缺失模式/AA 数/修饰数/候选数估算)\n"
            f"  • 标题栏下加单同位素峰提示条\n"
            f"\n"
            f"v4.6 新功能:\n"
            f"  • 10 个新 AA: Hyp/Cit/Hyl/Nle/Nva/Sar/Bla/Dab/Dap/Phg\n"
            f"  • 4 个新修饰: Allyl/Propyl/Fmoc fluorene/CO2\n"
            f"  • 修正: Alloc residue 56.0262 → 84.0211\n"
            f"\n"
            f"v4.5 新功能:\n"
            f"  • 搜索/筛选 (Treeview 顶部过滤栏)\n"
            f"  • 选择性导出 (弹窗勾选要导出的解析)\n"
            f"  • CSV 批量导入 (Ctrl+I)\n"
            f"  • Ctrl+C/A 只在 Treeview 生效 (修 BUG #11)\n"
            f"\n"
            f"快捷键:\n"
            f"  Ctrl+C         复制选中行 (TSV)\n"
            f"  Ctrl+Shift+C   复制全部行 (TSV)\n"
            f"  Ctrl+A         全选\n"
            f"  Ctrl+I         导入 CSV (批量解析)\n"
            f"  Ctrl+E         导出合并 CSV (弹窗勾选)\n"
            f"  Ctrl+Shift+E   导出当前结果 CSV (快捷)\n"
            f"  Ctrl+Shift+J   导出当前结果 JSON (快捷)\n"
            f"  Ctrl+L         清空历史\n"
            f"  右键           弹出复制菜单\n"
            f"\n"
            f"输入合法 1-letter / 3-letter / 分子量 / 复杂序列.\n"
            f"\n"
            f"AI 辅助: Claude Code (Anthropic 编码 agent) + MiniMax-M3 (基础模型)\n"
            f"自审流程沉淀于 docs/CODE_REVIEW_CHECKLIST.md.\n"
        )
        txt = tk.Text(win, wrap=tk.WORD, font=_FONT,
                      bg="#fafafa", relief=tk.FLAT, padx=16, pady=16)
        txt.insert("1.0", info)
        txt.configure(state="disabled")
        txt.pack(fill=tk.BOTH, expand=True)

        ttk.Button(win, text="关闭", command=win.destroy).pack(pady=(0, 12))

        self.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() - 560) // 2
        y = self.winfo_y() + (self.winfo_height() - 540) // 2  # v6.0: 与 geometry 高度一致
        win.geometry(f"+{x}+{y}")

    # ============================================================
    # 事件处理: 解析 / 导出 / 清空
    # ============================================================

    def _on_analyze(self) -> None:
        """点 "解析" 按钮: 智能识别是「全新解析」还是「下一个杂质」."""
        if self._busy:   # BUG #50: 慢解析 (Unimod 0.5s+) 期间重复点击会塞两条到 history
            self._set_status("上一次解析未结束, 忽略本次点击。", error=True)
            return
        self._busy = True
        try:
            self._on_analyze_inner()
        finally:
            self._busy = False

    def _on_analyze_inner(self) -> None:
        """_on_analyze 的实际逻辑, 被 _busy 守护."""
        parsed = self._read_inputs(require_all=True)
        if parsed is None:
            return
        theo, mz, charge, tol, ppm, seq = parsed
        unimod = bool(self.var_unimod.get())
        # v4.9: 3 个组合搜索 flag + 3 个 int 参数
        combo = (
            bool(self.var_search_aa_loss.get()),
            bool(self.var_search_aa_insertion.get()),
            bool(self.var_search_byproduct.get()),
        )
        aa_loss_count = self._safe_int(self.var_aa_loss_count, 1)
        aa_loss_mode = self.var_aa_loss_mode.get()
        aa_insertion_count = self._safe_int(self.var_aa_insertion_count, 1)
        byproduct_max_count = self._safe_int(self.var_byproduct_max_count, 1)

        if (self.state.theoretical_mass is not None
                and abs(theo - self.state.theoretical_mass) < 1e-6
                and seq == self.state.sequence
                and abs(tol - self.state.tolerance_da) < 1e-9
                and ppm == self.state.tolerance_ppm
                and combo == self.state.combo_flags
                and unimod == self.state.use_unimod
                and self.state.aa_loss_count == aa_loss_count
                and self.state.aa_loss_mode == aa_loss_mode
                and self.state.aa_insertion_count == aa_insertion_count
                and self.state.byproduct_max_count == byproduct_max_count):
            self._run_and_display(
                self.state.theoretical_mass, mz, charge,
                self.state.tolerance_da, self.state.tolerance_ppm,
                self.state.sequence, self.state.use_unimod,
                self.state.combo_flags,
                self.state.aa_loss_count, self.state.aa_loss_mode,
                self.state.aa_insertion_count, self.state.byproduct_max_count)
            return

        self._run_and_display(theo, mz, charge, tol, ppm, seq, unimod, combo,
                              aa_loss_count, aa_loss_mode,
                              aa_insertion_count, byproduct_max_count)

    def _on_export(self, fmt: str) -> None:
        """导出合并 CSV / JSON. 单结果时跳过弹窗直接导; 多结果时弹选择窗."""
        if not self.results:
            messagebox.showwarning(
                "暂无结果", "请先点「解析」跑一次分析, 再导出。")
            return
        if len(self.results) == 1:
            self._do_export_single(fmt, self.results[0], self.timestamps[0])
            return
        # 多结果: 弹选择窗
        selected = self._show_export_dialog(fmt)
        if selected is None:
            return  # 取消
        default_name = f"impurity_session_{time.strftime('%Y%m%d_%H%M%S')}.{fmt}"
        path = filedialog.asksaveasfilename(
            title=f"导出合并 {fmt.upper()} (选 {len(selected)} / {len(self.results)} 次)",
            defaultextension=f".{fmt}",
            initialfile=default_name,
            filetypes=([(f"{fmt.upper()} 文件", f"*.{fmt}"), ("所有文件", "*.*")]),
        )
        if not path:
            return
        try:
            if fmt == "csv":
                export_to_csv_multi(self.results, path, self.timestamps,
                                    selected_indices=selected)
            else:
                export_to_json_multi(self.results, path, self.timestamps,
                                     selected_indices=selected)
        except Exception as e:
            messagebox.showerror(f"导出 {fmt.upper()} 失败",
                                 f"{type(e).__name__}: {e}")
            return
        messagebox.showinfo(
            "导出成功",
            f"已导出 {len(selected)} 次解析到:\n{path}")
        self._set_status(f"已导出合并 {fmt.upper()} ({len(selected)} 次): {path}")

    def _on_export_current(self, fmt: str) -> None:
        """导出当前 (最后一次) 解析结果, 不弹窗."""
        if not self.results:
            messagebox.showwarning("暂无结果", "请先点「解析」。")
            return
        self._do_export_single(fmt, self.results[-1], self.timestamps[-1])

    def _do_export_single(self, fmt: str, result: AnalysisResult, ts: str) -> None:
        """导出一条解析结果. 单结果用单结果函数 (文件头不带 "合并 (1 次)")."""
        default_name = f"impurity_{time.strftime('%Y%m%d_%H%M%S')}.{fmt}"
        path = filedialog.asksaveasfilename(
            title=f"导出当前结果 {fmt.upper()}",
            defaultextension=f".{fmt}",
            initialfile=default_name,
            filetypes=([(f"{fmt.upper()} 文件", f"*.{fmt}"), ("所有文件", "*.*")]),
        )
        if not path:
            return
        try:
            if fmt == "csv":
                export_to_csv(result, path)
            else:
                export_to_json(result, path)
        except Exception as e:
            messagebox.showerror(f"导出 {fmt.upper()} 失败",
                                 f"{type(e).__name__}: {e}")
            return
        messagebox.showinfo("导出成功", f"已导出到:\n{path}")
        self._set_status(f"已导出当前结果 {fmt.upper()}: {path}")

    def _on_clear_history(self) -> None:
        """清空累积历史."""
        if not self.results:
            return
        if not messagebox.askyesno(
                "清空历史",
                f"确定清空全部 {len(self.results)} 次解析?\n"
                "(当前显示也会清空, 已导出文件不受影响)"):
            return
        self.results.clear()
        self.timestamps.clear()
        self.tree.delete(*self.tree.get_children())
        self._all_rows.clear()
        self._filtered_rows.clear()
        self._sort_state.clear()  # BUG #55: 清空历史也应清排序, 否则下次解析仍按旧列排
        # 重置筛选条件, 避免下次解析仍被旧 filter 干扰
        self._clear_filter()
        self._set_status("已清空历史解析")

    def _on_import_csv(self) -> None:
        """CSV 批量导入: 文件 → 参数 → 批量跑 → 显示最后结果."""
        path = filedialog.askopenfilename(
            title="选择 CSV 文件",
            filetypes=[("CSV 文件", "*.csv"), ("所有文件", "*.*")],
        )
        if not path:
            return
        # 读 + 弹参数
        try:
            rows = parse_csv(path)
        except Exception as e:
            messagebox.showerror("CSV 读取失败",
                                 f"{type(e).__name__}: {e}")
            return
        if not rows:
            messagebox.showwarning("空文件", "CSV 中没有数据行。")
            return

        params = self._show_import_params()
        if params is None:
            return
        defaults = {
            "tolerance_da": params["tolerance_da"],
            "tolerance_ppm": params["tolerance_ppm"],
            "search_single_aa_mod": params["search_flags"][0],
            "search_peptide_mod": params["search_flags"][1],
            "search_multi_mod_k2": params["search_flags"][2],
            "search_two_aa": params["search_flags"][3],
            "search_multi_mod_k3": params["search_flags"][4],
            "search_peptide_two_mods": params["search_flags"][5],
            "search_multi_loss": params["search_flags"][6],
            "use_unimod": params["use_unimod"],
        }

        # 跑批 (GUI 不阻塞, 此处 < 5s 可接受, 大量数据后续可加进度条)
        try:
            results, failures = batch_analyze(rows, defaults=defaults)
        except Exception as e:
            messagebox.showerror("批量解析失败",
                                 f"{type(e).__name__}: {e}")
            return

        # 累积
        now = self._now_str()
        for r in results:
            self.results.append(r)
            self.timestamps.append(now)
        # 显示最后一个 (有成功才刷新表格)
        if results:
            self._fill_treeview(results[-1])
            # 同步 state 以便下次 "下一个杂质"
            self._sync_state_from_last()
        # 汇总
        n_ok = len(results)
        n_fail = len(failures)
        summary = f"导入完成: 成功 {n_ok} 行 / 失败 {n_fail} 行"
        self._set_status(f"{summary} | 历史: {len(self.results)} 次解析")
        if n_fail == 0:
            messagebox.showinfo("导入完成", summary)
        else:
            detail = "\n".join(f"行 {idx + 2}: {msg}" for idx, msg in failures[:20])
            if len(failures) > 20:
                detail += f"\n... 还有 {len(failures) - 20} 行失败"
            self._show_failure_dialog(summary, detail)
            # 全部失败时, 提醒表格里仍是旧结果
            if n_ok == 0:
                self._set_status(f"{summary} | 表格保留上次结果 (本次全部失败)")

    def _show_failure_dialog(self, summary: str, detail: str) -> None:
        """显示失败详情 (Toplevel + Text, 用户可滚动)."""
        win = tk.Toplevel(self)
        win.title("导入结果")
        win.geometry("640x360")
        win.transient(self)
        from tkinter import scrolledtext
        st = scrolledtext.ScrolledText(win, wrap=tk.WORD, font=_FONT,
                                        bg="#fff5f5")
        st.insert("1.0", f"{summary}\n\n失败详情:\n{detail}")
        st.configure(state="disabled")
        st.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        ttk.Button(win, text="关闭", command=win.destroy).pack(pady=(0, 8))

    def _show_import_params(self) -> Optional[dict]:
        """弹导入参数对话框. 返回 dict 或 None (取消)."""
        win = tk.Toplevel(self)
        win.title("批量导入参数")
        # v6.0 BUG #68: 固定 360x260 小于内容请求高度 (~355), 底部
        # 「取消 / 开始导入」按钮被裁到屏幕外 → 改成按内容请求尺寸.
        win.transient(self)
        win.resizable(False, False)
        win.grab_set()  # 模态

        result: List[dict] = []  # 用 list 包住, 闭包修改

        def on_ok():
            try:
                tol = float(var_tol.get())
                if tol <= 0:
                    raise ValueError("容差必须 > 0")
            except ValueError as e:
                messagebox.showerror("参数错误", f"容差: {e}", parent=win)
                return
            ppm_raw = var_ppm.get().strip()
            if ppm_raw:
                try:
                    ppm = float(ppm_raw)
                except ValueError:
                    messagebox.showerror("参数错误",
                                         f"容差 (ppm) 不是数字: {ppm_raw!r}", parent=win)
                    return
                if ppm < 0:  # BUG #52: 之前不校验, 负 ppm 让批量跑完才报错
                    messagebox.showerror("参数错误",
                                         "容差 (ppm) 必须 ≥ 0 (0 = 未设)", parent=win)
                    return
            else:
                ppm = None
            combo = (bool(var_single_aa_mod.get()),
                     bool(var_peptide_mod.get()),
                     bool(var_multi_mod_k2.get()),
                     bool(var_two_aa.get()),
                     bool(var_multi_mod_k3.get()),
                     bool(var_peptide_two_mods.get()),
                     bool(var_multi_loss.get()))
            if not any(combo):
                messagebox.showerror("参数错误",
                                     "至少勾选 1 个组合搜索项 (默认勾 1AA + 1 修饰)",
                                     parent=win)
                return
            result.append({
                "tolerance_da": tol,
                "tolerance_ppm": ppm,
                "search_flags": combo,
                "use_unimod": bool(var_unimod.get()),
            })
            win.destroy()

        def on_cancel():
            win.destroy()

        frm = ttk.Frame(win, padding=12)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(frm, text="容差 (Da):").grid(row=0, column=0, sticky=tk.W, pady=4)
        var_tol = tk.StringVar(value="0.0500")
        ttk.Entry(frm, textvariable=var_tol, font=_FONT, width=18).grid(row=0, column=1, pady=4)

        ttk.Label(frm, text="容差 (ppm, 可选):").grid(row=1, column=0, sticky=tk.W, pady=4)
        var_ppm = tk.StringVar(value="")
        ttk.Entry(frm, textvariable=var_ppm, font=_FONT, width=18).grid(row=1, column=1, pady=4)

        ttk.Label(frm, text="组合搜索 (勾选启用):").grid(
            row=2, column=0, sticky=tk.NW, pady=4)
        var_single_aa_mod = tk.BooleanVar(value=True)
        var_peptide_mod = tk.BooleanVar(value=False)
        var_multi_mod_k2 = tk.BooleanVar(value=False)
        var_two_aa = tk.BooleanVar(value=False)
        var_multi_mod_k3 = tk.BooleanVar(value=False)
        var_peptide_two_mods = tk.BooleanVar(value=False)
        var_multi_loss = tk.BooleanVar(value=False)
        cb_frm = ttk.Frame(frm)
        cb_frm.grid(row=2, column=1, sticky=tk.W, pady=4)
        ttk.Checkbutton(cb_frm, text="1AA + 1 修饰",
                        variable=var_single_aa_mod).grid(row=0, column=0, sticky=tk.W)
        ttk.Checkbutton(cb_frm, text="多肽段",
                        variable=var_peptide_mod).grid(row=1, column=0, sticky=tk.W)
        ttk.Checkbutton(cb_frm, text="K=2 修饰",
                        variable=var_multi_mod_k2).grid(row=2, column=0, sticky=tk.W)
        ttk.Checkbutton(cb_frm, text="双 AA",
                        variable=var_two_aa).grid(row=3, column=0, sticky=tk.W)
        ttk.Checkbutton(cb_frm, text="K=3 修饰",
                        variable=var_multi_mod_k3).grid(row=4, column=0, sticky=tk.W)
        ttk.Checkbutton(cb_frm, text="双肽+双修饰",
                        variable=var_peptide_two_mods).grid(row=5, column=0, sticky=tk.W)
        ttk.Checkbutton(cb_frm, text="多 AA 缺失",
                        variable=var_multi_loss).grid(row=6, column=0, sticky=tk.W)

        var_unimod = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="启用 Unimod",
                        variable=var_unimod).grid(row=3, column=0, columnspan=2, pady=8, sticky=tk.W)

        btn_frm = ttk.Frame(frm)
        btn_frm.grid(row=4, column=0, columnspan=2, pady=(12, 0), sticky=tk.EW)
        btn_frm.columnconfigure(0, weight=1)
        btn_frm.columnconfigure(1, weight=1)
        ttk.Button(btn_frm, text="取消", command=on_cancel).grid(row=0, column=0, padx=(0, 4), sticky=tk.EW)
        ttk.Button(btn_frm, text="开始导入", command=on_ok).grid(row=0, column=1, padx=(4, 0), sticky=tk.EW)

        # 尺寸 = 内容请求尺寸 (宽至少 360), 再相对主窗口居中
        self.update_idletasks()
        w = max(360, win.winfo_reqwidth())
        h = win.winfo_reqheight()
        x = self.winfo_x() + (self.winfo_width() - w) // 2
        y = self.winfo_y() + (self.winfo_height() - h) // 2
        win.geometry(f"{w}x{h}+{x}+{y}")

        win.wait_window()
        return result[0] if result else None

    def _show_export_dialog(self, fmt: str) -> Optional[List[int]]:
        """弹导出选择窗. 返回选中索引列表 (0-based), None=取消."""
        win = tk.Toplevel(self)
        win.title(f"选择要导出的解析 ({fmt.upper()})")
        win.geometry("640x380")
        win.transient(self)
        win.grab_set()  # 模态

        ttk.Label(win, text=f"默认全选. 用复选框切换 (☐/☑):",
                  font=_FONT).pack(pady=(8, 4), padx=8, anchor=tk.W)

        # Treeview
        cols = ("sel", "idx", "time", "seq", "mz", "charge", "matched")
        tree = ttk.Treeview(win, columns=cols, show="headings", height=12,
                            selectmode="extended")
        for cid, label, width in [
            ("sel", "✓", 4), ("idx", "#", 4), ("time", "时间", 16),
            ("seq", "序列/质量", 18), ("mz", "m/z", 12),
            ("charge", "电荷", 6), ("matched", "匹配/Total", 12),
        ]:
            tree.heading(cid, text=label)
            tree.column(cid, width=width * 8, anchor=("center" if cid in ("sel", "idx", "charge") else "w"))

        # 填数据 (默认全选)
        for i, (r, ts) in enumerate(zip(self.results, self.timestamps)):
            display = (
                "☑",
                str(i + 1),
                ts,
                r.sequence or f"{r.theoretical_mass:.4f}",
                f"{r.observed_mz:.4f}",
                str(r.charge),
                f"{r.matched_count}/{len(r.candidates)}",
            )
            tree.insert("", tk.END, iid=str(i), values=display)

        tree.tag_configure("selected", background="#e6ffe6")
        tree.tag_configure("unselected", background="#ffffff")

        vsb = ttk.Scrollbar(win, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0), pady=4)
        vsb.pack(side=tk.LEFT, fill=tk.Y, pady=4)

        result: List[Optional[List[int]]] = [None]

        def toggle_sel(event):
            """只在第一列 (✓) 区域双击切换, 避免和单选行冲突."""
            iid = tree.identify_row(event.y)
            if not iid:
                return
            # 仅在 "sel" 列上响应
            col = tree.identify_column(event.x)
            if col != "#1":  # "#1" 是第一列
                return
            vals = list(tree.item(iid)["values"])
            if vals[0] == "☑":
                vals[0] = "☐"
                tree.item(iid, values=vals, tags=("unselected",))
            else:
                vals[0] = "☑"
                tree.item(iid, values=vals, tags=("selected",))

        def select_all():
            for iid in tree.get_children():
                vals = list(tree.item(iid)["values"])
                vals[0] = "☑"
                tree.item(iid, values=vals, tags=("selected",))

        def invert():
            for iid in tree.get_children():
                vals = list(tree.item(iid)["values"])
                vals[0] = "☐" if vals[0] == "☑" else "☑"
                tag = "selected" if vals[0] == "☑" else "unselected"
                tree.item(iid, values=vals, tags=(tag,))

        def on_ok():
            selected = []
            for iid in tree.get_children():
                vals = tree.item(iid)["values"]
                if vals[0] == "☑":
                    selected.append(int(iid))
            if not selected:
                messagebox.showwarning("未选择", "请至少勾选一条解析。", parent=win)
                return
            result[0] = selected
            win.destroy()

        def on_cancel():
            win.destroy()

        # 初始 tag 着色
        for iid in tree.get_children():
            tree.item(iid, tags=("selected",))

        tree.bind("<Button-1>", toggle_sel)

        # 按钮区
        btn_frm = ttk.Frame(win, padding=8)
        btn_frm.pack(side=tk.BOTTOM, fill=tk.X)
        btn_frm.columnconfigure(0, weight=1)
        btn_frm.columnconfigure(1, weight=1)
        btn_frm.columnconfigure(2, weight=1)
        btn_frm.columnconfigure(3, weight=1)
        ttk.Button(btn_frm, text="全选", command=select_all).grid(row=0, column=0, sticky=tk.EW, padx=2)
        ttk.Button(btn_frm, text="反选", command=invert).grid(row=0, column=1, sticky=tk.EW, padx=2)
        ttk.Button(btn_frm, text="取消", command=on_cancel).grid(row=0, column=2, sticky=tk.EW, padx=2)
        ttk.Button(btn_frm, text="确定", command=on_ok).grid(row=0, column=3, sticky=tk.EW, padx=2)

        self.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() - 640) // 2
        y = self.winfo_y() + (self.winfo_height() - 380) // 2
        win.geometry(f"+{x}+{y}")

        win.wait_window()
        return result[0]

    # ============================================================
    # 内部辅助
    # ============================================================

    def _read_inputs(self, require_all: bool = True
                     ) -> Optional[Tuple[float, float, int, float, Optional[float], str]]:
        """读表单输入, 校验合法性."""
        seq_raw = self.var_seq.get().strip()
        mz_raw = self.var_mz.get().strip()
        charge_raw = self.var_charge.get().strip()
        tol_raw = self.var_tol.get().strip()
        ppm_raw = self.var_ppm.get().strip()

        mz = self._parse_float(mz_raw, "实测 m/z")
        if mz is None:
            return None
        charge = self._parse_int(charge_raw, "电荷数")
        if charge is None:
            return None

        theo: Optional[float] = None
        seq = ""
        if seq_raw:
            theo, seq = self._parse_seq_or_mass(seq_raw)
            if theo is None:
                messagebox.showerror(
                    "无法识别",
                    f"输入 '{seq_raw}' 无法识别为序列或分子量。\n"
                    "接受 1-letter (如 GAG)、3-letter (如 AlaGlyAla)、纯数字分子量、\n"
                    "或带保护的复杂序列 (如 H-Tyr-Leu-OH)。")
                return None
        elif require_all:
            messagebox.showerror("缺少输入", "序列/分子量不能为空。")
            return None

        tol = self._parse_float(tol_raw, "容差 (Da)")
        if tol is None:
            return None
        if tol <= 0:
            messagebox.showerror("容差错误", "容差 (Da) 必须 > 0。")
            return None

        ppm: Optional[float] = None
        if ppm_raw:
            ppm = self._parse_float(ppm_raw, "容差 (ppm)")
            if ppm is None:
                return None

        return theo, mz, charge, tol, ppm, seq

    # ============================================================
    # v4.8: multi_loss 模式控件辅助
    # ============================================================

    def _on_multi_loss_toggle(self) -> None:
        """v4.8 API: 多 AA 缺失勾选变化. v4.9 起改为 alias 到 _on_combo_toggle (布局已常驻)."""
        self._on_combo_toggle()

    def _on_combo_toggle(self) -> None:
        """v4.9: 组合搜索任一变化 → 更新 Combobox 启用状态 + 刷新估算."""
        # 缺/插/副产物 → 对应 K/M Combobox
        loss_on = bool(self.var_search_aa_loss.get())
        ins_on = bool(self.var_search_aa_insertion.get())
        by_on = bool(self.var_search_byproduct.get())
        try:
            self.cmb_aa_loss_count.configure(state=("readonly" if loss_on else "disabled"))
        except tk.TclError:
            pass
        try:
            self.cmb_aa_insertion_count.configure(state=("readonly" if ins_on else "disabled"))
        except tk.TclError:
            pass
        try:
            self.cmb_byproduct_max_count.configure(state=("readonly" if by_on else "disabled"))
        except tk.TclError:
            pass
        self._update_candidate_estimate()

    def _safe_int(self, var: tk.StringVar, default: int) -> int:
        """把 StringVar 转 int, 失败 → default. 不抛异常 (trace 友好)."""
        try:
            return int(var.get().strip() or str(default))
        except (ValueError, TypeError):
            return default

    @staticmethod
    def _estimate_seq_len(seq: str) -> int:
        """粗估序列主链长度, 用于候选数估算. 失败 fallback 10."""
        if not seq or not seq.strip():
            return 10
        s = seq.strip()
        # 纯分子量
        try:
            float(s)
            return 10
        except ValueError:
            pass
        # 复杂序列 (含 - 或 ()
        if "-" in s or "(" in s:
            try:
                cs = parse_complex_sequence(s)
                return len(cs.main_chain) or 10
            except Exception:
                return 10
        # 1-letter
        if s and all(c in AA_1TO3 for c in s):
            return len(s)
        # 3-letter 粗除
        return max(1, len(s) // 3)

    def _update_candidate_estimate(self) -> None:
        """v4.9: 实时估算三个搜索模式的总候选数, 显示在 lbl_estimate.
        任一 checkbox off 时对应行算 0. 总和 >1 万标红.
        """
        seq = self.var_seq.get().strip()
        seq_len = self._estimate_seq_len(seq)
        try:
            total = 0
            # 氨基酸缺失 (subset mode 粗估 = C(seq_len, K))
            if bool(self.var_search_aa_loss.get()):
                k_loss = max(1, min(10, self._safe_int(self.var_aa_loss_count, 1)))
                total += math.comb(seq_len, k_loss) if seq_len >= k_loss else 0
            # 氨基酸插入
            if bool(self.var_search_aa_insertion.get()):
                k_ins = max(1, min(5, self._safe_int(self.var_aa_insertion_count, 1)))
                total += math.comb(seq_len, k_ins) if seq_len >= k_ins else 0
            # 副产物叠加 (±AA + mod + 纯多修饰 — 粗估 41 适用 mods)
            if bool(self.var_search_byproduct.get()):
                m_by = max(1, min(5, self._safe_int(self.var_byproduct_max_count, 1)))
                # 经验值: 41 是历史 ALL_MODIFICATIONS 过滤后大约适用项
                total += seq_len * 41 * m_by
            warn = total > 10000
            danger = total > 100000
            prefix = "候选数估算: ~{:,}".format(total)
            if danger:
                suffix = " ⛔ 极高负载, 可能阻塞!"
            elif warn:
                suffix = " ⚠ 高负载!"
            else:
                suffix = ""
            self._var_estimate.set(prefix + suffix)
            if danger:
                fg = "#c00"
            elif warn:
                fg = "#c80"
            else:
                fg = "#444"
            self.lbl_estimate.configure(foreground=fg)
        except (ValueError, TypeError, AttributeError):
            self._var_estimate.set("候选数估算: 输入非法")
            self.lbl_estimate.configure(foreground="#888")

    @staticmethod
    def _parse_float(raw: str, label: str) -> Optional[float]:
        try:
            return float(raw)
        except (ValueError, TypeError):
            messagebox.showerror(f"{label} 格式错误",
                                 f"'{raw}' 不是有效数字。")
            return None

    @staticmethod
    def _parse_int(raw: str, label: str) -> Optional[int]:
        try:
            return int(raw)
        except (ValueError, TypeError):
            messagebox.showerror(f"{label} 格式错误",
                                 f"'{raw}' 不是有效整数。")
            return None

    @staticmethod
    def _parse_seq_or_mass(raw: str) -> Tuple[Optional[float], str]:
        """抄 cli._input_seq_or_mass 但函数化."""
        if '-' in raw or '(' in raw:
            try:
                cs = parse_complex_sequence(raw)
                return cs.total_mass, '-'.join(cs.main_chain)
            except ValueError:
                pass
        try:
            seq, mass = sequence_mass(raw)
            if 6 <= len(seq) <= 600 and len(seq) % 3 == 0:
                return mass, seq
        except (ValueError, KeyError, IndexError):
            pass
        try:
            mass = float(raw)
            if 50.0 <= mass <= 100000.0:
                return mass, ""
            return None, ""
        except ValueError:
            return None, ""

    def _run_and_display(self, theo: float, mz: float, charge: int,
                         tol: float, ppm: Optional[float],
                         seq: str, unimod: bool,
                         combo: Tuple[bool, bool, bool],
                         aa_loss_count: int, aa_loss_mode: str,
                         aa_insertion_count: int, byproduct_max_count: int) -> None:
        """跑 analyze + 填 Treeview + 累积到历史 + 更新 SessionState + 状态栏.

        combo: (aa_loss, aa_insertion, byproduct) — v4.9 3 个独立 flag.
        """
        self._set_status("正在分析...")
        self.update_idletasks()

        try:
            t0 = time.time()
            result = analyze(
                theoretical_mass=theo,
                observed_mz=mz,
                charge=charge,
                tolerance_da=tol,
                tolerance_ppm=ppm,
                sequence=seq or None,
                search_aa_loss=combo[0],
                aa_loss_count=aa_loss_count,
                aa_loss_mode=aa_loss_mode,
                search_aa_insertion=combo[1],
                aa_insertion_count=aa_insertion_count,
                search_byproduct=combo[2],
                byproduct_max_count=byproduct_max_count,
                use_unimod=unimod,
            )
            elapsed = time.time() - t0
        except Exception as e:
            messagebox.showerror("分析失败",
                                 f"{type(e).__name__}: {e}")
            self._set_status(f"错误: {e}", error=True)
            return

        self.results.append(result)
        self.timestamps.append(self._now_str())
        self._fill_treeview(result)

        self.state.theoretical_mass = theo
        self.state.sequence = seq
        self.state.tolerance_da = tol
        self.state.tolerance_ppm = ppm
        self.state.combo_flags = combo
        self.state.use_unimod = unimod
        self.state.last_mz = mz
        self.state.last_charge = charge
        # v4.9
        self.state.aa_loss_count = aa_loss_count
        self.state.aa_loss_mode = aa_loss_mode
        self.state.aa_insertion_count = aa_insertion_count
        self.state.byproduct_max_count = byproduct_max_count

        self._set_status(
            f"解析耗时 {elapsed:.2f}s | 共 {len(result.candidates)} 候选 | "
            f"匹配 {result.matched_count} | Δm = {result.delta_m:+.4f} Da | "
            f"历史: {len(self.results)} 次解析")

    def _fill_treeview(self, result: AnalysisResult) -> None:
        """重置 _all_rows, 填 Treeview (经 _apply_filter)."""
        self._all_rows = result_to_rows(result)
        self._update_filter_categories()
        self._apply_filter()

    def _refill_treeview(self) -> None:
        """按 _filtered_rows 重填 Treeview (不清 _all_rows)."""
        self.tree.delete(*self.tree.get_children())
        for r in self._filtered_rows:
            tag = "matched" if r["matched"] else "unmatched"
            display = (
                "✓" if r["matched"] else "",
                r["category"],
                r["description"],
                f"{r['delta_m']:+.4f}",
                f"{r['deviation']:+.4f}",
            )
            self.tree.insert("", tk.END, iid=str(r["idx"]),
                             values=display, tags=(tag,))

    def _sync_state_from_last(self) -> None:
        """用最近一次结果同步 SessionState (供 '下一个杂质')."""
        if not self.results:
            return
        last = self.results[-1]
        # 不能从 result 反推 seq (CSV 导入无 seq), 用 form 默认
        self.state.theoretical_mass = last.theoretical_mass
        self.state.tolerance_da = last.tolerance_da
        self.state.tolerance_ppm = last.tolerance_ppm
        # v4.9 默认: ☑氨基酸缺失(K=1) + ☑副产物叠加(M=1); 不勾氨基酸插入
        self.state.combo_flags = (True, False, True)
        self.state.aa_loss_count = 1
        self.state.aa_loss_mode = "subset"
        self.state.aa_insertion_count = 1
        self.state.byproduct_max_count = 1
        self.state.use_unimod = False
        self.state.last_mz = last.observed_mz
        self.state.last_charge = last.charge

    def _sort_by(self, col: str) -> None:
        """点击列标题: 切换升降序, 同步到 _sort_state 让筛选保留."""
        prev = self._sort_state.get(col)
        reverse = (prev != "desc")
        self._sort_state[col] = "desc" if reverse else "asc"
        # BUG #55: 同时清掉其它列的状态, 保证 _current_sort 只看当前列
        for other in list(self._sort_state.keys()):
            if other != col:
                del self._sort_state[other]
        # 触发一次 _apply_filter, 让排序应用到 _filtered_rows + Treeview
        self._apply_filter()

    def _set_status(self, msg: str, error: bool = False) -> None:
        """更新状态栏文字."""
        self.status_var.set(msg)
        self.status_label.configure(foreground=("#c00" if error else "#444"))


def main() -> None:
    """入口."""
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()