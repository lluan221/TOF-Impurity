"""「杂质解析」页 (AnalyzeTabMixin)."""
from __future__ import annotations

import math
import queue
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Dict, List, Optional, Tuple

from ..analyze import AnalysisResult, analyze
from ..cli import SessionState
from ..composition import parse_composition
from ..importers import batch_analyze, parse_csv
from ..input_resolver import resolve_sequence_or_mass
from ..modifications import ALL_MODIFICATIONS, FREE_SIDE_CHAIN
from ..parse import parse_complex_sequence
from ..plausibility import HIGH, MID
from ..report import (export_to_csv, export_to_csv_multi, export_to_json,
                      export_to_json_multi, format_m_offset,
                      result_to_grouped_rows)
from ..residues import AA_1TO3
from .args import AnalysisArgs
from .constants import (_FONT, _FONT_FAMILY, _FONT_HEADING, _TREE_COLS,
                        _TSV_HEADERS, _sort_key)
from .widgets import SearchControls


class AnalyzeTabMixin:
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

        self.cb_frame = ttk.Frame(frame)
        self.cb_frame.grid(row=11, column=0, sticky=tk.EW)
        self.cb_frame.columnconfigure(0, weight=1)

        # v7.1: 主面板与批量导入共用 SearchControls
        self.search_controls = SearchControls(self.cb_frame)
        self.search_controls.frame.grid(row=0, column=0, sticky=tk.EW)

        self.var_search_aa_loss = self.search_controls.var_loss
        self.var_search_aa_insertion = self.search_controls.var_insertion
        self.var_search_byproduct = self.search_controls.var_byproduct
        self.var_aa_loss_count = self.search_controls.var_loss_count
        self.var_aa_loss_mode = self.search_controls.var_loss_mode
        self.var_aa_insertion_count = self.search_controls.var_insertion_count
        self.var_aa_insertion_mode = self.search_controls.var_insertion_mode
        self.var_byproduct_max_count = self.search_controls.var_byproduct_count
        self.cmb_aa_loss_count = self.search_controls.cmb_loss_count
        self.cmb_aa_loss_mode = self.search_controls.cmb_loss_mode
        self.cmb_aa_insertion_count = self.search_controls.cmb_insertion_count
        self.cmb_aa_insertion_mode = self.search_controls.cmb_insertion_mode
        self.cmb_byproduct_max_count = self.search_controls.cmb_byproduct_count

        # 行 1: 候选数估算 + 模式提示
        self._var_estimate = tk.StringVar(value="候选数估算: —")
        self.lbl_estimate = ttk.Label(self.cb_frame, textvariable=self._var_estimate,
                                      font=_FONT, foreground="#444")
        self.lbl_estimate.grid(row=1, column=0, sticky=tk.W, pady=(2, 0))
        ttk.Label(self.cb_frame,
                  text="subset=任意子集 / truncation=N/C端截短",
                  font=(_FONT_FAMILY, 8), foreground="#888").grid(
            row=2, column=0, sticky=tk.W)

        # v8.3: 侧链片段缺失 (C20/AEEA/gGlu 后缀)
        self.var_search_side_loss = tk.BooleanVar(value=False)
        ttk.Checkbutton(self.cb_frame,
                        text="侧链片段缺失 (C20/AEEA/gGlu 后缀)",
                        variable=self.var_search_side_loss).grid(
            row=3, column=0, sticky=tk.W, pady=(2, 0))
        # v8.3: 联合组合 (缺失+重复插入+修饰) — 组合数大, 默认关
        self.var_search_cross_combo = tk.BooleanVar(value=False)
        ttk.Checkbutton(self.cb_frame,
                        text="联合组合 (缺失+重复插入+修饰)",
                        variable=self.var_search_cross_combo).grid(
            row=4, column=0, sticky=tk.W, pady=(2, 0))
        ttk.Label(self.cb_frame,
                  text="重复插入只枚举序列里已有的残基; 任意残基用「自定义组合」",
                  font=(_FONT_FAMILY, 8), foreground="#888").grid(
            row=5, column=0, sticky=tk.W, pady=(2, 0))

        # 监听: 任一参数变 → 重新估算 + 更新 Combobox 启用状态
        for var in (self.var_search_aa_loss, self.var_search_aa_insertion,
                    self.var_search_byproduct):
            var.trace_add("write", lambda *_: self._on_combo_toggle())
        for var in (self.var_aa_loss_count, self.var_aa_loss_mode,
                    self.var_aa_insertion_count, self.var_aa_insertion_mode,
                    self.var_byproduct_max_count, self.var_search_side_loss,
                    self.var_search_cross_combo):
            var.trace_add("write", lambda *_: self._update_candidate_estimate())
        # 序列变化也影响候选数估算 (否则新开程序时 _estimate_value 一直是 0,
        # 长序列会同步跑在 Tk 线程)
        self.var_seq.trace_add("write",
                               lambda *_: self._update_candidate_estimate())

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

        # v8.3: 自定义组合 (不用写分子量)
        custom_frame = ttk.Frame(frame)
        custom_frame.grid(row=13, column=0, sticky=tk.EW, pady=(8, 4))
        ttk.Label(custom_frame, text="自定义组合:").pack(side=tk.LEFT)
        self.var_custom_composition = tk.StringVar(value="")
        self.entry_custom_composition = ttk.Entry(
            custom_frame, textvariable=self.var_custom_composition, font=_FONT)
        self.entry_custom_composition.pack(side=tk.LEFT, fill=tk.X,
                                           expand=True, padx=(6, 0))
        ttk.Label(frame, text="例: -C20 -2gGlu +6Glu +Ac",
                  font=(_FONT_FAMILY, 8), foreground="#888").grid(
                      row=14, column=0, sticky=tk.W, pady=(0, 4))

        # 按钮区
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=15, column=0, sticky=tk.EW, pady=(4, 0))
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
        self._update_candidate_estimate()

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

        self._var_expand_alternatives = tk.BooleanVar(value=True)
        self.chk_expand = ttk.Checkbutton(filter_bar, text="展开备选",
                                          variable=self._var_expand_alternatives)
        self.chk_expand.grid(row=0, column=5, padx=(0, 8))

        ttk.Button(filter_bar, text="清空", command=self._clear_filter,
                   width=6).grid(row=0, column=6)

        # v8.3: 可能性过滤 (高/中/低)
        ttk.Label(filter_bar, text="可能性:").grid(
            row=1, column=0, padx=(0, 4), pady=(4, 0), sticky=tk.W)
        self._var_filter_plausibility = tk.StringVar(value="高+中")
        self.cmb_filter_plausibility = ttk.Combobox(
            filter_bar, textvariable=self._var_filter_plausibility,
            values=("全部", "高+中", "高", "中", "低"),
            state="readonly", font=_FONT, width=8)
        self.cmb_filter_plausibility.grid(
            row=1, column=1, sticky=tk.W, pady=(4, 0))
        ttk.Label(filter_bar, text="高≥70 / 中≥40",
                  font=(_FONT_FAMILY, 8), foreground="#888").grid(
                      row=1, column=2, columnspan=4, sticky=tk.W, pady=(4, 0))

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

        # 垂直 / 水平滚动条 (列多时窄屏也能看全)
        vsb = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        hsb = ttk.Scrollbar(frame, orient=tk.HORIZONTAL, command=self.tree.xview)
        self.tree.configure(xscrollcommand=hsb.set)

        self.tree.grid(row=3, column=0, sticky="nsew")
        vsb.grid(row=3, column=1, sticky="ns")
        hsb.grid(row=4, column=0, sticky="ew")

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
        self._var_filter_plausibility.trace_add(
            "write", lambda *_: self._apply_filter())
        self._var_expand_alternatives.trace_add(
            "write", lambda *_: self._rebuild_rows())

        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)

    def _show_context_menu(self, event) -> None:
        """右键弹出菜单."""
        iid = self.tree.identify_row(event.y)
        if iid and iid not in self.tree.selection():
            self.tree.selection_set(iid)
        self.context_menu.tk_popup(event.x_root, event.y_root)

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

    def _clear_filter(self) -> None:
        """一键清空筛选."""
        self._var_filter_text.set("")
        self._var_filter_cat.set("全部")
        self._var_filter_matched.set(False)
        self._var_filter_plausibility.set("全部")
        self._var_expand_alternatives.set(True)
        # trace_add 会触发 _apply_filter / _rebuild_rows, 这里显式再调一次保险
        self._apply_filter()

    @staticmethod
    def _plausibility_ok(score: int, mode: str) -> bool:
        """可能性过滤: 全部 / 高 / 中 / 低 / 高+中."""
        if mode in ("", "全部"):
            return True
        if mode == "高":
            return score >= HIGH
        if mode == "中":
            return MID <= score < HIGH
        if mode == "低":
            return score < MID
        if mode == "高+中":
            return score >= MID
        return True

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
        plaus = self._var_filter_plausibility.get()
        rows = [r for r in rows
                if self._plausibility_ok(r.get("plausibility", 50), plaus)]
        if self._var_filter_matched.get():
            # 自定义组合是用户显式假设: 即使未命中也保留, 避免被"只看匹配"藏掉
            rows = [r for r in rows
                    if r["matched"] or r["category"] == "自定义组合"]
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
                  or self._var_filter_matched.get()
                  or self._var_filter_plausibility.get() != "全部")
        if active:
            self._set_status(f"过滤生效: 显示 {shown} / 总 {total} 条")
        else:
            # 过滤被清空: 显式更新, 避免残留 "过滤生效" 字样
            self._set_status(f"显示全部 {total} 条")

    def _on_analyze(self) -> None:
        """点 "解析" 按钮: 高负载走后台线程, 低负载同步跑."""
        if self._busy:   # BUG #50: 慢解析期间重复点击会塞两条到 history
            self._set_status("上一次解析未结束, 忽略本次点击。", error=True)
            return
        self._busy = True
        args = self._collect_analysis_args()
        if args is None:
            self._busy = False
            return
        if self._estimate_value >= 3000:
            self._start_background_analysis(args)
        else:
            try:
                self._run_and_display(args)
            finally:
                self._busy = False

    def _on_analyze_inner(self) -> None:
        """兼容入口: 同步跑一次 (测试 / 内部调用)."""
        args = self._collect_analysis_args()
        if args is not None:
            self._run_and_display(args)

    def _collect_analysis_args(self):
        """GUI 线程: 读输入并返回 _run_and_display 的 16 元参数."""
        parsed = self._read_inputs(require_all=True)
        if parsed is None:
            return None
        theo, mz, charge, tol, ppm, seq = parsed
        unimod = bool(self.var_unimod.get())
        combo = (
            bool(self.var_search_aa_loss.get()),
            bool(self.var_search_aa_insertion.get()),
            bool(self.var_search_byproduct.get()),
        )
        aa_loss_count = self._safe_int(self.var_aa_loss_count, 1)
        aa_loss_mode = self.var_aa_loss_mode.get()
        aa_insertion_count = self._safe_int(self.var_aa_insertion_count, 1)
        aa_insertion_mode = ("count"
                             if self.var_aa_insertion_mode.get().startswith("按计数")
                             else "positional")
        side_loss = bool(self.var_search_side_loss.get())
        cross_combo = bool(self.var_search_cross_combo.get())
        byproduct_max_count = self._safe_int(self.var_byproduct_max_count, 1)
        custom = self.var_custom_composition.get().strip()
        if custom:
            try:
                parse_composition(custom)
            except ValueError as e:
                messagebox.showerror("自定义组合格式错误", str(e))
                return None

        return AnalysisArgs(
            theoretical_mass=theo, observed_mz=mz, charge=charge,
            tolerance_da=tol, tolerance_ppm=ppm, sequence=seq,
            use_unimod=unimod, combo_flags=combo,
            aa_loss_count=aa_loss_count, aa_loss_mode=aa_loss_mode,
            aa_insertion_count=aa_insertion_count,
            byproduct_max_count=byproduct_max_count,
            custom_composition=custom,
            search_side_chain_loss=side_loss,
            aa_insertion_mode=aa_insertion_mode,
            search_cross_combo=cross_combo,
        )

    def _start_background_analysis(self, args: AnalysisArgs) -> None:
        """高负载: 后台线程跑 analyze, 用 queue + after 回到 Tk 主线程."""
        self._set_status("正在分析 (后台)...")
        kwargs = args.to_analyze_kwargs()

        def worker():
            try:
                t0 = time.time()
                result = analyze(**kwargs)
                elapsed = time.time() - t0
                self._analysis_queue.put(("done", result, elapsed, args))
            except Exception as e:  # noqa: BLE001 - 统一回到 GUI 线程报错
                self._analysis_queue.put(("error", e, None, None))

        threading.Thread(target=worker, daemon=True).start()
        self.after(100, self._poll_analysis_queue)

    def _poll_analysis_queue(self) -> None:
        """主线程轮询后台结果 (Tk 只在主线程操作)."""
        try:
            kind, payload, elapsed, args = self._analysis_queue.get_nowait()
        except queue.Empty:
            if self._busy:
                try:
                    self.after(100, self._poll_analysis_queue)
                except tk.TclError:
                    pass
            return
        if kind == "done":
            self._on_analysis_done(payload, elapsed, args)
        else:
            self._on_analysis_error(payload)

    def _on_analysis_done(self, result, elapsed: float, args) -> None:
        self._display_result(result, elapsed, args)
        self._busy = False

    def _on_analysis_error(self, e: Exception) -> None:
        messagebox.showerror("分析失败", f"{type(e).__name__}: {e}")
        self._set_status(f"错误: {e}", error=True)
        self._busy = False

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
        self._last_result = None   # v8.3: 防止 _clear_filter 的 trace 重新填表
        self._sort_state.clear()  # BUG #55: 清空历史也应清排序, 否则下次解析仍按旧列排
        # 重置筛选条件, 避免下次解析仍被旧 filter 干扰; 可能性回到默认「高+中」
        self._clear_filter()
        self._var_filter_plausibility.set("高+中")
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
        # _show_import_params 返回的 key 与 batch_analyze 的 defaults 完全一致
        defaults = dict(params)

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
            try:
                theo, seq = self._parse_seq_or_mass(seq_raw)
            except ValueError as e:      # v6.1: 端基笔误等明确提示
                messagebox.showerror("序列格式", str(e))
                return None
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

    def _on_multi_loss_toggle(self) -> None:
        """v4.8 API: 多 AA 缺失勾选变化. v4.9 起改为 alias 到 _on_combo_toggle (布局已常驻)."""
        self._on_combo_toggle()

    def _on_combo_toggle(self) -> None:
        """v4.9: 组合搜索任一变化 → 更新 Combobox 启用状态 + 刷新估算."""
        self.search_controls.update_state()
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
            # 氨基酸缺失: subset 粗估 Σ C(seq_len, k); truncation 最多 2K
            if bool(self.var_search_aa_loss.get()):
                k_loss = max(1, min(10, self._safe_int(self.var_aa_loss_count, 1)))
                kk = min(k_loss, seq_len)
                if self.var_aa_loss_mode.get() == "truncation":
                    total += 2 * kk - (1 if kk == seq_len else 0)
                else:
                    total += sum(math.comb(seq_len, k)
                                 for k in range(1, kk + 1))
            # 氨基酸插入
            if bool(self.var_search_aa_insertion.get()):
                k_ins = max(1, min(12, self._safe_int(self.var_aa_insertion_count, 1)))
                if self.var_aa_insertion_mode.get().startswith("按计数"):
                    # 同一残基可重复: 只粗估 (实际 DFS 有质量剪枝)
                    total += max(1, len(set(seq))) * k_ins * 2
                else:
                    k_ins = min(k_ins, 5)
                    total += sum(math.comb(seq_len, k)
                                 for k in range(1, min(k_ins, seq_len) + 1))
            # v8.3: 侧链片段缺失 (后缀数 ≤ 侧链长度, 粗估)
            if bool(self.var_search_side_loss.get()):
                total += max(1, seq_len // 2)
            # v8.3: 联合组合 (缺失+重复插入+修饰) — 粗估
            if (bool(self.var_search_cross_combo.get())
                    and bool(self.var_search_aa_insertion.get())
                    and (bool(self.var_search_aa_loss.get())
                         or bool(self.var_search_side_loss.get()))):
                total += max(1, seq_len) * 40
            # 副产物叠加 (±AA + mod + 纯多修饰 — 粗估 41 适用 mods)
            if bool(self.var_search_byproduct.get()):
                m_by = max(1, min(5, self._safe_int(self.var_byproduct_max_count, 1)))
                # 粗估: 序列残基类型数 (≤ seq_len) × 全部修饰 × M
                total += seq_len * len(ALL_MODIFICATIONS) * m_by
                # v8.3: count 插入会为每个 mod 组合再跑一次 DFS, 加一个组合因子
                if (bool(self.var_search_aa_insertion.get())
                        and self.var_aa_insertion_mode.get().startswith("按计数")):
                    k_ins = max(1, min(12, self._safe_int(
                        self.var_aa_insertion_count, 1)))
                    total += max(1, len(set(seq))) * k_ins * 10 * m_by
            self._estimate_value = total
            # v7.0: 以往 1 万才警告, 实际 K=2/M=2 已有数百条匹配 → 提前提示
            warn = total > 1000
            danger = total > 10000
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
            self._estimate_value = 0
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
        """序列/分子量解析 (与 CLI / 批量导入共用 input_resolver)."""
        try:
            resolved = resolve_sequence_or_mass(raw)
        except ValueError:
            return None, ""
        return resolved.mass, resolved.sequence

    def _run_and_display(self, args: AnalysisArgs) -> None:
        """同步跑 analyze + 填 Treeview (低负载路径)."""
        self._set_status("正在分析...")
        self.update_idletasks()
        try:
            t0 = time.time()
            result = analyze(**args.to_analyze_kwargs())
            elapsed = time.time() - t0
        except Exception as e:
            messagebox.showerror("分析失败",
                                 f"{type(e).__name__}: {e}")
            self._set_status(f"错误: {e}", error=True)
            return
        self._display_result(result, elapsed, args)

    def _display_result(self, result, elapsed: float, args: AnalysisArgs) -> None:
        """把分析结果填进 GUI + 更新 SessionState (同步/后台共用)."""
        self.results.append(result)
        self.timestamps.append(self._now_str())
        self._fill_treeview(result)

        self.state.theoretical_mass = args.theoretical_mass
        self.state.sequence = args.sequence
        self.state.tolerance_da = args.tolerance_da
        self.state.tolerance_ppm = args.tolerance_ppm
        self.state.combo_flags = args.combo_flags
        self.state.use_unimod = args.use_unimod
        self.state.last_mz = args.observed_mz
        self.state.last_charge = args.charge
        self.state.aa_loss_count = args.aa_loss_count
        self.state.aa_loss_mode = args.aa_loss_mode
        self.state.aa_insertion_count = args.aa_insertion_count
        self.state.aa_insertion_mode = args.aa_insertion_mode
        self.state.search_side_chain_loss = args.search_side_chain_loss
        self.state.search_cross_combo = args.search_cross_combo
        self.state.byproduct_max_count = args.byproduct_max_count
        self.state.custom_composition = args.custom_composition

        trunc = " | 表格显示上限 200" if self._display_truncated else ""
        custom_c = next((c for c in result.candidates
                         if c.category == "自定义组合"), None)
        custom_msg = ""
        if custom_c is not None:
            custom_msg = (f" | 自定义 {custom_c.mass_delta:+.4f} Da "
                          f"(偏差 {custom_c.deviation:+.4f})")
        plaus_mode = self._var_filter_plausibility.get()
        hidden_by_plaus = sum(
            1 for r in self._all_rows
            if r["matched"] and not self._plausibility_ok(
                r.get("plausibility", 50), plaus_mode))
        hidden_msg = (f" | ⚠ {hidden_by_plaus} 条匹配被可能性过滤隐藏 "
                      f"(切「全部」查看)" if hidden_by_plaus else "")
        self._set_status(
            f"解析耗时 {elapsed:.2f}s | 共 {len(result.candidates)} 候选 | "
            f"匹配 {result.matched_count} | M = {result.theoretical_mass:.4f} Da | "
            f"实测峰 {format_m_offset(result.delta_m)} | "
            f"历史: {len(self.results)} 次解析{trunc}{custom_msg}{hidden_msg}")

    def _fill_treeview(self, result: AnalysisResult) -> None:
        """重置 _all_rows, 填 Treeview (经 _apply_filter)."""
        self._last_result = result
        # v8.1: matched 按 Δm 分组; v8.3: 可展开备选
        self._all_rows = result_to_grouped_rows(
            result,
            expand_alternatives=bool(self._var_expand_alternatives.get()))
        self._display_truncated = sum(
            1 for r in self._all_rows if r["matched"]) >= 200
        self._update_filter_categories()
        # v7.0: 默认只看匹配; 本次没有匹配时自动回退显示最近的未匹配候选
        self._var_filter_matched.set(result.matched_count > 0)
        self._apply_filter()

    def _rebuild_rows(self) -> None:
        """切换「展开备选」后从最近结果重建 _all_rows, 保留当前筛选/排序."""
        if self._last_result is None:
            return
        self._all_rows = result_to_grouped_rows(
            self._last_result,
            expand_alternatives=bool(self._var_expand_alternatives.get()))
        self._display_truncated = sum(
            1 for r in self._all_rows if r["matched"]) >= 200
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
                format_m_offset(r.get("m_offset", r["delta_m"])),
                f"{r['delta_m']:+.4f}",
                f"{r['deviation']:+.4f}",
                r.get("confidence", ""),
                r.get("plausibility_label", ""),
                r.get("group_label", ""),
            )
            self.tree.insert("", tk.END, iid=str(r["idx"]),
                             values=display, tags=(tag,))

    def _sync_state_from_last(self) -> None:
        """用最近一次结果同步 SessionState (供 '下一个杂质')."""
        if not self.results:
            return
        last = self.results[-1]
        # 用最近结果同步 (CSV 无 seq 时为空串); 避免 state.sequence 留着上一条旧序列
        self.state.theoretical_mass = last.theoretical_mass
        self.state.sequence = last.sequence or ""
        self.state.tolerance_da = last.tolerance_da
        self.state.tolerance_ppm = last.tolerance_ppm
        # v4.9 默认: ☑氨基酸缺失(K=1) + ☑副产物叠加(M=1); 不勾氨基酸插入
        self.state.combo_flags = (True, False, True)
        self.state.aa_loss_count = 1
        self.state.aa_loss_mode = "subset"
        self.state.aa_insertion_count = 1
        self.state.aa_insertion_mode = "positional"
        self.state.search_side_chain_loss = False
        self.state.search_cross_combo = False
        self.state.byproduct_max_count = 1
        self.state.use_unimod = False
        self.state.custom_composition = ""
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
