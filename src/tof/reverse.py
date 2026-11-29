"""FIO 反向解析 (v8.4): 完整序列 → Fmoc 中间体杂质库 → 多峰匹配.

与 ``analyze()`` 方向相反:
- ``analyze()``: 一个实测 m/z + 电荷 → 枚举能解释它的候选.
- 本模块: 一个 FIO cycle 的合成中间体 → 枚举所有可能的杂质质量/组成 →
  对一份峰表 (约 200 个信号) 做批量匹配.

核心约定
--------
- FIO 样品取的是某 cycle **偶联后**的树脂, TFA 裂解后侧链保护基已脱,
  N 端仍带 Fmoc. 因此母体 = ``Fmoc + C 端 k 个残基``.
- cycle 从 C 端数 (1 = C 端残基), 与 SPPS 页一致.
- 峰表通常是**包络顶点**, 不一定单同位素峰; 顶点由元素组成里的碳数决定
  (见 ``isotope.py``).
- 数据库唯一真源仍是 ``data/*.csv``; 本模块只做枚举和匹配, 不另立质量表.

公开 API: ``build_library`` / ``match_peaks`` / ``parse_peak_text`` /
``load_project`` / ``run_project`` / ``export_matches_csv`` 及数据类.
"""
from __future__ import annotations

import configparser
import csv
import itertools
import math
import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple, Union

from .constants import PROTON_MASS
from .data import (_load_composition_for_aa, _load_composition_for_mod,
                   _mass_from_composition)
from .isotope import C13_SHIFT, apex_index, carbon_count
from .modifications import FREE_SIDE_CHAIN, protection_residue_name
from .model.sequence import SequenceModel, parse_sequence
from .spps import DEFAULT_SIDE_PROTECTION, spps_cycles

# 加合物质量 (NIST 单同位素; 与 predict_mz 的 4 位值差 < 0.0001)
ADDUCT_MASSES: Dict[str, float] = {
    "H": PROTON_MASS,
    "Na": 22.98977,
    "K": 38.96371,
}

# 反向库专用的「保护基片段产物」. 其余 token 直接取 token 本身的质量/composition.
# +80 是 Pbf 磺化片段 (SO3); 不放进全局 modifications.csv, 避免改变现有候选列表.
_REVERSE_PRODUCTS: Dict[str, Dict[str, object]] = {
    "tBu residue": {"mass": 56.06264, "comp": {"C": 4, "H": 8}},
    "Boc deprotection incomplete (+CO2 carbamate)": {
        "mass": 43.98983, "comp": {"C": 1, "O": 2}},
    "Pbf residue": {"mass": 252.08208,
                    "comp": {"C": 13, "H": 16, "O": 3, "S": 1}},
    "Sulfonation (+SO3)": {"mass": 79.95680, "comp": {"S": 1, "O": 3}},
}

# 羟基型侧链: 只要序列里有, 就出 +56 (用户确认按类型, 不按注释)
_OH_RESIDUES = frozenset({"Ser", "Thr", "Tyr", "Hyp"})

_WATER_COMP = {"H": 2, "O": 1}
_BLOCK_RE = re.compile(r"\[([^\[\]]+)\]")
_HEADER_RE = re.compile(r"[,\t;]")

VALID_PEAK_BASIS = ("apex", "mono")
VALID_CHARGE_MODES = ("hint_then_all", "hint_only", "all")


# ---------------------------------------------------------------------------
# 数据类
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ImpurityEntry:
    """库里的一个理论物种 (单同位素质量 + 元素组成)."""

    name: str
    kind: str
    form: str                       # Fmoc / free / Ac / DKP
    mass: float                     # 单同位素中性质量
    delta: float                    # 相对母体
    carbon: int                     # 碳数 (顶点计算用)
    n_defects: int
    plausibility: int
    sites: Tuple[str, ...] = ()     # 位点标签, 如 ("Ser3",)
    causes: Tuple[str, ...] = ()    # 同质量条目的不同成因
    composition: Tuple[Tuple[str, int], ...] = ()


@dataclass(frozen=True)
class ReverseLibrary:
    sequence: str
    clean_sequence: str
    fio_cycle: int
    fragment: Tuple[str, ...]
    parent_mass: float
    parent_carbon: int
    entries: Tuple[ImpurityEntry, ...]
    masses: Tuple[float, ...]
    notes: Tuple[str, ...] = ()


@dataclass(frozen=True)
class Peak:
    mz: float
    charge: Optional[int] = None
    rrt: Optional[float] = None
    uv_pct: Optional[float] = None
    intensity: Optional[float] = None
    rt: Optional[float] = None
    index: int = 0


@dataclass(frozen=True)
class PeakMatch:
    peak: Peak
    z: int
    adduct: str
    isotope_rank: int
    shift: float                    # 匹配的同位素峰相对单同位素的偏移
    entry: ImpurityEntry
    mz_calc: float
    mz_mono: float
    error_da: float
    error_ppm: float
    charge_flag: str                # given / opened / inferred


@dataclass
class MatchResult:
    matches: List[PeakMatch] = field(default_factory=list)
    unmatched: List[Peak] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def rows(self) -> List[dict]:
        """导出用: 每行一个 dict."""
        out: List[dict] = []
        for m in self.matches:
            out.append({
                "mz_obs": m.peak.mz,
                "z": m.z,
                "mz_calc": m.mz_calc,
                "mz_mono": m.mz_mono,
                "error_da": m.error_da,
                "error_ppm": m.error_ppm,
                "form": m.entry.form,
                "adduct": m.adduct,
                "apex_shift": m.shift,
                "isotope_rank": m.isotope_rank,
                "structure": m.entry.name,
                "kind": m.entry.kind,
                "delta_vs_parent": m.entry.delta,
                "n_defects": m.entry.n_defects,
                "site": ", ".join(m.entry.sites),
                "plausibility": m.entry.plausibility,
                "charge_flag": m.charge_flag,
                "note": "; ".join(m.entry.causes),
                "peak_index": m.peak.index,
                "rrt": m.peak.rrt,
                "uv_pct": m.peak.uv_pct,
                "intensity": m.peak.intensity,
                "rt": m.peak.rt,
            })
        return out


# ---------------------------------------------------------------------------
# 元素组成
# ---------------------------------------------------------------------------
def _comp_add(dst: Dict[str, float], src: Optional[Dict[str, float]],
              factor: float = 1.0) -> None:
    if not src:
        return
    for key, val in src.items():
        dst[key] = dst.get(key, 0.0) + factor * float(val)


def _clean_comp(comp: Dict[str, float]) -> Dict[str, int]:
    """合并 H_removed → H, 校验为整数且非负. 失败抛 ValueError."""
    merged: Dict[str, float] = {}
    _comp_add(merged, comp)
    if "H_removed" in merged:
        merged["H"] = merged.get("H", 0.0) + merged.pop("H_removed")
    out: Dict[str, int] = {}
    for key, val in merged.items():
        n = int(round(float(val)))
        if abs(float(val) - n) > 1e-6:
            raise ValueError(f"非整数原子数: {key}={val}")
        if n < 0:
            raise ValueError(f"负原子数: {key}={n}")
        if n:
            out[key] = n
    return out


def _comp_mass(comp: Dict[str, int]) -> float:
    return round(_mass_from_composition(dict(comp)), 4)


def _aa_comp(residue: str) -> Dict[str, float]:
    comp = _load_composition_for_aa(residue)
    if comp is None:
        raise ValueError(f"残基 '{residue}' 缺少 composition")
    return dict(comp)


def _mod_comp(name_or_token: str) -> Optional[Dict[str, float]]:
    return _load_composition_for_mod(name_or_token)


def _residue_comp(model: SequenceModel, idx: int) -> Dict[str, float]:
    """主链残基 + 挂在该锚点上的侧链残基 (不含保护基)."""
    comp: Dict[str, float] = {}
    _comp_add(comp, _aa_comp(model.main_chain[idx]))
    for side in model.side_chains.get(idx, ()):
        _comp_add(comp, _aa_comp(side))
    return comp


def _chain_comp(model: SequenceModel, start: int, end: int,
                n_term_comp: Optional[Dict[str, float]]) -> Dict[str, float]:
    """C 端 start..end-1 片段: 残基 + 侧链 + 水 + C 端修正 + N 端基团."""
    comp: Dict[str, float] = {}
    for idx in range(start, end):
        _comp_add(comp, _residue_comp(model, idx))
    _comp_add(comp, _WATER_COMP)
    c_token = model.c_term_token or "-OH"
    _comp_add(comp, _mod_comp(c_token))        # -OH → None (0)
    _comp_add(comp, n_term_comp)
    return comp


def _site_label(model: SequenceModel, idx: int) -> str:
    return f"{model.main_chain[idx]}{idx + 1}"


# ---------------------------------------------------------------------------
# 序列 / 二肽块
# ---------------------------------------------------------------------------
def _extract_blocks(sequence: str) -> Tuple[str, Tuple[Tuple[str, ...], ...]]:
    """去掉 [ ... ] 标记, 返回 (干净序列, 块列表). 块内按 N→C 的残基名元组."""
    blocks: List[Tuple[str, ...]] = []
    for m in _BLOCK_RE.finditer(sequence):
        inner = m.group(1).strip()
        parts = tuple(p.strip() for p in inner.split("-") if p.strip())
        if len(parts) >= 2:
            blocks.append(parts)
    clean = _BLOCK_RE.sub(lambda m: m.group(1), sequence)
    return clean, tuple(blocks)


def _block_positions(main_chain: Sequence[str],
                     block: Tuple[str, ...]) -> List[Tuple[int, ...]]:
    out: List[Tuple[int, ...]] = []
    width = len(block)
    for i in range(len(main_chain) - width + 1):
        if tuple(main_chain[i:i + width]) == block:
            out.append(tuple(range(i, i + width)))
    return out


def _normalize_forms(value: Union[str, Sequence[str]]) -> frozenset:
    aliases = {"fmoc": "Fmoc", "free": "free", "ac": "Ac",
               "游离": "free", "乙酰化": "Ac", "封端": "Ac"}
    if isinstance(value, str):
        parts = [p.strip().lower() for p in value.replace(";", ",").split(",")
                 if p.strip()]
    else:
        parts = [str(p).strip().lower() for p in value]
    out = set()
    for p in parts:
        if p in aliases:
            out.add(aliases[p])
        elif p in ("Fmoc", "free", "Ac"):
            out.add(p)
        else:
            raise ValueError(f"未知截短形式: {p!r} (可选 Fmoc/free/Ac)")
    return frozenset(out or {"Fmoc"})


def _parse_cycles(value: Union[str, Sequence[int], None],
                  n: int) -> frozenset:
    if value is None:
        return frozenset()
    if isinstance(value, str):
        s = value.strip().lower()
        if not s or s in ("none", "无", "-"):
            return frozenset()
        if s in ("all", "全部"):
            return frozenset(range(1, n + 1))
        parts = [p.strip() for p in s.replace(";", ",").split(",") if p.strip()]
        out = set()
        for p in parts:
            try:
                v = int(p)
            except ValueError as e:
                raise ValueError(f"非法 cycle: {p!r}") from e
            if not 1 <= v <= n:
                raise ValueError(f"cycle {v} 超出 1..{n}")
            out.add(v)
        return frozenset(out)
    return frozenset(int(x) for x in value)


def _reduce_k(n: int, k: int, max_combos: int) -> int:
    """把 K 降到组合数 ≤ max_combos."""
    k = max(0, int(k))
    while k > 0:
        total = sum(math.comb(n, i) for i in range(1, k + 1))
        if total <= max_combos:
            return k
        k -= 1
    return 0


# ---------------------------------------------------------------------------
# 建库
# ---------------------------------------------------------------------------
def build_library(sequence: str, fio_cycle: int, *,
                  max_deletions: int = 4,
                  endo_max: int = 2,
                  dkp: bool = True,
                  truncation_forms: Union[str, Sequence[str]] = "fmoc,free,ac",
                  capped_cycles: Union[str, Sequence[int], None] = None,
                  auto_protection: bool = True,
                  max_combinations: int = 120_000) -> ReverseLibrary:
    """构建一个 FIO 样品的理论杂质库.

    Args:
        sequence: 完整母肽 (N→C), 可带 Lys(Boc) 等保护基和 [Gly-Ser] 二肽块.
        fio_cycle: 取样 cycle, 1 = C 端残基.
        max_deletions: 主链缺失上限 0..4.
        endo_max: 相邻重复插入的不同位置数上限 0..2.
        dkp: 是否生成 DKP.
        truncation_forms: Fmoc/free/Ac 的任意组合.
        capped_cycles: 哪些 cycle 偶联后封端 (Ac); "all"/"none"/"2,4".
        auto_protection: 未写保护基时按 Fmoc-SPPS 惯例自动套.
        max_combinations: 缺失/插入组合数上限 (默认 12 万), 超出自动降 K.
            n<=40 时 K=4; n=50 会自动降到 K=3, 避免界面卡住.
    """
    if not isinstance(sequence, str) or not sequence.strip():
        raise ValueError("序列为空")
    clean, blocks = _extract_blocks(sequence.strip())
    model = parse_sequence(clean)
    n = len(model.main_chain)
    if n == 0:
        raise ValueError("序列没有主链残基")
    try:
        cycle = int(fio_cycle)
    except (TypeError, ValueError) as e:
        raise ValueError(f"fio_cycle 必须是整数 (got {fio_cycle!r})") from e
    if not 1 <= cycle <= n:
        raise ValueError(f"fio_cycle 超出 1..{n} (got {cycle})")

    forms = _normalize_forms(truncation_forms)
    capped = _parse_cycles(capped_cycles, n)
    max_del = max(0, min(int(max_deletions), 4))
    endo = max(0, min(int(endo_max), 2))

    notes: List[str] = []
    start = n - cycle
    fragment = tuple(model.main_chain[start:])
    n_fmoc = _mod_comp("Fmoc-")
    n_ac = _mod_comp("Ac-")
    if n_fmoc is None:
        raise ValueError("modifications.csv 缺少 Fmoc- 的 composition")
    if n_ac is None:
        raise ValueError("modifications.csv 缺少 Ac- 的 composition")

    # 母体 = Fmoc + C 端 cycle 个残基 (侧链保护基已脱)
    parent_comp = _clean_comp(_chain_comp(model, start, n, n_fmoc))
    parent_mass = _comp_mass(parent_comp)
    parent_carbon = carbon_count(parent_comp)

    # 与 SPPS 页对账 (仅 H-/自由 N 端时严格; 真实 N 端修饰时跳过)
    frag_text = "-".join(fragment) + (model.c_term_token or "-OH")
    try:
        spps = spps_cycles(clean, auto_protection=auto_protection)
        cyc = spps.cycles[cycle - 1]
        n_is_free = (model.n_term_token or "") in ("", "H-", "NH2-", "H2N-")
        if n_is_free or cycle < n:
            if abs(parent_mass - cyc.mass_fmoc) > 0.02:
                notes.append(
                    f"母体质量与 SPPS mass_fmoc 偏差 "
                    f"{parent_mass - cyc.mass_fmoc:+.4f} Da")
        else:
            notes.append("N 端为真实修饰; FIO 中间体仍按 Fmoc 处理")
    except (ValueError, IndexError) as e:
        notes.append(f"SPPS 对账失败: {type(e).__name__}: {e}")

    entries: List[ImpurityEntry] = []

    def emit(name: str, kind: str, form: str, comp: Dict[str, float], *,
             n_defects: int, plausibility: int,
             sites: Sequence[str] = (), causes: Sequence[str] = ()) -> None:
        try:
            cleaned = _clean_comp(comp)
        except ValueError as e:
            notes.append(f"跳过 {name}: {e}")
            return
        mass = _comp_mass(cleaned)
        entries.append(ImpurityEntry(
            name=name, kind=kind, form=form, mass=mass,
            delta=round(mass - parent_mass, 4),
            carbon=carbon_count(cleaned),
            n_defects=n_defects,
            plausibility=max(1, min(100, plausibility)),
            sites=tuple(sites),
            causes=tuple(causes),
            composition=tuple(sorted(cleaned.items())),
        ))

    def emit_quick(name: str, kind: str, form: str, mass: float, carbon: int, *,
                   n_defects: int, plausibility: int,
                   sites: Sequence[str] = (),
                   causes: Sequence[str] = ()) -> None:
        """组合枚举的快速路径: 质量/碳数直接算, 不构造 composition dict."""
        if mass <= 0:
            return
        mass = round(mass, 4)
        entries.append(ImpurityEntry(
            name=name, kind=kind, form=form, mass=mass,
            delta=round(mass - parent_mass, 4),
            carbon=max(0, int(carbon)),
            n_defects=n_defects,
            plausibility=max(1, min(100, plausibility)),
            sites=tuple(sites), causes=tuple(causes), composition=()))

    emit(f"Fmoc-{frag_text}", "产品", "Fmoc", dict(parent_comp),
         n_defects=0, plausibility=100, causes=("主峰",))

    # --- 截短 (Fmoc / free / Ac) -------------------------------------------
    for j in range(1, cycle):
        j_start = n - j
        j_text = "-".join(model.main_chain[j_start:]) + (
            model.c_term_token or "-OH")
        if "Fmoc" in forms:
            emit(f"Fmoc-{j_text}", "Fmoc截短", "Fmoc",
                 _chain_comp(model, j_start, n, n_fmoc),
                 n_defects=1, plausibility=80,
                 sites=(_site_label(model, j_start - 1),),
                 causes=(f"脱保护不完全 (停在第 {j} cycle)",))
        if "free" in forms:
            emit(f"H-{j_text}", "游离截短", "free",
                 _chain_comp(model, j_start, n, None),
                 n_defects=1, plausibility=72,
                 sites=(_site_label(model, j_start - 1),),
                 causes=(f"偶联失败未封端 (停在第 {j} cycle)",))
        if "Ac" in forms and j in capped:
            emit(f"Ac-{j_text}", "Ac截短", "Ac",
                 _chain_comp(model, j_start, n, n_ac),
                 n_defects=1, plausibility=70,
                 sites=(_site_label(model, j_start - 1),),
                 causes=(f"偶联失败后封端 (停在第 {j} cycle)",))

    # --- 缺失 (含二肽块) ----------------------------------------------------
    max_del = _reduce_k(len(fragment), max_del, max_combinations)
    if max_del < max(0, min(int(max_deletions), 4)):
        notes.append(f"缺失组合数过大, K 自动降为 {max_del}")
    positions = list(range(start, n))
    # 预计算每个位置的残基+侧链质量/碳数, 组合枚举里只做标量加法
    res_mass: List[float] = []
    res_carbon: List[int] = []
    aa_mass: List[float] = []
    aa_carbon: List[int] = []
    for idx in range(n):
        comp = _clean_comp(_residue_comp(model, idx))
        res_mass.append(_comp_mass(comp))
        res_carbon.append(carbon_count(comp))
        aa = _clean_comp(_aa_comp(model.main_chain[idx]))
        aa_mass.append(_comp_mass(aa))
        aa_carbon.append(carbon_count(aa))
    block_sets = set()
    for block in blocks:
        for pos in _block_positions(model.main_chain, block):
            if all(start <= i < n for i in pos):
                block_sets.add(tuple(pos))
    for size in range(1, max_del + 1):
        for combo in itertools.combinations(positions, size):
            loss_m = sum(res_mass[i] for i in combo)
            loss_c = sum(res_carbon[i] for i in combo)
            is_block = combo in block_sets
            names = ", ".join(model.main_chain[i] for i in combo)
            sites = ((_site_label(model, combo[0]),) if size == 1 else ())
            emit_quick("-" + names, "缺失(二肽块)" if is_block else "缺失",
                       "Fmoc", parent_mass - loss_m, parent_carbon - loss_c,
                       n_defects=size,
                       plausibility=(75 if is_block
                                     else max(35, 65 - 10 * (size - 1))),
                       sites=sites,
                       causes=("二肽块缺失" if is_block else "缺失",))

    # --- endo (同一残基相邻重复; 不同位置各一次) -----------------------------
    endo = _reduce_k(len(fragment), endo, max_combinations)
    for size in range(1, endo + 1):
        for combo in itertools.combinations(positions, size):
            add_m = sum(aa_mass[i] for i in combo)
            add_c = sum(aa_carbon[i] for i in combo)
            names = ", ".join(model.main_chain[i] for i in combo)
            sites = ((_site_label(model, combo[0]),) if size == 1 else ())
            emit_quick("+" + names, "endo(相邻重复)", "Fmoc",
                       parent_mass + add_m, parent_carbon + add_c,
                       n_defects=size, plausibility=60 - 10 * (size - 1),
                       sites=sites, causes=("相邻重复插入",))

    # --- DKP ---------------------------------------------------------------
    if dkp:
        for i in range(start, n - 1):
            comp: Dict[str, float] = {}
            _comp_add(comp, _residue_comp(model, i))
            _comp_add(comp, _residue_comp(model, i + 1))
            name = f"DKP({model.main_chain[i]}-{model.main_chain[i + 1]})"
            emit(name, "DKP", "DKP", comp,
                 n_defects=1, plausibility=55,
                 sites=(_site_label(model, i), _site_label(model, i + 1)),
                 causes=("二酮哌嗪 (二肽环化)",))

    # --- 侧链保护基残留 (只作用于主峰) --------------------------------------
    products: Dict[str, Dict[str, object]] = {}
    for idx in range(start, n):
        residue = model.main_chain[idx]
        label = _site_label(model, idx)
        tokens = _tokens_for(model, idx, auto_protection)
        if residue in _OH_RESIDUES:
            _add_product(products, "tBu residue", label)
        for tok in tokens:
            if tok == "Boc":
                _add_product(products,
                             "Boc deprotection incomplete (+CO2 carbamate)",
                             label)
                _add_product(products, "tBu residue", label)
            elif tok == "Pbf":
                _add_product(products, "Pbf residue", label)
                _add_product(products, "Sulfonation (+SO3)", label)
            elif tok not in ("tBu", "Free"):
                name = protection_residue_name(tok)
                _add_product(products, name, label, token=tok)
    for name, info in products.items():
        comp = dict(parent_comp)
        _comp_add(comp, info["comp"])
        emit(name, "侧链残留", "Fmoc", comp,
             n_defects=1,
             plausibility=int(info["plausibility"]),
             sites=tuple(info["sites"]),
             causes=(f"{name} 残留",))

    if not entries:
        raise ValueError("没有生成任何库条目")

    # --- 去重: 同质量 + 同形态合并成因 --------------------------------------
    merged: Dict[Tuple[float, str], ImpurityEntry] = {}
    for entry in entries:
        # 3 位小数分组: 快速路径的标量质量与 composition 质量可能差 0.0001,
        # 0.001 Da 在 0.02 Da 容差内不可区分, 合并后才能把 -Ser 与截短条目并成一条.
        key = (round(entry.mass, 3), entry.form)
        old = merged.get(key)
        if old is None:
            merged[key] = entry
            continue
        causes = tuple(sorted(set(old.causes) | set(entry.causes)))
        sites = tuple(sorted(set(old.sites) | set(entry.sites)))
        base = old if old.plausibility >= entry.plausibility else entry
        merged[key] = replace(
            base, causes=causes, sites=sites,
            n_defects=min(old.n_defects, entry.n_defects),
            plausibility=max(old.plausibility, entry.plausibility))

    ordered = sorted(merged.values(), key=lambda e: (e.mass, e.form))
    return ReverseLibrary(
        sequence=sequence, clean_sequence=clean, fio_cycle=cycle,
        fragment=fragment, parent_mass=parent_mass,
        parent_carbon=parent_carbon,
        entries=tuple(ordered),
        masses=tuple(e.mass for e in ordered),
        notes=tuple(notes),
    )


def _tokens_for(model: SequenceModel, idx: int,
                auto: bool) -> Tuple[str, ...]:
    explicit = model.side_protection.get(idx, ())
    toks = tuple(t for t, _m in explicit if t != FREE_SIDE_CHAIN)
    if toks:
        return toks
    if any(t == FREE_SIDE_CHAIN for t, _m in explicit):
        return ()
    if not auto:
        return ()
    token = DEFAULT_SIDE_PROTECTION.get(model.main_chain[idx])
    return (token,) if token else ()


_PRODUCT_PLAUSIBILITY = {
    "tBu residue": 60,
    "Boc deprotection incomplete (+CO2 carbamate)": 65,
    "Pbf residue": 55,
    "Sulfonation (+SO3)": 55,
}


def _add_product(products: Dict[str, Dict[str, object]], name: str,
                 label: str, token: Optional[str] = None) -> None:
    if name in products:
        products[name]["sites"].append(label)
        return
    if name in _REVERSE_PRODUCTS:
        comp = dict(_REVERSE_PRODUCTS[name]["comp"])
        plaus = _PRODUCT_PLAUSIBILITY.get(name, 55)
    else:
        comp = _mod_comp(token or name)
        if comp is None:
            return
        plaus = 50
    products[name] = {"comp": comp, "sites": [label],
                      "plausibility": plaus}


# ---------------------------------------------------------------------------
# 匹配
# ---------------------------------------------------------------------------
def _adj_rank(adducts: Sequence[str]) -> Dict[str, int]:
    return {a: i for i, a in enumerate(adducts)}


def _validate_match_args(charges, tolerance_da, peak_basis, isotope_window,
                         charge_mode, adducts) -> None:
    if tolerance_da <= 0:
        raise ValueError(f"容差必须 > 0 (got {tolerance_da})")
    if peak_basis not in VALID_PEAK_BASIS:
        raise ValueError(f"peak_basis 必须是 {VALID_PEAK_BASIS}")
    if isotope_window < 0:
        raise ValueError(f"isotope_window 必须 >= 0 (got {isotope_window})")
    if charge_mode not in VALID_CHARGE_MODES:
        raise ValueError(f"charge_mode 必须是 {VALID_CHARGE_MODES}")
    if not charges:
        raise ValueError("charges 不能为空")
    for z in charges:
        if int(z) == 0:
            raise ValueError("电荷数不能为 0")
    for a in adducts:
        if a not in ADDUCT_MASSES:
            raise ValueError(
                f"不支持的加合物: {a!r} (可选 {tuple(ADDUCT_MASSES)})")


def _isotopologue_lists(library: ReverseLibrary, peak_basis: str,
                        window: int) -> Dict[int, Tuple[tuple, tuple]]:
    """offset → (masses, rows); rows = (mass+shift, entry, shift, rank)."""
    out: Dict[int, Tuple[tuple, tuple]] = {}
    offsets = (0,) if peak_basis == "mono" else tuple(
        range(-window, window + 1))
    for off in offsets:
        rows = []
        for entry in library.entries:
            if peak_basis == "mono":
                shift = 0.0
            else:
                k = apex_index(entry.carbon) + off
                if k < 0:
                    continue
                shift = k * C13_SHIFT
            rows.append((round(entry.mass + shift, 4), entry, shift,
                         abs(off)))
        rows.sort(key=lambda row: row[0])
        out[off] = (tuple(row[0] for row in rows), tuple(rows))
    return out


def match_peaks(library: ReverseLibrary, peaks: Sequence[Peak], *,
                charges: Sequence[int] = (1, 2, 3, 4, 5),
                tolerance_da: float = 0.02,
                peak_basis: str = "apex",
                isotope_window: int = 1,
                charge_mode: str = "hint_then_all",
                adducts: Sequence[str] = ("H", "Na", "K"),
                max_results_per_peak: Optional[int] = None) -> MatchResult:
    """把峰表和库做匹配. 返回 MatchResult (matches + unmatched + notes)."""
    _validate_match_args(charges, tolerance_da, peak_basis, isotope_window,
                         charge_mode, adducts)
    charges = tuple(int(z) for z in charges)
    adducts = tuple(adducts)
    ad_rank = _adj_rank(adducts)
    iso = _isotopologue_lists(library, peak_basis, isotope_window)
    result = MatchResult(notes=list(library.notes))

    for peak in peaks:
        hint = None
        if peak.charge is not None:
            try:
                z0 = int(peak.charge)
            except (TypeError, ValueError):
                z0 = 0
            hint = z0 if z0 > 0 else None

        if charge_mode == "all":
            groups = [charges]
        elif hint is None:
            # hint_only 且没有电荷提示 → 不做任何电荷尝试 (全部未解释)
            groups = [charges] if charge_mode == "hint_then_all" else [()]
        elif charge_mode == "hint_only":
            groups = [(hint,)]
        else:
            groups = [(hint,), charges]

        found: List[PeakMatch] = []
        for group in groups:
            for z in group:
                if z == 0:
                    continue
                tol_neutral = tolerance_da * abs(z) + 1e-6
                for adduct in adducts:
                    adm = ADDUCT_MASSES[adduct]
                    for off, (masses, rows) in iso.items():
                        target = z * peak.mz - z * adm
                        lo = bisect_left(masses, target - tol_neutral)
                        hi = bisect_right(masses, target + tol_neutral)
                        for idx in range(lo, hi):
                            mass_iso, entry, shift, rank = rows[idx]
                            mz_calc = (entry.mass + shift + z * adm) / z
                            err = peak.mz - mz_calc
                            if abs(err) > tolerance_da:
                                continue
                            mz_mono = (entry.mass + z * adm) / z
                            found.append(PeakMatch(
                                peak=peak, z=z, adduct=adduct,
                                isotope_rank=rank, shift=shift,
                                entry=entry, mz_calc=mz_calc,
                                mz_mono=mz_mono, error_da=err,
                                error_ppm=err / mz_calc * 1e6,
                                charge_flag=_charge_flag(hint, z,
                                                         charge_mode),
                            ))
            if found:
                break

        found.sort(key=lambda m: (m.isotope_rank, ad_rank[m.adduct],
                                  m.entry.n_defects, abs(m.error_da),
                                  -m.entry.plausibility))
        if max_results_per_peak is not None:
            found = found[:max_results_per_peak]
        if found:
            result.matches.extend(found)
        else:
            result.unmatched.append(peak)
    return result


def _charge_flag(hint: Optional[int], z: int, mode: str) -> str:
    if hint is None:
        return "inferred"
    if z == hint:
        return "given"
    return "opened"


# ---------------------------------------------------------------------------
# 峰表解析
# ---------------------------------------------------------------------------
def _opt_float(value: object) -> Optional[float]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError as e:
        raise ValueError(f"非法浮点数: {value!r}") from e


def _opt_int(value: object) -> Optional[int]:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        try:
            f = float(text)
        except ValueError as e:
            raise ValueError(f"非法整数: {value!r}") from e
        if not f.is_integer():
            raise ValueError(f"非整数: {value!r}")
        return int(f)


def _opt_charge(value: object) -> Optional[int]:
    """电荷列: 兼容仪器导出的 '2+' 写法."""
    if value is None:
        return None
    text = str(value).strip()
    if text.endswith("+"):
        text = text[:-1].strip()
    return _opt_int(text)


def parse_peak_text(text: str, *, max_peaks: int = 20000
                    ) -> Tuple[List[Peak], List[str]]:
    """解析粘贴的峰表.

    有表头: 按列名取 mz / charge / rrt / uv_pct / intensity / rt.
    无表头: 1 列 = mz; 2 列 = mz,charge; 4+ 列 = rrt,uv_pct,mz,charge[,intensity,rt].
    空行 / # 注释行跳过; 非法行收集到 errors, 不中断.
    """
    if not isinstance(text, str):
        raise ValueError("峰表必须是字符串")
    raw = [ln.strip() for ln in text.splitlines()
           if ln.strip() and not ln.lstrip().startswith("#")]
    if not raw:
        return [], []
    header: Optional[List[str]] = None
    first = raw[0].lower()
    if "mz" in first or "m/z" in first:
        header = [h.strip().lower().lstrip("﻿")
                  for h in _HEADER_RE.split(raw[0])]
        raw = raw[1:]

    peaks: List[Peak] = []
    errors: List[str] = []
    for line_no, line in enumerate(raw, 1):
        # 表头模式保留空 cell (rrt/intensity/rt 可留空); 无表头模式忽略空 cell
        raw_parts = [p.strip() for p in _HEADER_RE.split(line)]
        parts = [p for p in raw_parts if p]
        try:
            if header:
                row = dict(zip(header, raw_parts))
                mz_v = (row.get("mz") or row.get("m/z")
                        or row.get("obs_mz") or row.get("observed_mz")
                        or row.get("observed m/z") or row.get("obs m/z"))
                if not mz_v:
                    raise ValueError("缺少 mz 列")
                mz = float(mz_v)
                charge = _opt_charge(row.get("charge") or row.get("z"))
                rrt = _opt_float(row.get("rrt"))
                uv = _opt_float(row.get("uv_pct") or row.get("uv%"))
                inten = _opt_float(row.get("intensity") or row.get("int"))
                rt = _opt_float(row.get("rt")
                                or row.get("retention_time"))
            elif len(parts) == 1:
                mz, charge = float(parts[0]), None
                rrt = uv = inten = rt = None
            elif len(parts) == 2:
                mz, charge = float(parts[0]), _opt_charge(parts[1])
                rrt = uv = inten = rt = None
            elif len(parts) >= 4:
                rrt = _opt_float(parts[0])
                uv = _opt_float(parts[1])
                mz = float(parts[2])
                charge = _opt_charge(parts[3])
                inten = _opt_float(parts[4]) if len(parts) > 4 else None
                rt = _opt_float(parts[5]) if len(parts) > 5 else None
            else:
                raise ValueError("无表头时只支持 1 / 2 / 4+ 列")
            if mz <= 0:
                raise ValueError(f"mz 必须 > 0 (got {mz})")
            if charge is not None and charge <= 0:
                charge = None
            peaks.append(Peak(mz=mz, charge=charge, rrt=rrt, uv_pct=uv,
                              intensity=inten, rt=rt, index=len(peaks)))
        except (TypeError, ValueError) as e:
            errors.append(f"第 {line_no} 行: {e}")
        if len(peaks) >= max_peaks:
            break
    return peaks, errors


# ---------------------------------------------------------------------------
# 项目目录 (project.ini + peaks.csv)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ReverseProject:
    path: Path
    sample: str
    sequence: str
    fio_cycle: int
    max_deletions: int = 4
    endo_max: int = 2
    dkp: bool = True
    truncation_forms: str = "fmoc,free,ac"
    capped_cycles: str = ""
    auto_protection: bool = True
    tolerance_da: float = 0.02
    charge_mode: str = "hint_then_all"
    adducts: str = "H,Na,K"
    peak_basis: str = "apex"
    isotope_window: int = 1

    def build_library(self) -> ReverseLibrary:
        return build_library(
            self.sequence, self.fio_cycle,
            max_deletions=self.max_deletions,
            endo_max=self.endo_max,
            dkp=self.dkp,
            truncation_forms=self.truncation_forms,
            capped_cycles=self.capped_cycles,
            auto_protection=self.auto_protection,
        )


def _split_list(value: Optional[str]) -> Tuple[str, ...]:
    if not value:
        return ()
    return tuple(p.strip() for p in value.replace(";", ",").split(",")
                 if p.strip())


def load_project(path: Union[str, Path]
                 ) -> Tuple[ReverseProject, List[Peak], List[str]]:
    """读 project.ini + peaks.csv. 返回 (project, peaks, errors)."""
    from .importers import parse_csv

    p = Path(path)
    ini = p / "project.ini" if p.is_dir() else p
    if not ini.is_file():
        raise FileNotFoundError(f"找不到项目配置: {ini}")
    cp = configparser.ConfigParser()
    cp.read(ini, encoding="utf-8-sig")
    if "project" not in cp:
        raise ValueError(f"{ini} 缺少 [project] 段")
    sec = cp["project"]
    sequence = sec.get("sequence", "").strip()
    if not sequence:
        raise ValueError(f"{ini} 缺少 sequence")
    try:
        cycle = int(sec.get("fio_cycle", "").strip())
    except ValueError as e:
        raise ValueError(f"{ini} 的 fio_cycle 必须是整数") from e
    project = ReverseProject(
        path=ini.parent,
        sample=(sec.get("sample", "").strip() or ini.parent.name),
        sequence=sequence,
        fio_cycle=cycle,
        max_deletions=int(sec.get("max_deletions", "4")),
        endo_max=int(sec.get("endo_max", "2")),
        dkp=sec.getboolean("dkp", True),
        truncation_forms=sec.get("truncation_forms", "fmoc,free,ac").strip(),
        capped_cycles=sec.get("capped_cycles", "").strip(),
        auto_protection=sec.getboolean("auto_protection", True),
        tolerance_da=float(sec.get("tolerance_da", "0.02")),
        charge_mode=sec.get("charge_mode", "hint_then_all").strip().lower(),
        adducts=sec.get("adducts", "H,Na,K").strip(),
        peak_basis=sec.get("peak_basis", "apex").strip().lower(),
        isotope_window=int(sec.get("isotope_window", "1")),
    )

    peaks: List[Peak] = []
    errors: List[str] = []
    peaks_path = ini.parent / "peaks.csv"
    if peaks_path.is_file():
        for i, row in enumerate(parse_csv(str(peaks_path)), 1):
            try:
                mz = float(row.get("mz", ""))
                if mz <= 0:
                    raise ValueError(f"mz 必须 > 0 (got {mz})")
                charge = _opt_charge(row.get("charge"))
                if charge is not None and charge <= 0:
                    charge = None
                peaks.append(Peak(
                    mz=mz, charge=charge,
                    rrt=_opt_float(row.get("rrt")),
                    uv_pct=_opt_float(row.get("uv_pct")),
                    intensity=_opt_float(row.get("intensity")),
                    rt=_opt_float(row.get("rt")),
                    index=len(peaks),
                ))
            except (TypeError, ValueError) as e:
                errors.append(f"peaks.csv 第 {i} 行: {e}")
    return project, peaks, errors


def run_project(path: Union[str, Path]) -> MatchResult:
    """读项目目录 → 建库 → 匹配."""
    project, peaks, errors = load_project(path)
    library = project.build_library()
    result = match_peaks(
        library, peaks,
        tolerance_da=project.tolerance_da,
        peak_basis=project.peak_basis,
        isotope_window=project.isotope_window,
        charge_mode=project.charge_mode,
        adducts=_split_list(project.adducts) or ("H",),
    )
    # match_peaks 已把 library.notes 放进 result.notes; 这里只补 load 错误
    result.notes = errors + result.notes
    return result


# ---------------------------------------------------------------------------
# 导出
# ---------------------------------------------------------------------------
_CSV_COLUMNS = [
    "sample", "fio_cycle", "rrt", "uv_pct", "intensity", "rt",
    "mz_obs", "z", "mz_calc", "mz_mono", "error_da", "error_ppm",
    "form", "adduct", "apex_shift", "isotope_rank", "structure", "kind",
    "delta_vs_parent", "n_defects", "site", "plausibility",
    "charge_flag", "note",
]


def export_matches_csv(matches: Iterable[PeakMatch], path: Union[str, Path],
                       *, sample: str = "", fio_cycle: int = 0) -> Path:
    """把匹配结果写成 CSV (utf-8-sig, Excel 可直接打开)."""
    out = Path(path)
    rows = []
    for m in matches:
        rows.append({
            "sample": sample, "fio_cycle": fio_cycle,
            "rrt": m.peak.rrt, "uv_pct": m.peak.uv_pct,
            "intensity": m.peak.intensity, "rt": m.peak.rt,
            "mz_obs": m.peak.mz, "z": m.z,
            "mz_calc": round(m.mz_calc, 4),
            "mz_mono": round(m.mz_mono, 4),
            "error_da": round(m.error_da, 4),
            "error_ppm": round(m.error_ppm, 1),
            "form": m.entry.form, "adduct": m.adduct,
            "apex_shift": round(m.shift, 4),
            "isotope_rank": m.isotope_rank,
            "structure": m.entry.name, "kind": m.entry.kind,
            "delta_vs_parent": m.entry.delta,
            "n_defects": m.entry.n_defects,
            "site": ", ".join(m.entry.sites),
            "plausibility": m.entry.plausibility,
            "charge_flag": m.charge_flag,
            "note": "; ".join(m.entry.causes),
        })
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=_CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return out


_PROJECT_INI_TEMPLATE = """# FIO 反向比对项目 (v9.0)
# 用记事本编辑; 保存 UTF-8. 每行 key = value, 行首 # 为注释.
[project]
sample = {sample}
sequence = {sequence}
fio_cycle = {fio_cycle}
capped_cycles = {capped_cycles}
tolerance_da = {tolerance_da}
charge_mode = {charge_mode}
adducts = {adducts}
peak_basis = {peak_basis}
isotope_window = {isotope_window}
max_deletions = {max_deletions}
endo_max = {endo_max}
dkp = {dkp}
truncation_forms = fmoc,free,ac
"""

_PROJECT_README = """# FIO 反向比对项目

1. 把峰表填进 `peaks.csv` (每行 `mz,charge`; 或带表头
   `rrt,uv_pct,mz,charge,intensity,rt`)
2. GUI →「FIO 反向比对」→「载入项目...」选本目录
3. 或 `PYTHONPATH=src python -m tof.reverse <本目录>`
"""


def write_project_template(path: Union[str, Path], *,
                           sample: str = "", sequence: str = "",
                           fio_cycle: int = 1, capped_cycles: str = "",
                           tolerance_da: float = 0.02,
                           charge_mode: str = "hint_then_all",
                           adducts: str = "H,Na,K",
                           peak_basis: str = "apex",
                           isotope_window: int = 1,
                           max_deletions: int = 4,
                           endo_max: int = 2, dkp: bool = True) -> Path:
    """生成一个可被 ``load_project`` 读取的项目目录.

    写 project.ini + 空 peaks.csv + README.md; 目录不存在时自动创建.
    """
    if not isinstance(sequence, str) or not sequence.strip():
        raise ValueError("序列为空, 无法生成项目模板")
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    ini = _PROJECT_INI_TEMPLATE.format(
        sample=sample.strip() or p.name,
        sequence=sequence.strip(),
        fio_cycle=int(fio_cycle),
        capped_cycles=capped_cycles.strip(),
        tolerance_da=float(tolerance_da),
        charge_mode=charge_mode.strip(),
        adducts=adducts.strip(),
        peak_basis=peak_basis.strip(),
        isotope_window=int(isotope_window),
        max_deletions=int(max_deletions),
        endo_max=int(endo_max),
        dkp="true" if dkp else "false",
    )
    (p / "project.ini").write_text(ini, encoding="utf-8")
    (p / "peaks.csv").write_text(
        "rrt,uv_pct,mz,charge,intensity,rt\n", encoding="utf-8")
    (p / "README.md").write_text(_PROJECT_README, encoding="utf-8")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    """批量跑项目目录: python -m tof.reverse <项目目录> [...]."""
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print("用法: python -m tof.reverse <项目目录> [更多目录...]\n"
              "每个目录需含 project.ini + peaks.csv; "
              "输出 reverse_results.csv")
        return 0 if args else 2
    failed = 0
    for arg in args:
        try:
            project, peaks, _ = load_project(arg)
            result = run_project(arg)
            out = project.path / "reverse_results.csv"
            export_matches_csv(result.matches, out,
                               sample=project.sample,
                               fio_cycle=project.fio_cycle)
            print(f"[{project.sample}] {len(peaks)} 峰 → "
                  f"{len(result.matches)} 匹配 / "
                  f"{len(result.unmatched)} 未解释 → {out}")
            for note in result.notes:
                print(f"  note: {note}")
        except (KeyboardInterrupt, SystemExit):
            raise
        except Exception as e:
            failed += 1
            print(f"[FAIL] {arg}: {type(e).__name__}: {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
