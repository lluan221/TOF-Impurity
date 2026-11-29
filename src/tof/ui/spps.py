"""SPPS 逐 cycle 页 (SppsTabMixin)."""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional, Tuple

from ..modifications import FREE_SIDE_CHAIN
from ..spps import (SppsResult, common_protections, export_spps_csv,
                    format_sequence, is_protection, known_protections,
                    parse_spps, spps_cycles)
from .constants import (_FONT, _FONT_FAMILY, _SPPS_COL_ANCHOR,
                        _SPPS_COL_TITLE, _SPPS_COL_WIDTH, _SPPS_DEFAULT_MODE,
                        _SPPS_MODES, _SPPS_SIDE_MODE_DEFAULT,
                        _SPPS_SIDE_MODE_LABELS)


class SppsTabMixin:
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

        # v8.2: 侧链连接方式
        ttk.Label(frame, text="侧链连接:").grid(row=1, column=0, sticky=tk.W,
                                                pady=(6, 0))
        self.var_spps_side_mode = tk.StringVar(value=_SPPS_SIDE_MODE_DEFAULT)
        self.cmb_spps_side_mode = ttk.Combobox(
            frame, textvariable=self.var_spps_side_mode,
            values=tuple(_SPPS_SIDE_MODE_LABELS.keys()),
            state="readonly", width=20, font=_FONT)
        self.cmb_spps_side_mode.grid(row=1, column=1, sticky=tk.W,
                                     padx=(6, 8), pady=(6, 0))
        ttk.Label(frame,
                  text="先接=锚点偶联后逐段接 / 后接=主链完成后接 / 预装=整段作为 building block",
                  font=(_FONT_FAMILY, 8), foreground="#666").grid(
                      row=1, column=2, columnspan=4, sticky=tk.W, pady=(6, 0))
        self.var_spps_side_mode.trace_add(
            "write", lambda *_: self._spps_recalc(quiet=True))

        # 说明行
        ttk.Label(frame,
                  text="cycle 1 = C 端残基 (SPPS 从 C 端往 N 端接)。"
                       "裸肽 = 完全脱保护+完全裂解 (对应截短杂质峰); "
                       "带Fmoc = 只带 N 端 Fmoc; 带Fmoc+侧链 = 偶联完未脱保护。\n"
                       "侧链连接方式: 后接/先接会把每段侧链残基单独列一行 (标记「侧:n」), "
                       "预装则整段侧链计入锚点残基那一行。\n"
                       "双击「保护基」列 → 下拉改该残基的侧链保护基 (按侧链官能团给候选: "
                       "胺/咪唑/吲哚/胍基/巯基/羟基/羧基/酰胺; 侧链无官能团的残基 "
                       "Phe/Leu/Ile/Val/Met/Ala/Gly/Pro 等不弹下拉), "
                       "优先于序列里手写的 (选 Free 或清空 = 显式不加保护基); "
                       "双击其它列 → 把该 cycle 的截短序列填进「杂质解析」页 "
                       "(保留侧链残基, 剥掉保护基)。\n"
                       "候选表 = data/modifications.csv 的 side_chain_prot 行 applies_to 列 "
                       "(写明该保护基能保护哪些残基); 下拉框可手输自定义 token (须在保护基表里)。",
                  foreground="#444", justify=tk.LEFT,
                  wraplength=900).grid(row=2, column=0, columnspan=6,
                                       sticky=tk.W, pady=(6, 4))

        # 结果表
        # v7.0: Treeview 的请求宽度 = 所有列宽之和 ("全部"模式 ~1920px),
        # 会把 Notebook / 主窗口撑到屏幕外. 给容器一个初始尺寸并关闭
        # grid_propagate, 让表格在可用空间内滚动, 而不是反向撑大窗口.
        tree_frame = ttk.Frame(frame, width=1000, height=420)
        tree_frame.grid(row=3, column=0, columnspan=6, sticky=tk.NSEW)
        tree_frame.grid_propagate(False)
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

        frame.rowconfigure(3, weight=1)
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
                    vals.append(c.residue if c.kind == "main"
                                else f"侧{c.side_step}:{c.residue}")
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
        side_mode_label = self.var_spps_side_mode.get()
        side_mode = _SPPS_SIDE_MODE_LABELS.get(side_mode_label, "preassembled")
        try:
            res = spps_cycles(seq, auto_protection=bool(self.var_spps_auto.get()),
                              side_chain_mode=side_mode)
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
            f"SPPS: {len(res.cycles)} 个 cycle | 侧链 {side_mode_label} | "
            f"终产物裸肽 {res.final_mass_bare:.4f} Da"
            f" | 带Fmoc {res.final_mass_fmoc:.4f} Da"
            f" | 带Fmoc+侧链 {res.final_mass_intermediate:.4f} Da"
            f" | {res.n_term} / {res.c_term}")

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
            try:
                cycle = int(tree.item(iid, "values")[0])
            except (ValueError, TypeError, IndexError):
                return
            c = self._spps_cycle_obj(cycle)
            if c is not None and c.kind == "side":
                self.status_var.set(
                    "侧链步骤不能改保护基; 请在锚点残基那一行改。")
                return
            self._spps_open_prot_editor(iid)
        else:
            self._spps_fill_to_main(iid)

    def _spps_cycle_obj(self, cycle: int):
        """按 cycle 号取 SppsCycle (越界返回 None)."""
        res = self._spps_result
        if res is None or not (1 <= cycle <= len(res.cycles)):
            return None
        return res.cycles[cycle - 1]

    def _spps_side_limit_for(self, c) -> Optional[dict]:
        """当前步骤各锚点已接上的侧链残基数 (填回杂质解析用).

        预装 → None (完整侧链);
        后接主链阶段 → 全部 0;
        其余按合成顺序: 当前锚点取 side_attached, C 端方向已接完, N 端方向还没接.
        """
        res = self._spps_result
        if res is None or res.side_chain_mode == "preassembled":
            return None
        parse = res.parse
        counts = {i: len(v) for i, v in parse.side_chains.items()}
        out = {}
        for i, total in counts.items():
            if res.side_chain_mode == "post" and c.kind == "main":
                out[i] = 0
            elif i > c.main_idx:
                out[i] = total
            elif i == c.main_idx:
                out[i] = c.side_attached
            else:
                out[i] = 0
        return out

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

        c = self._spps_cycle_obj(cycle)
        if c is None or c.kind != "main":
            self.status_var.set("侧链步骤没有独立的保护基; 请在锚点残基那一行改。")
            return
        parse = res.parse
        n = len(parse.main_chain)
        idx = c.main_idx
        if not (0 <= idx < n):
            return
        aa = parse.main_chain[idx]

        # v6.0 BUG #66: 预装模式下侧链已被接枝基团占用 → 该官能团不空着, 不给候选.
        # v8.2: 先接/后接时侧链还没接上, 锚点官能团仍需保护基 → 允许候选.
        occupied = parse.side_chains.get(idx)
        if occupied and res.side_chain_mode == "preassembled":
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
        current = c.protections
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

        c = self._spps_cycle_obj(cycle)
        if c is None:
            self.status_var.set(f"当前序列没有 cycle {cycle}。")
            return
        parse = res.parse
        n = len(parse.main_chain)
        # 主链片段还没长到 N 端 = 截短片段 (N 端自由氨基);
        # 主链已完成 = 完整产物 (保留原 N 端修饰, 如 Ac-)
        # Fmoc- 是保护基 (最终会脱掉) → 填自由氨基, 否则杂质解析页会把 Fmoc 算进去
        prefix = (parse.prefix
                  if (c.fragment_start == 0 and not parse.n_is_protection)
                  else "H-")
        # v6.0 BUG #64: 保留侧链残基 (如 AEEA-gGlu), 只剥掉保护基
        # (Boc/Dde/.../Free), 否则填过去的理论质量比 SPPS 裸肽列少一大截.
        # v8.2: 先接/后接的中间步骤只带部分侧链.
        text = format_sequence(
            parse, {i: "" for i in range(n)}, prefix=prefix,
            start=c.fragment_start, side_limit=self._spps_side_limit_for(c))
        self.var_seq.set(text)
        self.notebook.select(0)
        mass = c.mass_bare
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
