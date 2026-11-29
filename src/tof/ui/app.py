"""主窗口 App + main 入口 (Phase 2 模块化)."""
from __future__ import annotations

import json
import queue
import re
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import ttk
from typing import Dict, List, Optional, Tuple

from ..analyze import AnalysisResult
from ..cli import SessionState
from ..spps import SppsResult
from .analyze import AnalyzeTabMixin
from .clean import CleanTabMixin
from .constants import _FONT, _FONT_FAMILY, _FONT_HEADING, _FONT_TITLE
from .dialogs import DialogsMixin
from .reverse import ReverseTabMixin
from .spps import SppsTabMixin

class App(tk.Tk, AnalyzeTabMixin, SppsTabMixin, CleanTabMixin,
          ReverseTabMixin, DialogsMixin):
    def __init__(self) -> None:
        super().__init__()
        from .. import __version__ as _v
        self.title(f"TOF-Impurity v{_v} — 多肽质谱杂质解析")
        # v7.0: 按屏幕大小自适应, 默认给足高度 (输入面板 + 候选表 + 状态栏)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = min(1440, max(1100, sw - 120), sw - 40)
        h = min(1000, max(780, sh - 90), sh - 60)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2)}")
        self.minsize(min(1000, w), min(620, h))
        self._load_geometry()

        self.state = SessionState()
        self.results: List[AnalysisResult] = []
        self.timestamps: List[str] = []
        self._sort_state: dict = {}  # col -> "asc"/"desc"
        self._busy: bool = False    # 防重复点「解析」造成历史里多一条幽灵记录 (BUG #50)
        self._estimate_value: int = 0  # 候选数粗估 (决定是否后台分析)
        self._analysis_queue: queue.Queue = queue.Queue()
        self._display_truncated: bool = False  # 匹配组 > 200, 表格只显示前 200
        self._last_result = None               # v8.3: 展开备选切换时重建用

        # SPPS 逐 cycle (第二页签)
        self._spps_result: Optional[SppsResult] = None
        self._spps_prot: Dict[int, str] = {}   # 表格下拉改的保护基 (残基下标 → token)
        self._spps_src_seq: str = ""            # 生成当前结果的序列文本 (判断用户是否手改过)

        # v4.5: 筛选状态
        self._all_rows: List[dict] = []         # 当前解析的全部候选 (过滤源)
        self._filtered_rows: List[dict] = []     # 当前显示的 (过滤后)
        self._var_filter_text: tk.StringVar = tk.StringVar(value="")
        self._var_filter_cat: tk.StringVar = tk.StringVar(value="全部")
        # v7.0: 默认只看匹配 (未匹配候选仍保留在 _all_rows, 取消勾选即可看到)
        self._var_filter_matched: tk.BooleanVar = tk.BooleanVar(value=True)

        self._apply_font()
        self._build_menu()
        self._build_ui()
        self._bind_keys()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    @staticmethod
    def _now_str() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def _settings_path() -> Path:
        return Path.home() / ".tof_impurity_ui.json"

    def _load_geometry(self) -> None:
        """恢复上次关闭时的窗口大小/位置 (越界/过小则忽略)."""
        try:
            data = json.loads(self._settings_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        m = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)",
                         str(data.get("geometry", "")))
        if not m:
            return
        w, h, x, y = (int(v) for v in m.groups())
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        if w < 1000 or h < 600:
            return
        w, h = min(w, sw - 40), min(h, sh - 60)
        x, y = max(0, min(x, sw - w)), max(0, min(y, sh - h))
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _on_close(self) -> None:
        """关闭窗口: 保存几何信息."""
        try:
            self._settings_path().write_text(
                json.dumps({"geometry": self.geometry()}), encoding="utf-8")
        except OSError:
            pass
        self.destroy()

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
        m_help.add_command(label="EDT / 伪脯杂质机理...",
                           command=self._show_edt_pseudoproline_doc)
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
        from .. import __version__ as _v
        ttk.Label(self, text=f"TOF-Impurity v{_v} — 多肽质谱杂质解析",
                  font=_FONT_TITLE).grid(row=0, column=0, sticky=tk.EW, pady=(8, 4))

        # 主体: Notebook (杂质解析 / SPPS 逐 cycle)
        nb = ttk.Notebook(self)
        nb.grid(row=1, column=0, sticky=tk.NSEW, padx=8, pady=4)
        self.notebook = nb
        tab_main = ttk.Frame(nb)
        tab_spps = ttk.Frame(nb)
        tab_clean = ttk.Frame(nb)
        tab_reverse = ttk.Frame(nb)
        nb.add(tab_main, text="杂质解析")
        nb.add(tab_spps, text="SPPS 逐 cycle")
        nb.add(tab_clean, text="序列清洗")
        nb.add(tab_reverse, text="FIO 反向比对")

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

        # 序列清洗
        self._build_clean_panel(tab_clean)

        # FIO 反向比对
        self._build_reverse_panel(tab_reverse)

        # 底部状态栏
        self.status_var = tk.StringVar(value="就绪。输入序列或分子量 + 实测 m/z, 点击「解析」。")
        self.status_label = ttk.Label(self, textvariable=self.status_var,
                                      style="Status.TLabel", anchor=tk.W,
                                      relief=tk.SUNKEN, padding=(8, 2))
        self.status_label.grid(row=2, column=0, sticky=tk.EW)

        # 启动后焦点放到序列输入框
        self.entry_seq.focus_set()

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

    def _set_status(self, msg: str, error: bool = False) -> None:
        """更新状态栏文字."""
        self.status_var.set(msg)
        self.status_label.configure(foreground=("#c00" if error else "#444"))


def main() -> None:
    """入口."""
    app = App()
    app.mainloop()
