"""对话框 (DialogsMixin): 关于 / 导出 / 批量导入 / 失败详情."""
from __future__ import annotations

import os
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional

from .constants import _FONT, _FONT_FAMILY
from .widgets import SearchControls


class DialogsMixin:
    def _open_reference_doc(self, filename: str, title: str) -> None:
        """打开 docs/references/<filename> (源码 / onedir / _MEIPASS 三级回退)."""
        import subprocess
        here = Path(__file__).resolve().parent
        candidates = [
            Path(sys.executable).parent / "docs" / "references" / filename,
            Path(getattr(sys, "_MEIPASS", "")) / "docs" / "references" / filename,
            here.parent.parent / "docs" / "references" / filename,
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
                "未找到参考文件",
                f"找不到 {title}.\n\n"
                "期望位置:\n  " + "\n  ".join(str(c) for c in candidates) +
                f"\n\n请确认 docs/references/{filename} 存在, "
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
            messagebox.showerror("打开失败", f"无法打开参考文件:\n{target}\n\n{e}")

    def _show_yang_index(self) -> None:
        """打开 Yang 2016 杂质索引 (PDF 之外的 MD 速查版)."""
        self._open_reference_doc("Yang2016_AppI_impurity_index.md", "Yang 2016 杂质索引")

    def _show_edt_pseudoproline_doc(self) -> None:
        """打开 EDT / 伪脯杂质机理速查 (v6.3)."""
        self._open_reference_doc("EDT_pseudoproline_impurities.md", "EDT / 伪脯杂质机理")

    def _show_about(self) -> None:
        """弹关于窗口."""
        win = tk.Toplevel(self)
        win.title("关于 TOF-Impurity")
        win.geometry("560x540")
        win.transient(self)
        win.resizable(False, False)

        from ..residues import AA_1TO3, AMINO_ACID_RESIDUE, NONSTD_RESIDUE
        from ..modifications import ALL_MODIFICATIONS
        n_std = len(AMINO_ACID_RESIDUE)
        n_non = len(NONSTD_RESIDUE)
        n_1letter = len(AA_1TO3)
        n_mods = len(ALL_MODIFICATIONS)

        from .. import __version__ as _v

        info = (
            f"TOF-Impurity v{_v}\n"
            f"多肽质谱杂质解析工具\n"
            f"\n"
            f"作者:      Liqiang\n"
            f"更新日期:  {datetime.now().strftime('%Y-%m-%d')}\n"
            f"Python:    {sys.version.split()[0]}\n"
            f"Tk:        {self.tk.call('info', 'patchlevel')}\n"
            f"数据源:    20 标准 + {n_non} 非标 AA, "
            f"{n_1letter} 个 1-letter 码, {n_mods} 个修饰\n"
            f"\n"
            f"v9.0 FIO 反向比对:\n"
            f"  • 完整序列 + FIO cycle + 峰表 → Fmoc 中间体杂质库\n"
            f"  • 截短 / 缺失 1-4 / endo / DKP / 侧链残留 (+44/+56/+80/+252)\n"
            f"  • 按包络顶点批量匹配; 电荷先提示再放开\n"
            f"  • 输入模板: docs/fio_template/\n"
            f"\n"
            f"v8.3.1 精确质量修正:\n"
            f"  • +44 = Boc 脱保护不完全 (氨基甲酸酯) 43.98983\n"
            f"  • 端基/侧链保护基纳入同位素自检; 铵加合物改为 +NH3\n"
            f"  • 序列清洗结果可编辑并直接导入\n"
            f"\n"
            f"v8.3 自定义组合 / 降噪:\n"
            f"  • 自定义组合: -C20-Glu-Glu +6Glu +Ac (不用写分子量)\n"
            f"  • 展开备选 + 可能性 高/中/低 + CSV priority 列\n"
            f"  • 侧链片段缺失 / 重复插入 (+6Glu) / 联合组合\n"
            f"  • 2BrZ/ClZ/ClTrt 等罕见条目默认低分\n"
            f"\n"
            f"v8.2 与 M 比较 / SPPS / 序列清洗:\n"
            f"  • 表格/CSV/JSON/报告显示 M±Δ\n"
            f"  • SPPS 侧链: 先接 / 后接 (默认) / 预装\n"
            f"  • 序列清洗页: 去 α/β/γ、alpha/beta/gamma、位置编号\n"
            f"\n"
            f"v7.0 流程降噪:\n"
            f"  • 删除 2/3/4 肽段搜索 (与 K/I 数字设置重复)\n"
            f"  • 保护基映射统一到 side_chain_prot; 修饰 129 → 134\n"
            f"  • 保护基候选按序列实际保护态过滤 (无保护基不出「丢失」)\n"
            f"  • 候选去重; subset 缺失按位置枚举\n"
            f"  • 默认只看匹配; 缺失模式可切 truncation\n"
            f"\n"
            f"v6.3 伪脯 / EDT 杂质:\n"
            f"  • 新增 6 条: 伪脯未脱除 (+40) + 5 条 EDT 加合物\n"
            f"  • EDT: Ser/Thr +76 · Cys +92 · Trp +92 · Cys-tBu +148 · Trp-TFA +172\n"
            f"  • 新类别「清除剂加合物」; 修饰数 123 → 129\n"
            f"  • 帮助 → EDT / 伪脯杂质机理 (含来源)\n"
            f"\n"
            f"v6.2 保护基质量审计:\n"
            f"  • 37 个侧链保护基全部按分子式重算, 保留 5 位小数\n"
            f"  • 修正: Pmc/Mtt/Mmt/Mob/Boc/Pbf/Tos/Fmoc/StBu + -NHCH3\n"
            f"  • 新增 17 项: OMpe/OEpe/OAll/ODmab/O1Ad/Mtr/Mts/Dnp\n"
            f"    Bzl/ClTrt/Xan/Dmb/Tmob/Mbh/Npys/2BrZ/ClZ\n"
            f"  • 修饰数 89 → 123 (含自动派生的 37 个「保护基丢失」)\n"
            f"  • 组合描述精简: '-Lys -Fmoc -ivDde' (丢失统一记为 -X)\n"
            f"  • K≤ / I≤ / M≤ 统一为「最多 N 个」语义\n"
            f"\n"
            f"v6.1 端基 / 保护基丢失:\n"
            f"  • '-HN2' 提示改 '-NH2'; N 端 NH2-/H2N- 合法\n"
            f"  • Dde 164.08378 / ivDde 206.13076 (原值少算原子)\n"
            f"  • 保护基丢失 = 负质量副产物, 可命中 '-Lys -Fmoc -ivDde'\n"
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
            f"AI 辅助: v6.3 之后 Claude Code + DeepSeek (此前 Claude Code + MiniMax-M3)\n"
            f"问题反馈: GitHub Issues (github.com/lluan221/TOF-Impurity)\n"
            f"自审流程沉淀于 docs/CODE_REVIEW_CHECKLIST.md.\n"
        )
        txt = tk.Text(win, wrap=tk.WORD, font=_FONT,
                      bg="#fafafa", relief=tk.FLAT, padx=16, pady=16)
        sb = ttk.Scrollbar(win, orient=tk.VERTICAL, command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        txt.insert("1.0", info)
        txt.configure(state="disabled")
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        ttk.Button(win, text="关闭", command=win.destroy).pack(pady=(0, 12))

        self.update_idletasks()
        x = self.winfo_x() + (self.winfo_width() - 560) // 2
        y = self.winfo_y() + (self.winfo_height() - 540) // 2  # v6.0: 与 geometry 高度一致
        win.geometry(f"+{x}+{y}")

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
        """弹导入参数对话框. 返回 v4.9 搜索参数 dict 或 None (取消)."""
        win = tk.Toplevel(self)
        win.title("批量导入参数")
        # v6.0 BUG #68: 固定 360x260 小于内容请求高度 (~355), 底部
        # 「取消 / 开始导入」按钮被裁到屏幕外 → 改成按内容请求尺寸.
        win.transient(self)
        win.resizable(False, False)
        win.grab_set()  # 模态

        result: List[dict] = []  # 用 list 包住, 闭包修改

        def _int_var(var: tk.StringVar, label: str, lo: int, hi: int) -> Optional[int]:
            try:
                val = int(var.get().strip())
            except (ValueError, TypeError):
                messagebox.showerror("参数错误", f"{label} 必须是整数", parent=win)
                return None
            if not lo <= val <= hi:
                messagebox.showerror("参数错误", f"{label} 必须在 {lo}..{hi}", parent=win)
                return None
            return val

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
            loss_on = bool(controls.var_loss.get())
            ins_on = bool(controls.var_insertion.get())
            by_on = bool(controls.var_byproduct.get())
            side_on = bool(var_side_loss.get())
            if not (loss_on or ins_on or by_on or side_on):
                messagebox.showerror("参数错误",
                                     "至少勾选 1 个组合搜索项 (默认勾氨基酸缺失 + 副产物叠加)",
                                     parent=win)
                return
            ins_mode = ("count" if controls.var_insertion_mode.get().startswith("按计数")
                        else "positional")
            k = _int_var(controls.var_loss_count, "缺失 AA 数 K", 1, 10) if loss_on else 1
            if k is None:
                return
            i_max = 12 if ins_mode == "count" else 5
            i = _int_var(controls.var_insertion_count, "插入 AA 数 I",
                         1, i_max) if ins_on else 1
            if i is None:
                return
            m = _int_var(controls.var_byproduct_count, "副产物数 M", 1, 5) if by_on else 1
            if m is None:
                return
            result.append({
                "tolerance_da": tol,
                "tolerance_ppm": ppm,
                "search_aa_loss": loss_on,
                "aa_loss_count": k,
                "aa_loss_mode": controls.var_loss_mode.get(),
                "search_aa_insertion": ins_on,
                "aa_insertion_count": i,
                "aa_insertion_mode": ins_mode,
                "search_byproduct": by_on,
                "byproduct_max_count": m,
                "search_side_chain_loss": side_on,
                "search_cross_combo": bool(var_cross.get()),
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
        controls = SearchControls(frm, loss=True, insertion=False, byproduct=True)
        controls.frame.grid(row=2, column=1, sticky=tk.W, pady=4)

        var_unimod = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="启用 Unimod",
                        variable=var_unimod).grid(row=3, column=0, columnspan=2, pady=8, sticky=tk.W)

        # v8.3: 侧链缺失 / 联合组合 (与主面板一致)
        var_side_loss = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="侧链片段缺失 (C20/AEEA/gGlu 后缀)",
                        variable=var_side_loss).grid(
                            row=4, column=0, columnspan=2, sticky=tk.W)
        var_cross = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="联合组合 (缺失+重复插入+修饰)",
                        variable=var_cross).grid(
                            row=5, column=0, columnspan=2, sticky=tk.W)

        btn_frm = ttk.Frame(frm)
        btn_frm.grid(row=6, column=0, columnspan=2, pady=(12, 0), sticky=tk.EW)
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
        # 先 pack 底部按钮, 再 pack 表格 → 表格只占按钮上方的空间,
        # 不会把按钮挤到右侧窄条里 (旧顺序: Treeview LEFT 先占满左侧).
        btn_frm = ttk.Frame(win, padding=8)
        btn_frm.pack(side=tk.BOTTOM, fill=tk.X)
        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(8, 0), pady=4)
        vsb.pack(side=tk.LEFT, fill=tk.Y, pady=4)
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
