"""CSV 数据层加载 + 同位素自检.

- 模块加载时自动尝试从 data/*.csv 加载, 失败/缺失则保留 inline.
- 加载完成后对每条 AA / 修饰按 composition 反推理论质量, 偏差 > 阈值即 stderr 警告.
- 公开 API: ``_init_data_layer()`` (模块 import 时跑一次), ``_DATA_LAYER_SOURCE``.
"""
from __future__ import annotations

import csv
import os
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

from . import constants as C
from . import modifications as M
from . import residues as R

# 公开状态: 数据层来源描述 (供测试 / 诊断)
_DATA_LAYER_SOURCE: str = "inline"


def _snapshot_inline_tables() -> dict:
    """记录 import 时的 inline 表快照 (CSV 加载/失败后能完整还原)."""
    return {
        "aa": dict(R.AMINO_ACID_RESIDUE),
        "nonstd": dict(R.NONSTD_RESIDUE),
        "aa1": dict(R.AA_1TO3),
        "mods": {cat: dict(items) for cat, items in M.MODIFICATIONS.items()},
        "all_mods": dict(M.ALL_MODIFICATIONS),
        "mod_applies": {k: list(v) for k, v in M.MODIFICATION_APPLIES_TO.items()},
        "nterm": dict(M.N_TERM_PREFIXES),
        "cterm": dict(M.C_TERM_SUFFIXES),
        "side": dict(M._SIDE_CHAIN_PROT_GROUPS),
        "side_applies": dict(M._SIDE_CHAIN_PROT_APPLIES_TO),
    }


# 在 CSV 加载之前拍快照 (模块底部 _init_data_layer 会 mutate 这些 dict)
_INLINE_SNAPSHOT = _snapshot_inline_tables()


def _restore_inline_tables() -> None:
    """把数据表原地还原成 import 时的 inline 版本 (保持 from-import 引用)."""
    snap = _INLINE_SNAPSHOT
    R.AMINO_ACID_RESIDUE.clear()
    R.AMINO_ACID_RESIDUE.update(snap["aa"])
    R.NONSTD_RESIDUE.clear()
    R.NONSTD_RESIDUE.update(snap["nonstd"])
    R.AA_1TO3.clear()
    R.AA_1TO3.update(snap["aa1"])

    M.MODIFICATIONS.clear()
    for cat, items in snap["mods"].items():
        M.MODIFICATIONS[cat] = dict(items)
    M.ALL_MODIFICATIONS.clear()
    M.ALL_MODIFICATIONS.update(snap["all_mods"])
    M.MODIFICATION_APPLIES_TO.clear()
    M.MODIFICATION_APPLIES_TO.update(
        {k: list(v) for k, v in snap["mod_applies"].items()})
    M.N_TERM_PREFIXES.clear()
    M.N_TERM_PREFIXES.update(snap["nterm"])
    M.C_TERM_SUFFIXES.clear()
    M.C_TERM_SUFFIXES.update(snap["cterm"])
    M._SIDE_CHAIN_PROT_GROUPS.clear()
    M._SIDE_CHAIN_PROT_GROUPS.update(snap["side"])
    M._SIDE_CHAIN_PROT_APPLIES_TO.clear()
    M._SIDE_CHAIN_PROT_APPLIES_TO.update(snap["side_applies"])

    _AA_COMP.clear()
    _MOD_COMP.clear()


def _resolve_data_path(name: str) -> Optional[Path]:
    """三级回退定位数据文件.

    优先级:
        1. exe 同级 data/<name>   (用户可在不改 exe 的情况下覆盖)
        2. PyInstaller 临时目录 sys._MEIPASS/data/<name>
        3. 源码同级 data/<name>   (开发模式, 这里 src/tof/data.py → ../../data/)
    """
    here = Path(__file__).resolve().parent
    candidates = [
        Path(sys.executable).parent / "data" / name,
        Path(getattr(sys, "_MEIPASS", "")) / "data" / name,
        here.parent.parent / "data" / name,  # src/tof/ → project_root/data/
    ]
    for c in candidates:
        try:
            if c.is_file():
                return c
        except OSError:
            continue
    return None


def _parse_composition(s: str) -> Optional[Dict[str, float]]:
    """'C:3;H:5;N:1;O:1' → {'C':3,...}; 空 → None."""
    if not s:
        return None
    out: Dict[str, float] = {}
    for tok in s.split(";"):
        if not tok:
            continue
        if ":" not in tok:
            continue
        k, v = tok.split(":", 1)
        out[k.strip()] = float(v)
    return out or None


def _format_composition(comp: Optional[Dict[str, float]]) -> str:
    """反向: {'C':3,'H':5} → 'C:3;H:5'; None → ''."""
    if not comp:
        return ""
    return ";".join(f"{k}:{int(v) if float(v).is_integer() else v}" for k, v in comp.items())


def _mass_from_composition(comp: Dict[str, float]) -> float:
    """按原子量反推理论质量. 缺失键报 KeyError (开发期应保证 ATOMIC 覆盖)."""
    return round(sum(C.ATOMIC[k] * v for k, v in comp.items()), 4)


def _parse_applies_to(s: str) -> list:
    """'Met;Trp;His' → ['Met','Trp','His']; 空 → [].

    逐项 strip: 用户手工编辑 CSV 时常在 ';' 后留空格, 不 strip 会静默匹配不上.
    """
    if not s:
        return []
    return [x.strip() for x in s.split(";") if x.strip()]


# ------------------------------------------------------------
# CSV 加载
# ------------------------------------------------------------

def _load_amino_acids_csv(path: Path) -> None:
    """覆盖 R.AMINO_ACID_RESIDUE / R.NONSTD_RESIDUE / R.AA_1TO3."""
    standard: Dict[str, float] = {}
    nonstandard: Dict[str, float] = {}
    one_to_three: Dict[str, str] = {}

    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header_seen = False
        for row in reader:
            if not row or row[0].startswith("#"):
                continue
            if not header_seen:
                header_seen = True
                continue  # 跳过列名行
            # 防御: CSV 行少于 5 列时给友好错误 (用户加新残基时常见)
            if len(row) < 5:
                raise ValueError(
                    f"amino_acids.csv 第 {reader.line_num} 行需要 5 列 "
                    f"(code_3, code_1, name, mass_mono, composition), "
                    f"实际 {len(row)} 列: {row}"
                )
            code3, code1, _name, mass_str, _comp = row[0], row[1], row[2], row[3], row[4]
            mass = float(mass_str)
            # 通过与原 inline 对比决定归入 standard / nonstandard
            # 优先 NONSTD: Sec/Pyl 有 1-letter 码, 不能错归 standard
            if code3 in R.NONSTD_RESIDUE:
                nonstandard[code3] = mass
            elif code3 in R.AMINO_ACID_RESIDUE or (code1 and code1 in R.AA_1TO3):
                standard[code3] = mass
            else:
                nonstandard[code3] = mass
            if code1:
                one_to_three[code1] = code3

    R.AMINO_ACID_RESIDUE.clear()
    R.AMINO_ACID_RESIDUE.update(standard)
    R.NONSTD_RESIDUE.clear()
    R.NONSTD_RESIDUE.update(nonstandard)
    R.AA_1TO3.clear()
    R.AA_1TO3.update(one_to_three)


def _load_modifications_csv(path: Path) -> None:
    """覆盖 M.MODIFICATIONS / M.ALL_MODIFICATIONS / M.MODIFICATION_APPLIES_TO /
    M.N_TERM_PREFIXES / M.C_TERM_SUFFIXES / M._SIDE_CHAIN_PROT_GROUPS."""
    new_mods: Dict[str, Dict[str, float]] = {}
    new_applies: Dict[str, list] = {}
    new_nterm: Dict[str, tuple] = {}
    new_cterm: Dict[str, tuple] = {}
    new_side: Dict[str, float] = {}
    new_side_applies: Dict[str, Tuple[str, ...]] = {}

    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header_seen = False
        for row in reader:
            if not row or row[0].startswith("#"):
                continue
            if not header_seen:
                header_seen = True
                continue
            # 防御: 行少于 9 列时给友好错误 (用户加新修饰常见)
            if len(row) < 9:
                raise ValueError(
                    f"modifications.csv 第 {reader.line_num} 行需要 9 列 "
                    f"(section, category, name, token, desc, mass, uid, "
                    f"applies_to, composition), 实际 {len(row)} 列: {row}"
                )
            section = row[0]
            cat = row[1]
            name = row[2]
            token = row[3]
            desc = row[4]
            mass = float(row[5]) if row[5] else 0.0
            _uid = row[6]
            applies = _parse_applies_to(row[7])
            comp = _parse_composition(row[8])

            if section == "category":
                new_mods.setdefault(cat, {})[name] = mass
                new_applies[name] = applies
            elif section == "n_term_prefix":
                new_nterm[token] = (desc, mass)
            elif section == "c_term_suffix":
                new_cterm[token] = (desc, mass)
            elif section == "side_chain_prot":
                new_side[token] = mass
                new_side_applies[token] = tuple(applies)

    # 顶层 mutate (保持 from-import 引用, 与 v3.0 兼容)
    for cat_name in list(M.MODIFICATIONS.keys()):
        M.MODIFICATIONS[cat_name].clear()
    for cat_name, items in new_mods.items():
        target = M.MODIFICATIONS.setdefault(cat_name, {})
        target.clear()
        target.update(items)

    M.ALL_MODIFICATIONS.clear()
    M.ALL_MODIFICATIONS.update({
        name: (round(float(mass), 4), cat)
        for cat, items in new_mods.items()
        for name, mass in items.items()
    })

    M.MODIFICATION_APPLIES_TO.clear()
    M.MODIFICATION_APPLIES_TO.update(new_applies)

    M.N_TERM_PREFIXES.clear()
    M.N_TERM_PREFIXES.update(new_nterm)
    M.C_TERM_SUFFIXES.clear()
    M.C_TERM_SUFFIXES.update(new_cterm)

    M._SIDE_CHAIN_PROT_GROUPS.clear()
    M._SIDE_CHAIN_PROT_GROUPS.update(new_side)
    M._SIDE_CHAIN_PROT_APPLIES_TO.clear()
    M._SIDE_CHAIN_PROT_APPLIES_TO.update(new_side_applies)


# ------------------------------------------------------------
# 同位素自检
# ------------------------------------------------------------

def _isotope_self_check() -> int:
    """遍历所有 AA + 修饰, 用 composition 重算质量, 偏差 > 阈值则警告.

    Returns:
        警告条数 (0 = 全部一致).
    """
    warnings = 0

    def check(name: str, table_mass: float, comp: Optional[Dict[str, float]], kind: str) -> None:
        nonlocal warnings
        if not comp:
            return  # 无 composition 跳过 (例如保护基残留行 composition 为空)
        # 跳过 H_removed / Na / K 单独行 (化学上不对应完整分子, 与 v3.0 行为一致)
        if any(k in comp for k in ("H_removed",)):
            return  # adduct 处理特殊, 不强行验
        try:
            theoretical = _mass_from_composition(comp)
        except KeyError as e:
            print(f"[isotope] {kind} '{name}': 缺原子量 {e}", file=sys.stderr)
            warnings += 1
            return
        diff = abs(round(table_mass, 4) - theoretical)
        if diff > C.ISOTOPE_TOL:
            print(f"[isotope] {kind} '{name}': 表 {table_mass:.4f} vs 重算 {theoretical:.4f}, "
                  f"差 {diff:.4f} Da (阈值 {C.ISOTOPE_TOL})",
                  file=sys.stderr)
            warnings += 1

    # 标准 + 非标 残基
    for name, mass in R.AMINO_ACID_RESIDUE.items():
        check(name, mass, _load_composition_for_aa(name), "AA")
    for name, mass in R.NONSTD_RESIDUE.items():
        check(name, mass, _load_composition_for_aa(name), "AA")

    # 修饰 (仅 category 段, 取自 CSV 反查)
    for cat, items in M.MODIFICATIONS.items():
        for name, mass in items.items():
            comp = _load_composition_for_mod(name)
            check(name, mass, comp, "修饰")

    return warnings


# composition 反查表 (运行时填充, 避免重复读 CSV)
_AA_COMP: Dict[str, Optional[Dict[str, float]]] = {}
_MOD_COMP: Dict[str, Optional[Dict[str, float]]] = {}


def _load_composition_for_aa(code3: str) -> Optional[Dict[str, float]]:
    """懒加载: 从 amino_acids.csv 读 code3 的 composition."""
    if code3 in _AA_COMP:
        return _AA_COMP[code3]
    path = _resolve_data_path("amino_acids.csv")
    if not path:
        _AA_COMP[code3] = None
        return None
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header_seen = False
        for row in reader:
            if not row or row[0].startswith("#"):
                continue
            if not header_seen:
                header_seen = True
                continue
            if row[0] == code3:
                comp = _parse_composition(row[4])
                _AA_COMP[code3] = comp
                return comp
    _AA_COMP[code3] = None
    return None


def _load_composition_for_mod(name: str) -> Optional[Dict[str, float]]:
    """懒加载: 从 modifications.csv 读 name 的 composition."""
    if name in _MOD_COMP:
        return _MOD_COMP[name]
    path = _resolve_data_path("modifications.csv")
    if not path:
        _MOD_COMP[name] = None
        return None
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header_seen = False
        for row in reader:
            if not row or row[0].startswith("#"):
                continue
            if not header_seen:
                header_seen = True
                continue
            if row[0] == "category" and row[2] == name:
                comp = _parse_composition(row[8])
                _MOD_COMP[name] = comp
                return comp
    _MOD_COMP[name] = None
    return None


# ------------------------------------------------------------
# 入口
# ------------------------------------------------------------

def _init_data_layer() -> None:
    """模块加载时调用. 优先用 CSV 替换 inline, 失败则保留 inline.

    环境变量 ``TOF_DATA_FORCE_INLINE=1`` 强制走 inline (测试用).
    """
    global _DATA_LAYER_SOURCE

    if os.environ.get("TOF_DATA_FORCE_INLINE") == "1":
        # v6.0: 运行期调用也要真正还原 inline (之前只改 source 标签,
        # 已经加载过 CSV 的进程仍用 CSV 数据)
        _restore_inline_tables()
        _DATA_LAYER_SOURCE = "inline (forced)"
        return

    aa_path = _resolve_data_path("amino_acids.csv")
    mods_path = _resolve_data_path("modifications.csv")
    if not aa_path or not mods_path:
        _restore_inline_tables()
        _DATA_LAYER_SOURCE = "inline (CSV not found)"
        return  # 找不到 CSV, 保留 inline

    try:
        _load_amino_acids_csv(aa_path)
        _load_modifications_csv(mods_path)
    except Exception as e:
        print(f"[data] CSV load failed ({type(e).__name__}: {e}); using inline",
              file=sys.stderr)
        # v6.0: 加载可能只完成一半 (AA 已覆盖, 修饰还没) → 整体回滚到 inline,
        # 避免"半 CSV 半 inline"的混合状态
        _restore_inline_tables()
        _DATA_LAYER_SOURCE = f"inline (CSV load failed: {type(e).__name__})"
        return

    n_warn = _isotope_self_check()
    _DATA_LAYER_SOURCE = f"csv ({aa_path.name}, {mods_path.name}, isotope_warns={n_warn})"


# 在 import 时立即跑一次
_init_data_layer()