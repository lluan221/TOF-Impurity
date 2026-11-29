"""UI 常量: 字体 / Treeview 列 / SPPS 显示模式 / 排序 key."""
from __future__ import annotations

from typing import Dict, List, Tuple

# 字体 (Win10/11 显式指定 CJK, 避免 ttk 默认 fallback 出方块)
_FONT_FAMILY = "Microsoft YaHei"
_FONT_SIZE = 10
_FONT_TITLE = (_FONT_FAMILY, 14, "bold")
_FONT = (_FONT_FAMILY, _FONT_SIZE)
_FONT_HEADING = (_FONT_FAMILY, _FONT_SIZE, "bold")

# Treeview 列定义 (cid, 显示标题, 宽度, 锚点)
_TREE_COLS: List[Tuple[str, str, int, str]] = [
    ("matched", "匹配", 6, "center"),
    ("category", "类别", 14, "w"),
    ("description", "描述", 52, "w"),
    ("m_offset", "与 M 比较", 12, "e"),
    ("delta_m", "Δm (Da)", 12, "e"),
    ("deviation", "偏差 (Da)", 12, "e"),
    ("confidence", "置信", 6, "center"),
    ("plausibility", "可能性", 6, "center"),
    ("group_label", "组", 6, "center"),
]

_NUMERIC_COLS = {"delta_m", "deviation", "m_offset", "plausibility"}
_TSV_HEADERS = ["匹配", "类别", "描述", "与 M 比较", "Δm (Da)",
                "偏差 (Da)", "置信", "可能性", "组"]

# SPPS 逐 cycle 表格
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

_SPPS_MODES: Dict[str, Tuple[str, ...]] = {
    "裸肽": ("cycle", "residue", "prot", "seq", "mass_bare", "delta_bare"),
    "带Fmoc": ("cycle", "residue", "prot", "seq", "mass_fmoc", "delta_fmoc"),
    "带Fmoc+侧链": ("cycle", "residue", "prot", "seq", "mass_mid", "delta_mid"),
    "全部": ("cycle", "residue", "prot", "seq",
             "mass_bare", "delta_bare", "mass_fmoc", "delta_fmoc",
             "mass_mid", "delta_mid"),
}
_SPPS_DEFAULT_MODE = "全部"

# v8.2: 侧链连接方式 (显示标签 → spps_cycles 的 side_chain_mode)
_SPPS_SIDE_MODE_LABELS = {
    "先接（逐步）": "stepwise",
    "后接（主链完成后）": "post",
    "预装（整段）": "preassembled",
}
_SPPS_SIDE_MODE_DEFAULT = "后接（主链完成后）"


def _sort_key(col: str):
    """生成 _all_rows 行的排序 key. 数值列用 float, 其它用 str."""
    if col == "group_label":
        # v8.3: 组号按数字排 ("2" < "10"), 备选排在主行之后
        def group_key(r: dict):
            s = str(r.get(col) or "")
            try:
                base = int(s.split("-")[0])
            except (TypeError, ValueError):
                base = 0
            return (base, 1 if "备" in s else 0, s)
        return group_key

    def key(r: dict):
        v = r.get(col)
        if col in _NUMERIC_COLS:
            try:
                return float(v)
            except (TypeError, ValueError):
                return 0.0
        return str(v) if v is not None else ""
    return key
