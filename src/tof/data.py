"""CSV 数据层加载 + schema 校验 + 同位素自检.

v8.0: **CSV 是唯一运行时真源**. 缺失 / 损坏 / schema 不符 → 抛 DataLayerError,
不再静默回落到 inline 表 (residues.py / modifications.py 的 inline 只作 import
期的 bootstrap, 程序启动后必须被 CSV 覆盖).
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

from . import constants as C
from . import modifications as M
from . import residues as R

# 公开状态: 数据层来源描述 (供测试 / 诊断)
_DATA_LAYER_SOURCE: str = "uninitialized"


class DataLayerError(RuntimeError):
    """CSV 缺失 / schema 不符 / 加载失败."""


AMINO_HEADER = ["code_3", "code_1", "name", "mass_mono", "composition"]
MOD_HEADER = ["section", "category", "name", "token", "description",
              "mass", "unimod_id", "applies_to", "composition", "priority"]
MOD_HEADER_LEGACY = MOD_HEADER[:-1]   # v8.2 及以前的 9 列 CSV 仍可加载
MOD_SCHEMA_VERSION = 2
REQUIRED_SECTIONS = {"category", "n_term_prefix", "c_term_suffix",
                     "side_chain_prot"}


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
    return round(sum(C.ATOMIC[k] * v for k, v in comp.items()), 5)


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

def _iter_csv_rows(path: Path, *, min_cols: int = 1,
                   columns_desc: str = "") -> Iterator[List[str]]:
    """逐行读 CSV: 去 BOM / 跳过空行和 # 注释 / 跳过 header / 校验列数."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header_seen = False
        for row in reader:
            if not row or row[0].startswith("#"):
                continue
            if not header_seen:
                header_seen = True
                continue
            if len(row) < min_cols:
                desc = f" ({columns_desc})" if columns_desc else ""
                raise ValueError(
                    f"{path.name} 第 {reader.line_num} 行需要 {min_cols} 列{desc}, "
                    f"实际 {len(row)} 列: {row}")
            yield row


def _validate_header(path: Path, expected: List[str], label: str) -> None:
    """校验首个非注释行 = 期望列名 (大小写/BOM/空格容错)."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.reader(f):
            if not row or row[0].startswith("#"):
                continue
            got = [str(c).strip() for c in row]
            if got != expected:
                raise DataLayerError(
                    f"{label} 列名不符: 期望 {expected}, 实际 {got}")
            return
    raise DataLayerError(f"{label} 为空 (没有 header)")


def _validate_mod_header(path: Path) -> None:
    """modifications.csv header: 10 列 (priority) 或旧 9 列都接受."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.reader(f):
            if not row or row[0].startswith("#"):
                continue
            got = [str(c).strip() for c in row]
            if got in (MOD_HEADER, MOD_HEADER_LEGACY):
                return
            raise DataLayerError(
                f"modifications.csv 列名不符: 期望 {MOD_HEADER} "
                f"或旧版 {MOD_HEADER_LEGACY}, 实际 {got}")
    raise DataLayerError("modifications.csv 为空 (没有 header)")


def _validate_schema_version(path: Path) -> None:
    """校验 modifications.csv 的 schema_version 注释."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        for _ in range(10):
            line = f.readline()
            if not line:
                break
            m = re.search(r"schema_version\s*=\s*(\d+)", line)
            if m:
                got = int(m.group(1))
                if got != MOD_SCHEMA_VERSION:
                    raise DataLayerError(
                        f"modifications.csv schema_version={got}, "
                        f"本程序需要 {MOD_SCHEMA_VERSION}")
                return
    raise DataLayerError("modifications.csv 缺少 schema_version 注释")


def _load_amino_acids_csv(path: Path) -> None:
    """覆盖 R.AMINO_ACID_RESIDUE / R.NONSTD_RESIDUE / R.AA_1TO3."""
    _validate_header(path, AMINO_HEADER, "amino_acids.csv")
    _invalidate_composition_cache()
    standard: Dict[str, float] = {}
    nonstandard: Dict[str, float] = {}
    one_to_three: Dict[str, str] = {}

    for row in _iter_csv_rows(
            path, min_cols=5,
            columns_desc="code_3, code_1, name, mass_mono, composition"):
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
    _validate_mod_header(path)
    _validate_schema_version(path)
    _invalidate_composition_cache()
    new_mods: Dict[str, Dict[str, float]] = {}
    new_applies: Dict[str, list] = {}
    new_nterm: Dict[str, tuple] = {}
    new_cterm: Dict[str, tuple] = {}
    new_side: Dict[str, float] = {}
    new_side_applies: Dict[str, Tuple[str, ...]] = {}
    new_priority: Dict[str, int] = {}
    sections_seen: set = set()

    for row in _iter_csv_rows(
            path, min_cols=9,
            columns_desc="section, category, name, token, desc, mass, uid, "
                         "applies_to, composition [, priority]"):
        section = row[0]
        cat = row[1]
        name = row[2]
        token = row[3]
        desc = row[4]
        mass = float(row[5]) if row[5] else 0.0
        _uid = row[6]
        applies = _parse_applies_to(row[7])
        comp = _parse_composition(row[8])
        priority: Optional[int] = None
        if len(row) >= 10 and row[9].strip():
            try:
                pv = float(row[9].strip())
            except ValueError as e:
                raise DataLayerError(
                    f"modifications.csv priority 不是数字: {row[9]!r} "
                    f"(条目 {name!r})") from e
            # BUG 教训: int(float("10.5")) 会静默截断成 10
            if not pv.is_integer():
                raise DataLayerError(
                    f"modifications.csv priority 必须是整数: {row[9]!r} "
                    f"(条目 {name!r})")
            priority = int(pv)
            if not (0 <= priority <= 100):
                raise DataLayerError(
                    f"modifications.csv priority 必须在 0..100: "
                    f"{priority} (条目 {name!r})")
        sections_seen.add(section)

        if section == "category":
            new_mods.setdefault(cat, {})[name] = mass
            new_applies[name] = applies
            if priority is not None:
                new_priority[name] = priority
        elif section == "n_term_prefix":
            new_nterm[token] = (desc, mass)
        elif section == "c_term_suffix":
            new_cterm[token] = (desc, mass)
        elif section == "side_chain_prot":
            new_side[token] = mass
            new_side_applies[token] = tuple(applies)
            if priority is not None:
                new_priority[token] = priority

    missing = REQUIRED_SECTIONS - sections_seen
    if missing:
        raise DataLayerError(
            f"modifications.csv 缺少必需的 section: {sorted(missing)}")

    # 顶层 mutate (保持 from-import 引用, 与 v3.0 兼容)
    # 整体重建: CSV 之外的分类也删掉, 避免 "半 CSV 半手工" 的残留
    M.MODIFICATIONS.clear()
    for cat_name, items in new_mods.items():
        M.MODIFICATIONS[cat_name] = dict(items)

    M.ALL_MODIFICATIONS.clear()
    M.ALL_MODIFICATIONS.update({
        name: (round(float(mass), 5), cat)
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

    # v8.3: 可选 priority 列 → 可能性分; 派生条目在下面继承 token 的分.
    M.MODIFICATION_PRIORITY.clear()
    M.MODIFICATION_PRIORITY.update(new_priority)

    # v6.1: 保护基丢失条目由 side_chain_prot 派生; ALL_MODIFICATIONS 刚被
    # CSV 整体重建, 需要重新安装一遍.
    M._install_protection_loss_entries()
    # v7.0: 正向「X residue」条目 / applies_to 也以 side_chain_prot 为准,
    # 避免 SPPS 下拉候选与杂质解析候选两套映射分叉.
    M._install_protection_residue_entries()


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
        diff = abs(round(table_mass, 5) - theoretical)
        if diff > C.ISOTOPE_TOL:
            print(f"[isotope] {kind} '{name}': 表 {table_mass:.5f} vs 重算 {theoretical:.5f}, "
                  f"差 {diff:.5f} Da (阈值 {C.ISOTOPE_TOL})",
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

    # v8.3.1: 端基 / 侧链保护基行也要验 (此前只查 category 段,
    # -NHCH3 的 composition 少 1 个 H 一直没被发现).
    for token, (_desc, mass) in M.N_TERM_PREFIXES.items():
        check(token, mass, _load_composition_for_mod(token), "N端")
    for token, (_desc, mass) in M.C_TERM_SUFFIXES.items():
        check(token, mass, _load_composition_for_mod(token), "C端")
    for token, mass in M._SIDE_CHAIN_PROT_GROUPS.items():
        check(token, mass, _load_composition_for_mod(token), "侧链保护基")

    return warnings


def _protection_consistency_check() -> int:
    """检查保护基 ↔ 残基映射是否与 side_chain_prot 单一真源一致.

    Returns:
        不一致条数 (0 = 全部一致). 只打印不一致项, 不阻塞加载.
    """
    warnings = 0
    for token, applies in M._SIDE_CHAIN_PROT_APPLIES_TO.items():
        expected = list(applies)
        for name in (M.protection_residue_name(token),
                     M.protection_loss_name(token)):
            got = M.MODIFICATION_APPLIES_TO.get(name)
            if got is None:
                continue
            if list(got) != expected:
                print(f"[prot] '{name}': {got} != side_chain_prot {expected}",
                      file=sys.stderr)
                warnings += 1
    return warnings


# composition 反查表 (一次读入; 旧实现每次查找都重扫整份 CSV → 自检 O(N²))
_AA_COMP: Dict[str, Optional[Dict[str, float]]] = {}
_MOD_COMP: Dict[str, Optional[Dict[str, float]]] = {}
_COMP_CACHE_READY = False


def _invalidate_composition_cache() -> None:
    global _COMP_CACHE_READY
    _AA_COMP.clear()
    _MOD_COMP.clear()
    _COMP_CACHE_READY = False


def _ensure_composition_cache() -> None:
    """一次性读取两份 CSV 的 composition 列, 填充反查表."""
    global _COMP_CACHE_READY
    if _COMP_CACHE_READY:
        return

    aa_path = _resolve_data_path("amino_acids.csv")
    if aa_path:
        for row in _iter_csv_rows(aa_path):
            if len(row) >= 5:
                _AA_COMP[row[0]] = _parse_composition(row[4])

    mod_path = _resolve_data_path("modifications.csv")
    if mod_path:
        for row in _iter_csv_rows(mod_path):
            if len(row) < 9:
                continue
            if row[0] == "category":
                _MOD_COMP[row[2]] = _parse_composition(row[8])
            elif row[0] in ("n_term_prefix", "c_term_suffix", "side_chain_prot"):
                # 非 category 段用 token 作 key (name 列为空), 让自检也能覆盖
                _MOD_COMP[row[3]] = _parse_composition(row[8])

    _COMP_CACHE_READY = True


def _load_composition_for_aa(code3: str) -> Optional[Dict[str, float]]:
    """从缓存读 code3 的 composition (首次调用时一次性加载两份 CSV)."""
    _ensure_composition_cache()
    return _AA_COMP.get(code3)


def _load_composition_for_mod(name: str) -> Optional[Dict[str, float]]:
    """从缓存读修饰 name 的 composition."""
    _ensure_composition_cache()
    return _MOD_COMP.get(name)


# ------------------------------------------------------------
# 入口
# ------------------------------------------------------------

def _init_data_layer() -> None:
    """模块加载时调用. CSV 是唯一运行时真源; 缺失/损坏 → DataLayerError."""
    global _DATA_LAYER_SOURCE

    aa_path = _resolve_data_path("amino_acids.csv")
    mods_path = _resolve_data_path("modifications.csv")
    missing = [name for name, p in (("amino_acids.csv", aa_path),
                                    ("modifications.csv", mods_path))
               if not p]
    if missing:
        raise DataLayerError(
            f"缺少数据文件 data/{', data/'.join(missing)}; "
            "onedir 用户请确认 _internal/data/ 下存在这些 CSV. "
            "v8.0 起不再回落到 inline 表.")
    assert aa_path and mods_path

    try:
        _load_amino_acids_csv(aa_path)
        _load_modifications_csv(mods_path)
    except DataLayerError:
        raise
    except Exception as e:
        raise DataLayerError(
            f"数据层加载失败 ({type(e).__name__}: {e}); "
            "请检查 data/*.csv 的编码/列数/schema_version") from e

    n_warn = _isotope_self_check()
    _protection_consistency_check()
    _DATA_LAYER_SOURCE = (
        f"csv ({aa_path.name}, {mods_path.name}, isotope_warns={n_warn})")


# 在 import 时立即跑一次
_init_data_layer()