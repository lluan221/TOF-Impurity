"""「FIO 反向比对」页 (ReverseTabMixin).

输入完整序列 + FIO cycle + 峰表 → 建 Fmoc 中间体杂质库 → 批量匹配.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..reverse import (build_library, export_matches_csv, load_project,
                       match_peaks, parse_peak_text, write_project_template)
from .constants import _FONT, _FONT_FAMILY

_EXAMPLE_SEQ = "H-Gly-Ala-Lys(Boc)-Ser-Thr(tBu)-Gly-Arg(Pbf)-NH2"
_EXAMPLE_PEAKS = (
    "rrt,uv_pct,mz,charge,intensity,rt\n"
    "1.000,100.0,769.3993,1,1250000,5.32\n"
    "0.850,12.4,682.3673,1,155000,5.10\n"
    "0.800,8.1,825.4619,1,101000,5.61\n"
    "0.750,5.2,849.3561,1,65000,5.44\n"
    "0.700,3.3,385.2033,2,41200,5.33\n"
    "0.650,2.1,216.1343,1,26000,4.90\n"
    "0.600,1.8,791.3812,1,22500,5.35\n"
    "0.550,1.5,807.3552,1,18700,5.36\n"
    "0.500,1.2,770.4026,1,15000,5.32\n"
)

_REV_COLS = (
    ("mz", "m/z", 95),
    ("z", "z", 35),
    ("calc", "计算 m/z", 95),
    ("err", "Δm", 65),
    ("form", "形态", 55),
    ("adduct", "加合", 50),
    ("iso", "同位素", 45),
    ("structure", "结构", 260),
    ("kind", "类别", 95),
    ("plaus", "可能性", 50),
    ("flag", "电荷", 60),
)


class ReverseTabMixin:
    def _build_reverse_panel(self, parent: ttk.Frame) -> None:
        self._rev_result = None
        self._rev_library = None
        self._rev_busy = False

        outer = ttk.Frame(parent, padding=8)
        outer.pack(fill=tk.BOTH, expand=True)
        body = ttk.Panedwindow(outer, orient=tk.HORIZONTAL)
        body.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(body, padding=(0, 0, 6, 0))
        right = ttk.Frame(body, padding=(6, 0, 0, 0))
        body.add(left, weight=0)
        body.add(right, weight=1)

        # ---- 左: 输入 ----
        ttk.Label(left, text="完整序列 (N→C, 可带 Lys(Boc) / [Gly-Ser]):",
                  font=_FONT).grid(row=0, column=0, sticky=tk.W)
        self.rev_var_seq = tk.StringVar(
            value="H-Gly-Ala-Lys(Boc)-Ser-Thr(tBu)-Gly-Arg(Pbf)-NH2")
        ttk.Entry(left, textvariable=self.rev_var_seq, font=_FONT,
                  width=42).grid(row=1, column=0, sticky=tk.EW, pady=(0, 6))

        row2 = ttk.Frame(left)
        row2.grid(row=2, column=0, sticky=tk.W, pady=(0, 4))
        ttk.Label(row2, text="样品", font=_FONT).pack(side=tk.LEFT)
        self.rev_var_sample = tk.StringVar(value="")
        ttk.Entry(row2, textvariable=self.rev_var_sample, width=9,
                  font=_FONT).pack(side=tk.LEFT, padx=(4, 10))
        ttk.Label(row2, text="FIO cycle", font=_FONT).pack(side=tk.LEFT)
        self.rev_var_cycle = tk.StringVar(value="5")
        ttk.Entry(row2, textvariable=self.rev_var_cycle, width=5,
                  font=_FONT).pack(side=tk.LEFT, padx=(4, 12))
        ttk.Label(row2, text="封端 cycle", font=_FONT).pack(side=tk.LEFT)
        self.rev_var_capped = tk.StringVar(value="")
        ttk.Entry(row2, textvariable=self.rev_var_capped, width=12,
                  font=_FONT).pack(side=tk.LEFT, padx=(4, 0))

        row3 = ttk.Frame(left)
        row3.grid(row=3, column=0, sticky=tk.W, pady=(0, 4))
        ttk.Label(row3, text="容差 (Da)", font=_FONT).pack(side=tk.LEFT)
        self.rev_var_tol = tk.StringVar(value="0.02")
        ttk.Entry(row3, textvariable=self.rev_var_tol, width=7,
                  font=_FONT).pack(side=tk.LEFT, padx=(4, 10))
        ttk.Label(row3, text="峰位", font=_FONT).pack(side=tk.LEFT)
        self.rev_var_basis = tk.StringVar(value="apex")
        ttk.Combobox(row3, textvariable=self.rev_var_basis,
                     values=("apex", "mono"), state="readonly", width=6,
                     font=_FONT).pack(side=tk.LEFT, padx=(4, 10))
        ttk.Label(row3, text="邻峰", font=_FONT).pack(side=tk.LEFT)
        self.rev_var_window = tk.StringVar(value="1")
        ttk.Entry(row3, textvariable=self.rev_var_window, width=3,
                  font=_FONT).pack(side=tk.LEFT, padx=(4, 0))

        row4 = ttk.Frame(left)
        row4.grid(row=4, column=0, sticky=tk.W, pady=(0, 4))
        ttk.Label(row4, text="电荷策略", font=_FONT).pack(side=tk.LEFT)
        self.rev_var_charge_mode = tk.StringVar(value="hint_then_all")
        ttk.Combobox(row4, textvariable=self.rev_var_charge_mode,
                     values=("hint_then_all", "hint_only", "all"),
                     state="readonly", width=15,
                     font=_FONT).pack(side=tk.LEFT, padx=(4, 10))
        ttk.Label(row4, text="加合物", font=_FONT).pack(side=tk.LEFT)
        self.rev_var_adducts = tk.StringVar(value="H,Na,K")
        ttk.Entry(row4, textvariable=self.rev_var_adducts, width=10,
                  font=_FONT).pack(side=tk.LEFT, padx=(4, 0))

        row5 = ttk.Frame(left)
        row5.grid(row=5, column=0, sticky=tk.W, pady=(0, 4))
        ttk.Label(row5, text="缺失 K≤", font=_FONT).pack(side=tk.LEFT)
        self.rev_var_maxdel = tk.StringVar(value="4")
        ttk.Entry(row5, textvariable=self.rev_var_maxdel, width=3,
                  font=_FONT).pack(side=tk.LEFT, padx=(4, 10))
        ttk.Label(row5, text="endo≤", font=_FONT).pack(side=tk.LEFT)
        self.rev_var_endo = tk.StringVar(value="2")
        ttk.Entry(row5, textvariable=self.rev_var_endo, width=3,
                  font=_FONT).pack(side=tk.LEFT, padx=(4, 10))
        self.rev_var_dkp = tk.BooleanVar(value=True)
        ttk.Checkbutton(row5, text="DKP", variable=self.rev_var_dkp).pack(
            side=tk.LEFT, padx=(0, 10))
        ttk.Label(row5, text="每峰候选", font=_FONT).pack(side=tk.LEFT)
        self.rev_var_top = tk.StringVar(value="5")
        ttk.Entry(row5, textvariable=self.rev_var_top, width=3,
                  font=_FONT).pack(side=tk.LEFT, padx=(4, 0))

        btns = ttk.Frame(left)
        btns.grid(row=6, column=0, sticky=tk.EW, pady=(4, 2))
        ttk.Button(btns, text="载入项目...",
                   command=self._on_reverse_load_project).pack(
            side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns, text="生成项目模板...",
                   command=self._on_reverse_make_template).pack(side=tk.LEFT)

        btns2 = ttk.Frame(left)
        btns2.grid(row=7, column=0, sticky=tk.W, pady=(0, 6))
        ttk.Button(btns2, text="载入示例",
                   command=self._on_reverse_load_example).pack(
            side=tk.LEFT, padx=(0, 6))
        ttk.Button(btns2, text="建库并比对",
                   command=self._on_reverse_run).pack(side=tk.LEFT)

        ttk.Label(left, text="峰表 (每行: mz[,charge] 或带表头 rrt,uv_pct,mz,charge...)",
                  font=_FONT).grid(row=8, column=0, sticky=tk.W)
        text_frame = ttk.Frame(left)
        text_frame.grid(row=9, column=0, sticky=tk.NSEW, pady=(2, 6))
        self.rev_peak_text = tk.Text(text_frame, height=9, width=52,
                                     font=_FONT, wrap=tk.NONE, undo=True)
        sb = ttk.Scrollbar(text_frame, orient=tk.VERTICAL,
                           command=self.rev_peak_text.yview)
        self.rev_peak_text.configure(yscrollcommand=sb.set)
        self.rev_peak_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        out_btns = ttk.Frame(left)
        out_btns.grid(row=10, column=0, sticky=tk.W)
        ttk.Button(out_btns, text="导出 CSV",
                   command=self._on_reverse_export).pack(side=tk.LEFT,
                                                         padx=(0, 6))
        ttk.Button(out_btns, text="复制选中",
                   command=self._on_reverse_copy).pack(side=tk.LEFT,
                                                       padx=(0, 6))
        ttk.Button(out_btns, text="清空",
                   command=self._on_reverse_clear).pack(side=tk.LEFT)

        self.rev_var_summary = tk.StringVar(value="就绪")
        ttk.Label(left, textvariable=self.rev_var_summary,
                  font=(_FONT_FAMILY, 8), foreground="#555",
                  wraplength=430, justify=tk.LEFT).grid(
            row=11, column=0, sticky=tk.W, pady=(6, 0))

        left.columnconfigure(0, weight=1)
        left.rowconfigure(9, weight=1)

        # ---- 右: 结果 ----
        ttk.Label(right, text="匹配结果 (未解释峰用红字; Ctrl+C 复制选中行):",
                  font=_FONT).pack(anchor=tk.W)
        tree_frame = ttk.Frame(right)
        tree_frame.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        self.rev_tree = ttk.Treeview(
            tree_frame, columns=[c[0] for c in _REV_COLS],
            show="headings", height=18)
        for key, title, width in _REV_COLS:
            self.rev_tree.heading(key, text=title)
            self.rev_tree.column(key, width=width, anchor=tk.W,
                                 stretch=(key == "structure"))
        ysb = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL,
                            command=self.rev_tree.yview)
        xsb = ttk.Scrollbar(tree_frame, orient=tk.HORIZONTAL,
                            command=self.rev_tree.xview)
        self.rev_tree.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        self.rev_tree.grid(row=0, column=0, sticky=tk.NSEW)
        ysb.grid(row=0, column=1, sticky=tk.NS)
        xsb.grid(row=1, column=0, sticky=tk.EW)
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)
        self.rev_tree.tag_configure("unmatched", foreground="#b00000")
        self.rev_tree.tag_configure("low", foreground="#888")
        self.rev_tree.bind("<Control-c>",
                           lambda _e=None: self._on_reverse_copy())

    # ------------------------------------------------------------
    # 回调
    # ------------------------------------------------------------
    def _rev_int(self, var: tk.StringVar, name: str) -> int:
        try:
            return int(var.get().strip())
        except (TypeError, ValueError) as e:
            raise ValueError(f"{name} 必须是整数 (got {var.get()!r})") from e

    def _rev_float(self, var: tk.StringVar, name: str) -> float:
        try:
            return float(var.get().strip())
        except (TypeError, ValueError) as e:
            raise ValueError(f"{name} 必须是数字 (got {var.get()!r})") from e

    def _on_reverse_run(self) -> None:
        if self._rev_busy:
            self._set_status("反向比对进行中, 请稍候...")
            return
        self._rev_busy = True
        try:
            seq = self.rev_var_seq.get().strip()
            cycle = self._rev_int(self.rev_var_cycle, "FIO cycle")
            text = self.rev_peak_text.get("1.0", "end-1c")
            peaks, errors = parse_peak_text(text)
            if not peaks:
                messagebox.showwarning(
                    "没有峰", "峰表为空, 或所有行都解析失败。\n"
                    + "\n".join(errors[:5]))
                return
            self.rev_var_summary.set("建库中...")
            self.update_idletasks()
            lib = build_library(
                seq, cycle,
                max_deletions=self._rev_int(self.rev_var_maxdel, "缺失 K"),
                endo_max=self._rev_int(self.rev_var_endo, "endo"),
                dkp=bool(self.rev_var_dkp.get()),
                truncation_forms="fmoc,free,ac",
                capped_cycles=self.rev_var_capped.get().strip(),
            )
            adducts = tuple(p.strip() for p in
                            self.rev_var_adducts.get().split(",")
                            if p.strip()) or ("H",)
            result = match_peaks(
                lib, peaks,
                tolerance_da=self._rev_float(self.rev_var_tol, "容差"),
                peak_basis=self.rev_var_basis.get().strip(),
                isotope_window=self._rev_int(self.rev_var_window, "邻峰"),
                charge_mode=self.rev_var_charge_mode.get().strip(),
                adducts=adducts,
                max_results_per_peak=self._rev_int(self.rev_var_top,
                                                   "每峰候选"),
            )
            if errors:
                result.notes.extend(errors)
            self._rev_result = result
            self._rev_library = lib
            self._rev_fill_tree(result)
            note = ("; ".join(lib.notes[:2]) if lib.notes else "")
            extra = f" | {len(errors)} 行解析失败" if errors else ""
            self.rev_var_summary.set(
                f"库 {len(lib.entries)} 条 | 匹配 {len(result.matches)} 行 | "
                f"未解释 {len(result.unmatched)} 峰{extra}"
                + (f" | {note}" if note else ""))
            self._set_status(
                f"反向比对完成: 库 {len(lib.entries)} 条, "
                f"{len(peaks)} 峰 → {len(result.matches)} 匹配 / "
                f"{len(result.unmatched)} 未解释")
        except (KeyboardInterrupt, SystemExit, MemoryError):
            raise
        except Exception as e:
            messagebox.showerror("反向比对失败",
                                 f"{type(e).__name__}: {e}")
            self._set_status(f"反向比对失败: {e}", error=True)
        finally:
            self._rev_busy = False

    def _rev_fill_tree(self, result) -> None:
        tree = self.rev_tree
        tree.delete(*tree.get_children())
        for m in result.matches:
            tag = ("low",) if m.entry.plausibility < 40 else ()
            tree.insert("", tk.END, tags=tag, values=(
                f"{m.peak.mz:.4f}", str(m.z), f"{m.mz_calc:.4f}",
                f"{m.error_da:+.4f}", m.entry.form, m.adduct,
                str(m.isotope_rank), m.entry.name, m.entry.kind,
                str(m.entry.plausibility), m.charge_flag))
        for peak in result.unmatched:
            tree.insert("", tk.END, tags=("unmatched",), values=(
                f"{peak.mz:.4f}", "", "", "", "", "", "",
                "(未解释)", "", "", ""))

    def _on_reverse_copy(self) -> None:
        sel = self.rev_tree.selection()
        if not sel:
            return
        rows = ["\t".join(str(v) for v in self.rev_tree.item(iid, "values"))
                for iid in sel]
        self.clipboard_clear()
        self.clipboard_append("\n".join(rows))
        self._set_status(f"已复制 {len(sel)} 行")

    def _on_reverse_export(self) -> None:
        if self._rev_result is None or not self._rev_result.matches:
            messagebox.showinfo("没有结果", "请先建库并比对。")
            return
        path = filedialog.asksaveasfilename(
            title="导出反向比对结果",
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            export_matches_csv(
                self._rev_result.matches, path,
                sample=self.rev_var_sample.get().strip(),
                fio_cycle=self._rev_int(self.rev_var_cycle, "FIO cycle"))
        except (KeyboardInterrupt, SystemExit, MemoryError):
            raise
        except Exception as e:
            messagebox.showerror("导出失败", f"{type(e).__name__}: {e}")
            return
        self._set_status(f"已导出 {len(self._rev_result.matches)} 行: {path}")

    @staticmethod
    def _reverse_template_dir() -> str | None:
        """模板目录: 源码 docs/fio_template; exe 顶层 fio_template 或 _internal/docs."""
        import sys
        from pathlib import Path
        if getattr(sys, "frozen", False):
            base = Path(sys.executable).parent
            for cand in (base / "fio_template",
                         base / "_internal" / "docs" / "fio_template"):
                if cand.is_dir():
                    return str(cand)
            return None
        here = Path(__file__).resolve().parents[3]
        cand = here / "docs" / "fio_template"
        return str(cand) if cand.is_dir() else None

    def _on_reverse_load_project(self) -> None:
        initial = self._reverse_template_dir()
        kwargs = {"title": "选择 FIO 项目目录 (含 project.ini + peaks.csv)"}
        if initial:
            kwargs["initialdir"] = initial
        folder = filedialog.askdirectory(**kwargs)
        if not folder:
            return
        try:
            project, peaks, errors = load_project(folder)
        except (KeyboardInterrupt, SystemExit, MemoryError):
            raise
        except Exception as e:
            messagebox.showerror("载入项目失败", f"{type(e).__name__}: {e}")
            return
        self.rev_var_seq.set(project.sequence)
        self.rev_var_sample.set(project.sample)
        self.rev_var_cycle.set(str(project.fio_cycle))
        self.rev_var_capped.set(project.capped_cycles)
        self.rev_var_tol.set(str(project.tolerance_da))
        self.rev_var_basis.set(project.peak_basis)
        self.rev_var_window.set(str(project.isotope_window))
        self.rev_var_charge_mode.set(project.charge_mode)
        self.rev_var_adducts.set(project.adducts)
        self.rev_var_maxdel.set(str(project.max_deletions))
        self.rev_var_endo.set(str(project.endo_max))
        self.rev_var_dkp.set(bool(project.dkp))
        lines = ["rrt,uv_pct,mz,charge,intensity,rt"]
        for p in peaks:
            lines.append(",".join([
                "" if p.rrt is None else f"{p.rrt:g}",
                "" if p.uv_pct is None else f"{p.uv_pct:g}",
                f"{p.mz:.4f}",
                "" if p.charge is None else str(p.charge),
                "" if p.intensity is None else f"{p.intensity:g}",
                "" if p.rt is None else f"{p.rt:g}",
            ]))
        self.rev_peak_text.delete("1.0", tk.END)
        self.rev_peak_text.insert("1.0", "\n".join(lines))
        if errors:
            messagebox.showwarning(
                "部分行解析失败", "\n".join(errors[:8]))
        if not peaks:
            self._set_status("项目已载入, 但 peaks.csv 没有有效峰")
            return
        self._on_reverse_run()

    def _on_reverse_make_template(self) -> None:
        folder = filedialog.askdirectory(
            title="选择/新建项目目录 (对话框里可新建文件夹)")
        if not folder:
            return
        try:
            p = write_project_template(
                folder,
                sample=self.rev_var_sample.get().strip(),
                sequence=self.rev_var_seq.get().strip(),
                fio_cycle=self._rev_int(self.rev_var_cycle, "FIO cycle"),
                capped_cycles=self.rev_var_capped.get().strip(),
                tolerance_da=self._rev_float(self.rev_var_tol, "容差"),
                charge_mode=self.rev_var_charge_mode.get().strip(),
                adducts=self.rev_var_adducts.get().strip(),
                peak_basis=self.rev_var_basis.get().strip(),
                isotope_window=self._rev_int(self.rev_var_window, "邻峰"),
                max_deletions=self._rev_int(self.rev_var_maxdel, "缺失 K"),
                endo_max=self._rev_int(self.rev_var_endo, "endo"),
                dkp=bool(self.rev_var_dkp.get()),
            )
        except (KeyboardInterrupt, SystemExit, MemoryError):
            raise
        except Exception as e:
            messagebox.showerror("生成模板失败", f"{type(e).__name__}: {e}")
            return
        messagebox.showinfo(
            "模板已生成",
            f"已写入:\n{p}\n\n"
            "下一步: 把峰表填进 peaks.csv, 再点「载入项目...」。")
        self._set_status(f"项目模板已生成: {p}")

    def _on_reverse_load_example(self) -> None:
        self.rev_var_sample.set("S05")
        self.rev_var_seq.set(_EXAMPLE_SEQ)
        self.rev_var_cycle.set("5")
        self.rev_var_capped.set("2,4")
        self.rev_var_tol.set("0.02")
        self.rev_var_basis.set("apex")
        self.rev_var_window.set("1")
        self.rev_var_charge_mode.set("hint_then_all")
        self.rev_var_adducts.set("H,Na,K")
        self.rev_var_maxdel.set("4")
        self.rev_var_endo.set("2")
        self.rev_var_dkp.set(True)
        self.rev_var_top.set("5")
        self.rev_peak_text.delete("1.0", tk.END)
        self.rev_peak_text.insert("1.0", _EXAMPLE_PEAKS)
        self._on_reverse_run()

    def _on_reverse_clear(self) -> None:
        self.rev_peak_text.delete("1.0", tk.END)
        self.rev_tree.delete(*self.rev_tree.get_children())
        self._rev_result = None
        self._rev_library = None
        self.rev_var_summary.set("就绪")
        self._set_status("已清空反向比对输入/结果")
