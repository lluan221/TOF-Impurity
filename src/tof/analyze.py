"""核心分析: dataclass / combo 候选生成 / analyze 主函数.

公开 API: ``analyze``, ``MatchCandidate``, ``AnalysisResult``,
``_PEPTIDE_VOCAB``, ``_parse_sequence_view``, ``_sequence_aa_set``,
``_sequence_aa_counts``, ``_sequence_ordered_components``,
``_modification_allowed``, ``_peptide_allowed``, ``_candidate_component_count``,
``_gen_combo_single_aa_mod``, ``_gen_combo_peptide_mod``,
``_gen_combo_multi_mod``, ``_gen_combo_two_aa``, ``_gen_combo_peptide_two_mods``,
``_gen_combo_multi_loss`` (v4.7), ``_gen_combo_insertion`` (v4.9).
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple, Union

from .constants import DEFAULT_TOLERANCE
from .modifications import (
    ALL_MODIFICATIONS,
    MODIFICATION_APPLIES_TO,
    N_TERM_PREFIXES,
)
from .parse import parse_complex_sequence
from .peptides import PEPTIDE_DBS
from .residues import AA_1TO3, AMINO_ACID_RESIDUE, NONSTD_RESIDUE
from .sequence import compute_neutral_mass

VALID_COMBO_MODES = ("off", "single", "mixed", "aggressive", "multi_loss")


@dataclass
class MatchCandidate:
    """单个杂质匹配候选."""
    name: str
    description: str
    mass_delta: float
    deviation: float
    category: str
    matched: bool

    def __post_init__(self) -> None:
        self.mass_delta = round(float(self.mass_delta), 4)
        self.deviation = round(float(self.deviation), 4)


def _emit_match(out, *, name: str, description: str,
                mass_delta: float, delta_m: float, category: str,
                eff_tol: Optional[float] = None) -> None:
    """append MatchCandidate (mass_delta/deviation 由 __post_init__ 自动 round 到 4 位).

    eff_tol 不传 → matched=True (combo 路径, 调用方已预过滤).
    eff_tol 传了  → matched 由 |delta_m - mass_delta| <= eff_tol 自动决定 (inline 路径).
    """
    if eff_tol is not None:
        matched = abs(delta_m - mass_delta) <= eff_tol
    else:
        matched = True
    out.append(MatchCandidate(
        name=name, description=description,
        mass_delta=mass_delta,
        deviation=delta_m - mass_delta,
        category=category, matched=matched,
    ))


@dataclass
class AnalysisResult:
    """完整分析结果."""
    theoretical_mass: float
    observed_mz: float
    charge: int
    observed_neutral: float
    delta_m: float
    tolerance_da: float
    tolerance_ppm: Optional[float]
    candidates: List[MatchCandidate] = field(default_factory=list)
    matched_count: int = 0
    summary: str = ""
    sequence: str = ""

    def matched(self) -> List[MatchCandidate]:
        return [c for c in self.candidates if c.matched]

    def unmatched(self) -> List[MatchCandidate]:
        return [c for c in self.candidates if not c.matched]


# ------------------------------------------------------------
# 序列感知过滤辅助
# ------------------------------------------------------------

_PEPTIDE_VOCAB = set(AMINO_ACID_RESIDUE) | set(NONSTD_RESIDUE)
_PEPTIDE_VOCAB_SORTED = sorted(_PEPTIDE_VOCAB, key=len, reverse=True)


def _peptide_components(peptide: str) -> Tuple[str, ...]:
    """把 PEPTIDE_DBS 的 key (e.g. 'AlaTrpLeuGly') 拆为 3-letter AA 元组."""
    components: List[str] = []
    s = peptide
    while s:
        matched = False
        for v in _PEPTIDE_VOCAB_SORTED:
            if s.startswith(v):
                components.append(v)
                s = s[len(v):]
                matched = True
                break
        if not matched:
            components.append(s[0])
            s = s[1:]
    return tuple(components)


def _sequence_aa_set(sequence: Optional[str]) -> Optional[Set[str]]:
    """从序列提取 3-letter AA 集合. None/空/解析失败 → None (不过滤)."""
    view = _parse_sequence_view(sequence)
    return view.aa_set if view else None


def _sequence_aa_counts(sequence: Optional[str]) -> Optional[dict]:
    """从序列提取 3-letter AA 在主链中的出现次数 (用于缺失数量约束).
    None/纯分子量/解析失败 → None (不约束缺失数量, 只生成 -1X)."""
    view = _parse_sequence_view(sequence)
    return view.aa_counts if view else None


def _sequence_ordered_components(sequence: Optional[str]) -> Optional[Tuple[str, ...]]:
    """从序列提取主链 AA 的有序元组 (用于截断模式的 N/C 端位置).
    None/空/纯分子量/解析失败 → None (调用方走 subset 兜底)."""
    view = _parse_sequence_view(sequence)
    return view.ordered if view else None


@dataclass(frozen=True)
class SequenceView:
    """序列的 3 种解析视图, 共享同一次解析结果 (analyze 内部优化).

    任一字段可能为 None (纯分子量 / 解析失败 / 空).
    """
    aa_set: Optional[Set[str]] = None            # 主链+侧链 (去重), _modification_allowed 用
    aa_counts: Optional[Dict[str, int]] = None   # 主链 AA 出现次数, 缺失数量约束用
    ordered: Optional[Tuple[str, ...]] = None    # 主链 AA 有序元组, 截断模式用


def _parse_sequence_view(sequence: Optional[str]) -> Optional[SequenceView]:
    """从序列字符串一次性提取 aa_set / aa_counts / ordered 三个视图.

    None / 空 / 纯分子量 / 解析失败 → None (调用方走"不过滤"路径).

    支持三种输入格式:
        - 1-letter: "GAG" → ordered=(Gly,Ala,Gly)
        - 3-letter: "CitAla" → _peptide_components 拆
        - 复杂序列: "H-Tyr(Boc)-Leu-OH" → parse_complex_sequence
    """
    if not sequence or not sequence.strip():
        return None
    s = sequence.strip()

    # 纯分子量 → 不过滤
    try:
        float(s)
        return None
    except ValueError:
        pass

    # 复杂序列 (含 - 或 ()
    if '-' in s or '(' in s:
        try:
            cs = parse_complex_sequence(s)
            if not cs.main_chain:
                return None
            ordered = tuple(cs.main_chain)
            aa_counts: Dict[str, int] = {}
            for aa in cs.main_chain:
                aa_counts[aa] = aa_counts.get(aa, 0) + 1
            aa_set: Set[str] = set(cs.main_chain)
            for side_chain in cs.side_chains.values():
                for aa in side_chain:
                    aa_set.add(aa)
            return SequenceView(aa_set=aa_set, aa_counts=aa_counts, ordered=ordered)
        except (ValueError, KeyError, IndexError):
            return None

    # 1-letter
    if all(c in AA_1TO3 for c in s):
        ordered = tuple(AA_1TO3[c] for c in s)
        aa_counts = {}
        for aa in ordered:
            aa_counts[aa] = aa_counts.get(aa, 0) + 1
        return SequenceView(
            aa_set=set(ordered),
            aa_counts=aa_counts,
            ordered=ordered,
        )

    # 3-letter 拼接
    try:
        comps = _peptide_components(s)
        if all(c in _PEPTIDE_VOCAB for c in comps):
            aa_counts = {}
            for c in comps:
                aa_counts[c] = aa_counts.get(c, 0) + 1
            return SequenceView(
                aa_set=set(comps),
                aa_counts=aa_counts,
                ordered=tuple(comps),
            )
        return None
    except (ValueError, KeyError, IndexError):
        return None


def _modification_allowed(name: str, cat: str, seq_aa_set: Optional[Set[str]]) -> bool:
    """判断修饰在序列上下文中是否可用."""
    if seq_aa_set is None:
        return True
    if cat in ("N-端", "C-端"):
        return True
    applies_to = MODIFICATION_APPLIES_TO.get(name, [])
    if not applies_to:
        return True
    return bool(set(applies_to) & seq_aa_set)


def _peptide_allowed(peptide: str, seq_aa_set: Optional[Set[str]]) -> bool:
    """判断肽 (PEPTIDE_DBS key) 是否全部由序列 AA 组成."""
    if seq_aa_set is None:
        return True
    return all(aa in seq_aa_set for aa in _peptide_components(peptide))


def _clamp_int(value, *, default, lo, hi):
    """int() + clamp 到 [lo, hi]. value=None → default → clamp."""
    if value is None:
        value = default
    return max(lo, min(hi, int(value)))


def _ensure_mode(value, default, valid, param_name):
    """校验枚举值. None → default; 不在 valid → ValueError; 否则原样返回."""
    if value is None:
        return default
    if value not in valid:
        raise ValueError(f"{param_name} 必须是 {valid}, got {value!r}")
    return value


def _candidate_component_count(c: MatchCandidate) -> int:
    """按语义返回候选的组分数 (1 / 2 / 3), 用于排序."""
    if not c.category.startswith("组合"):
        return 1
    return c.name.count(" + ") + 1


# ------------------------------------------------------------
# Combo 候选生成器 (匹配到的才返回, 否则候选数爆炸)
# ------------------------------------------------------------

def _gen_combo_single_aa_mod(delta_m: float, eff_tol: float,
                             seq_aa_set: Optional[Set[str]] = None) -> List[MatchCandidate]:
    """1 单 AA ± + 1 修饰."""
    out: List[MatchCandidate] = []
    aa_items = [(a, m) for a, m in AMINO_ACID_RESIDUE.items()
                if seq_aa_set is None or a in seq_aa_set]
    mod_items = [(n, v) for n, v in ALL_MODIFICATIONS.items()
                 if _modification_allowed(n, v[1], seq_aa_set)]
    for aa, mass in aa_items:
        for aa_dir, aa_delta in ((f"+{aa}", mass), (f"-{aa}", -mass)):
            for mod_name, (mod_mass, _) in mod_items:
                combined = aa_delta + mod_mass
                if abs(delta_m - combined) <= eff_tol:
                    _emit_match(out, name=f"{aa_dir} + {mod_name}",
                                description=f"组合: {aa_dir} 同时伴随 {mod_name}",
                                mass_delta=combined, delta_m=delta_m,
                                category="组合修饰")
    return out


def _gen_combo_peptide_mod(delta_m: float, eff_tol: float,
                           seq_aa_set: Optional[Set[str]] = None) -> List[MatchCandidate]:
    """肽 (2/3/4 残基) ± + 1 修饰."""
    out: List[MatchCandidate] = []
    mod_items = [(n, v) for n, v in ALL_MODIFICATIONS.items()
                 if _modification_allowed(n, v[1], seq_aa_set)]
    for n in (2, 3, 4):
        for pep, pep_mass in PEPTIDE_DBS[n].items():
            if not _peptide_allowed(pep, seq_aa_set):
                continue
            pep_3letter = ", ".join(_peptide_components(pep))
            for pep_dir, pep_delta in (
                (f"+{pep_3letter}", pep_mass),
                (f"-{pep_3letter}", -pep_mass),
            ):
                for mod_name, (mod_mass, _) in mod_items:
                    combined = pep_delta + mod_mass
                    if abs(delta_m - combined) <= eff_tol:
                        _emit_match(out, name=f"{pep_dir} + {mod_name}",
                                    description=f"组合: {pep_dir} 同时伴随 {mod_name}",
                                    mass_delta=combined, delta_m=delta_m,
                                    category="组合修饰")
    return out


def _gen_combo_multi_mod(delta_m: float, eff_tol: float,
                         max_mods: int = 2,
                         seq_aa_set: Optional[Set[str]] = None) -> List[MatchCandidate]:
    """2~max_mods 个修饰组合 (无序, 不同修饰)."""
    out: List[MatchCandidate] = []
    mod_items = [(n, v) for n, v in ALL_MODIFICATIONS.items()
                 if _modification_allowed(n, v[1], seq_aa_set)]

    for k in range(2, max_mods + 1):
        for combo in itertools.combinations(mod_items, k):
            names = [n for n, _ in combo]
            combined = sum(m for _, (m, _) in combo)
            if abs(delta_m - combined) <= eff_tol:
                _emit_match(out, name=" + ".join(names),
                            description=f"组合: {' + '.join(names)}",
                            mass_delta=combined, delta_m=delta_m,
                            category="组合修饰-多修饰")
    return out


def _gen_combo_two_aa(delta_m: float, eff_tol: float,
                      seq_aa_set: Optional[Set[str]] = None) -> List[MatchCandidate]:
    """2 单 AA 异号组合, 标签 "-丢失 +获得" 顺序."""
    out: List[MatchCandidate] = []
    aa_items = [(a, m) for a, m in AMINO_ACID_RESIDUE.items()
                if seq_aa_set is None or a in seq_aa_set]
    for i, (a1, m1) in enumerate(aa_items):
        for a2, m2 in aa_items[i + 1:]:
            for lost_aa, lost_m, gained_aa, gained_m in (
                (a1, m1, a2, m2),
                (a2, m2, a1, m1),
            ):
                net_delta = gained_m - lost_m
                if abs(delta_m - net_delta) <= eff_tol:
                    _emit_match(out, name=f"-{lost_aa} +{gained_aa}",
                                description=f"组合: 丢失 {lost_aa} 获得 {gained_aa}",
                                mass_delta=net_delta, delta_m=delta_m,
                                category="组合修饰-双AA")
    return out


def _gen_combo_peptide_two_mods(delta_m: float, eff_tol: float,
                                seq_aa_set: Optional[Set[str]] = None) -> List[MatchCandidate]:
    """肽 ± + 2 修饰 (aggressive). 跳过 4 肽 (组合爆炸)."""
    out: List[MatchCandidate] = []
    mod_items = [(n, v) for n, v in ALL_MODIFICATIONS.items()
                 if _modification_allowed(n, v[1], seq_aa_set)]
    if len(mod_items) < 2:
        return out

    for n_pep in (2, 3):
        for pep, pep_mass in PEPTIDE_DBS[n_pep].items():
            if not _peptide_allowed(pep, seq_aa_set):
                continue
            pep_3letter = ", ".join(_peptide_components(pep))
            for pep_dir, pep_delta in (
                (f"+{pep_3letter}", pep_mass),
                (f"-{pep_3letter}", -pep_mass),
            ):
                need_lo = delta_m - pep_delta - eff_tol
                need_hi = delta_m - pep_delta + eff_tol
                for (n1, (m1, _)), (n2, (m2, _)) in itertools.combinations(mod_items, 2):
                    mod_sum = m1 + m2
                    if mod_sum < need_lo or mod_sum > need_hi:
                        continue
                    _emit_match(out, name=f"{pep_dir} + {n1} + {n2}",
                                description=f"组合: {pep_dir} 同时伴随 {n1} 和 {n2}",
                                mass_delta=pep_delta + mod_sum, delta_m=delta_m,
                                category="组合修饰")
    return out


# ------------------------------------------------------------
# v4.7: 多 AA 缺失 (可选 + 多修饰)
# ------------------------------------------------------------

def _enum_truncation_losses(loss_count: int,
                             seq_ordered: Optional[Tuple[str, ...]],
                             seq_aa_set: Optional[Set[str]],
                             mass_lookup: Dict[str, float]
                             ) -> List[Tuple[str, float]]:
    """截断模式: N 端 / C 端连续 loss_count 个 AA (按序列位置).

    Args:
        seq_ordered: 主链 AA 的有序元组 (None → fallback 到 subset).
        seq_aa_set: 主链 AA 集合 (用于过滤主链里没的 AA).
        mass_lookup: 3-letter AA → 残基质量 (主+非标合并, 用于算质量).

    Returns:
        [(name_str, mass_sum), ...]. N 端 / C 端各一份; N>seq_len 跳过该端.
    """
    out: List[Tuple[str, float]] = []
    if not seq_ordered:
        return out
    seq_len = len(seq_ordered)
    if loss_count < 1 or loss_count > seq_len:
        return out

    def _slice_and_sum(components: Tuple[str, ...]) -> Optional[Tuple[str, float]]:
        """切片 → 拼名 + 求和. 任一 AA 不在主链/查不到质量则返回 None."""
        if not components:
            return None
        for aa in components:
            if seq_aa_set is not None and aa not in seq_aa_set:
                return None
            if aa not in mass_lookup:
                return None
        name = ", ".join(components)
        mass = sum(mass_lookup[aa] for aa in components)
        return (name, mass)

    nterm = _slice_and_sum(seq_ordered[:loss_count])
    if nterm:
        out.append(nterm)
    if loss_count < seq_len:  # N==seq_len 时 N 端 = C 端, 避免重复
        cterm = _slice_and_sum(seq_ordered[-loss_count:])
        if cterm:
            out.append(cterm)
    return out


def _enum_subset_losses(loss_count: int,
                         aa_items: List[Tuple[str, float]]
                         ) -> List[Tuple[str, float]]:
    """任意子集模式: 从 aa_items 选 loss_count 个不同 AA 的所有组合."""
    out: List[Tuple[str, float]] = []
    if loss_count < 1 or loss_count > len(aa_items):
        return out
    for combo in itertools.combinations(aa_items, loss_count):
        name = ", ".join(aa for aa, _ in combo)
        mass = sum(m for _, m in combo)
        out.append((name, mass))
    return out


def _gen_combo_multi_loss(delta_m: float, eff_tol: float,
                          loss_count: int = 2,
                          loss_mode: str = "truncation",
                          mod_count: int = 0,
                          seq_aa_counts: Optional[Dict[str, int]] = None,
                          seq_aa_set: Optional[Set[str]] = None,
                          seq_ordered: Optional[Tuple[str, ...]] = None,
                          ) -> List[MatchCandidate]:
    """多 AA 缺失 (可选 + 多修饰) 组合候选 (v4.7).

    Args:
        loss_mode: "truncation" (N/C 端连续) | "subset" (任意子集).
        loss_count: 缺失 AA 数 (1..6, 调用方负责 clamp).
        mod_count: 附加修饰数 (0..3). 0 = 纯缺失.
        seq_ordered: 主链 AA 的有序元组 (v4.7: 给 truncation 用).
    """
    out: List[MatchCandidate] = []
    # 主+非标合并质量表 (subset 模式用全表, truncation 模式只取主链里的 AA)
    mass_lookup: Dict[str, float] = {**AMINO_ACID_RESIDUE, **NONSTD_RESIDUE}
    aa_items = [(a, m) for a, m in mass_lookup.items()
                if seq_aa_set is None or a in seq_aa_set]
    if not aa_items:
        return out

    # 1. 枚举 loss 组合
    if loss_mode == "truncation":
        losses = _enum_truncation_losses(
            loss_count, seq_ordered, seq_aa_set, mass_lookup)
    elif loss_mode == "subset":
        losses = _enum_subset_losses(loss_count, aa_items)
    else:
        return out  # 非法 loss_mode 静默忽略

    # 2. 枚举修饰组合 (K=0 时只有 1 个空组合)
    mod_items = [(n, v) for n, v in ALL_MODIFICATIONS.items()
                 if _modification_allowed(n, v[1], seq_aa_set)]
    mod_combos: List[Tuple[str, float]] = [("", 0.0)]
    if mod_count >= 1:
        for k in range(1, min(mod_count, len(mod_items)) + 1):
            for combo in itertools.combinations(mod_items, k):
                name = " + ".join(n for n, _ in combo)
                mass = sum(m for _, (m, _) in combo)
                mod_combos.append((name, mass))

    # 3. 双层循环, 命中检查
    cat = "组合修饰-多缺失" if mod_count == 0 else "组合修饰-多缺失+多修饰"
    for loss_name, loss_mass in losses:
        for mod_name, mod_mass in mod_combos:
            combined = mod_mass - loss_mass
            dev = delta_m - combined
            if abs(dev) <= eff_tol:
                if mod_name:
                    full_name = f"-{loss_name} + {mod_name}"
                    desc = f"组合: 缺失 {loss_count} 个 AA ({loss_name}) 同时伴随 {mod_name}"
                else:
                    full_name = f"-{loss_name}"
                    desc = f"组合: 缺失 {loss_count} 个 AA ({loss_name})"
                _emit_match(out, name=full_name, description=desc,
                            mass_delta=combined, delta_m=delta_m,
                            category=cat)
    return out


# ------------------------------------------------------------
# v4.9: 多 AA 插入 (subset 模式, 正向)
# ------------------------------------------------------------

def _gen_combo_insertion(delta_m: float, eff_tol: float,
                         loss_count: int = 1,
                         seq_aa_set: Optional[Set[str]] = None,
                         seq_ordered: Optional[Tuple[str, ...]] = None,
                         ) -> List[MatchCandidate]:
    """多 AA 插入候选 (正向子集). 与 _gen_combo_multi_loss(loss_mode='subset') 对称, 但符号反向.

    Args:
        loss_count: 插入 AA 数 (1..5, 调用方负责 clamp).
        seq_ordered: 主链 AA 的有序元组 (None → 返回空 list).

    Returns:
        K 个 AA 子集的正向插入候选 (`+Gly`, `+Gly+Ala` 等).
    """
    out: List[MatchCandidate] = []
    if not seq_ordered:
        return out
    if loss_count < 1 or loss_count > len(seq_ordered):
        return out
    mass_lookup: Dict[str, float] = {**AMINO_ACID_RESIDUE, **NONSTD_RESIDUE}
    if seq_aa_set is not None:
        items = [(i, a) for i, a in enumerate(seq_ordered)
                 if a in seq_aa_set and a in mass_lookup]
    else:
        items = [(i, a) for i, a in enumerate(seq_ordered)
                 if a in mass_lookup]
    if len(items) < loss_count:
        return out
    # 子集位置 (itertools.combinations 按位置去重, 不重复同一位置)
    for combo in itertools.combinations(items, loss_count):
        names = [a for _, a in combo]
        mass = sum(mass_lookup[a] for _, a in combo)
        dev = delta_m - mass
        if abs(delta_m - mass) <= eff_tol:
            name_str = ", ".join(names)
            _emit_match(out, name=f"+{name_str}",
                        description=f"组合: 插入 {loss_count} 个 AA ({name_str})",
                        mass_delta=mass, delta_m=delta_m,
                        category="组合修饰-多插入")
    return out


# ------------------------------------------------------------
# analyze 主入口
# ------------------------------------------------------------

def analyze(theoretical_mass: float,
            observed_mz: float,
            charge: Union[int, str] = 1,
            tolerance_da: float = DEFAULT_TOLERANCE,
            tolerance_ppm: Optional[float] = None,
            sequence: Optional[str] = None,
            search_combinations: Optional[Union[bool, str]] = None,
            use_unimod: bool = False,
            combo_mode: Optional[str] = None,
            # v4.8: 组合搜索 flags (替代 v4.7 combo_mode). 都为 None → 用 combo_mode 映射.
            search_single_aa_mod: Optional[bool] = None,
            search_peptide_mod: Optional[bool] = None,
            search_multi_mod_k2: Optional[bool] = None,
            search_multi_mod_k3: Optional[bool] = None,
            search_two_aa: Optional[bool] = None,
            search_peptide_two_mods: Optional[bool] = None,
            search_multi_loss: Optional[bool] = None,
            # multi_loss 专属参数:
            loss_count: Optional[int] = None,
            loss_mode: Optional[str] = None,
            mod_count: Optional[int] = None,
            # v4.9: 化学意义重组后的新参数 (与 7 flag 并存, 任一非 None 即生效)
            search_aa_loss: Optional[bool] = None,
            aa_loss_count: int = 1,
            aa_loss_mode: str = "subset",
            search_aa_insertion: Optional[bool] = None,
            aa_insertion_count: int = 1,
            search_byproduct: Optional[bool] = None,
            byproduct_max_count: int = 1) -> AnalysisResult:
    """质谱杂质分析.

    Args:
        combo_mode: 旧参数 (v4.7), "off"/"single"/"mixed"/"aggressive"/"multi_loss".
                    v4.8 起推荐用下方 7 个独立 flag; 同时传则 flag 优先.
        search_single_aa_mod:    启用 1AA × 1修饰 组合 (默认 True).
        search_peptide_mod:      启用 多肽段 (2/3/4肽) 插入/缺失 组合.
        search_multi_mod_k2:     启用 K=2 修饰组合 (1AA + 2修饰).
        search_multi_mod_k3:     启用 K=3 修饰组合.
        search_two_aa:           启用 双 AA 组合 (-AA1-AA2).
        search_peptide_two_mods: 启用 多肽段 + 2修饰 组合.
        search_multi_loss:       启用 多 AA 缺失 (+ 可选 多修饰) 组合.
        loss_count: 缺失 AA 数 1..6 (仅 search_multi_loss=True 时生效, 默认 2).
        loss_mode:  "truncation" | "subset" (仅 search_multi_loss=True 时生效).
        mod_count:  附加修饰数 0..3 (仅 search_multi_loss=True 时生效, 默认 0).
        search_combinations: 旧参数, 等价映射到 combo_mode (向后兼容).

        # v4.9 新参数 (与上面 7 flag 并存; 任一非 None 即覆盖 7 flag)
        search_aa_loss:         启用「氨基酸缺失」 (默认 False).
        aa_loss_count:          缺失 AA 数 1..10 (默认 1).
        aa_loss_mode:           "truncation" | "subset" (默认 "subset").
        search_aa_insertion:    启用「氨基酸插入」 (默认 False).
        aa_insertion_count:     插入 AA 数 1..5 (默认 1).
        search_byproduct:       启用「副产物叠加 (Ac/Boc/Fmoc/piperidine)」 (默认 False).
        byproduct_max_count:    副产物数 1..5 (默认 1).
    """
    # 延迟导入避免循环 (unimod 依赖 analyze.MatchCandidate)
    from .unimod import _query_unimod

    # BUG #51: 数值边界校验 — 物理量/容差不接受 ≤0, 避免静默错配
    if theoretical_mass <= 0:
        raise ValueError(f"理论分子量必须 > 0 (当前 {theoretical_mass})")
    if observed_mz <= 0:
        raise ValueError(f"实测 m/z 必须 > 0 (当前 {observed_mz})")
    if tolerance_da <= 0:
        raise ValueError(f"容差 (Da) 必须 > 0 (当前 {tolerance_da})")
    if tolerance_ppm is not None and tolerance_ppm < 0:
        raise ValueError(f"容差 (ppm) 必须 ≥ 0 (当前 {tolerance_ppm}); 设为 0 等价于未设")

    charge = int(charge)
    if charge == 0:
        raise ValueError("电荷数不能为 0")

    observed_neutral = compute_neutral_mass(observed_mz, charge)
    delta_m = observed_neutral - theoretical_mass

    if tolerance_ppm is not None and tolerance_ppm > 0:
        eff_tol = max(tolerance_da, tolerance_ppm * observed_neutral / 1e6)
    else:
        eff_tol = tolerance_da

    seq_view = _parse_sequence_view(sequence)
    seq_aa_set = seq_view.aa_set if seq_view else None
    seq_aa_counts = seq_view.aa_counts if seq_view else None
    seq_ordered = seq_view.ordered if seq_view else None
    candidates: List[MatchCandidate] = []

    # 0. 产品候选 - 仅在 |delta_m| <= eff_tol 时显示 (v4.2)
    if abs(delta_m) <= eff_tol:
        _emit_match(candidates, name="产品 (主峰)",
                    description=f"主产物 (实测-理论 = {delta_m:+.4f} Da)",
                    mass_delta=0.0, delta_m=delta_m,
                    category="产品")

    # 1. 单氨基酸 (添加 / 丢失)
    aa_items = dict(AMINO_ACID_RESIDUE)
    if seq_aa_set is not None:
        for aa in seq_aa_set:
            if aa in NONSTD_RESIDUE and aa not in aa_items:
                aa_items[aa] = NONSTD_RESIDUE[aa]
    for aa, mass in aa_items.items():
        if seq_aa_set is not None and aa not in seq_aa_set:
            continue
        # 添加 (不变)
        _emit_match(candidates, name=f"+{aa}",
                    description=f"插入 {aa} 残基",
                    mass_delta=mass, delta_m=delta_m, eff_tol=eff_tol,
                    category="单氨基酸-添加")
        # 缺失 - 多重数量约束 (v4.2): 序列中 AA X 出现 N 次 → 生成 -X, -2X, ..., -NX
        max_loss = (seq_aa_counts.get(aa, 1) if seq_aa_counts is not None else 1)
        for k in range(1, max_loss + 1):
            _emit_match(candidates,
                        name=f"-{k}{aa}" if k > 1 else f"-{aa}",
                        description=f"缺失 {k} 个 {aa} 残基" if k > 1 else f"缺失 {aa} 残基",
                        mass_delta=-k * mass, delta_m=delta_m, eff_tol=eff_tol,
                        category="单氨基酸-缺失" if k == 1 else "单氨基酸-重复缺失")

    # 2. 多肽段 (添加 / 丢失)
    for n in [2, 3, 4]:
        for pep, mass in PEPTIDE_DBS[n].items():
            if not _peptide_allowed(pep, seq_aa_set):
                continue
            pep_3letter = ", ".join(_peptide_components(pep))
            _emit_match(candidates, name=f"+{pep_3letter}",
                        description=f"插入 {n}肽 {pep_3letter}",
                        mass_delta=mass, delta_m=delta_m, eff_tol=eff_tol,
                        category=f"{n}肽-添加")
            _emit_match(candidates, name=f"-{pep_3letter}",
                        description=f"缺失 {n}肽 {pep_3letter}",
                        mass_delta=-mass, delta_m=delta_m, eff_tol=eff_tol,
                        category=f"{n}肽-缺失")

    # 3. 小分子修饰
    for mod_name, (mod_mass, mod_cat) in ALL_MODIFICATIONS.items():
        if not _modification_allowed(mod_name, mod_cat, seq_aa_set):
            continue
        _emit_match(candidates, name=mod_name, description=mod_name,
                    mass_delta=mod_mass, delta_m=delta_m, eff_tol=eff_tol,
                    category=f"修饰-{mod_cat}")

    # 3.5 Unimod (可选) — 先扩展候选, 后面 v4.9 / v4.8 flag 决策后再按需去重
    if use_unimod:
        candidates.extend(_query_unimod(delta_m, eff_tol, limit=50,
                                        seq_aa_set=seq_aa_set,
                                        skip_masses=None))

    # 4. Combo — v4.8 起, 优先用 7 个独立 flag; 都为 None 时回退到 combo_mode 映射 (向后兼容).
    _explicit_flags = (
        search_single_aa_mod, search_peptide_mod, search_multi_mod_k2,
        search_multi_mod_k3, search_two_aa, search_peptide_two_mods,
        search_multi_loss,
    )
    if any(f is not None for f in _explicit_flags):
        # 新 API: 任一 flag 显式传入 → 全部走 flag. 未传的 flag 默认 False.
        flags = {
            "single_aa_mod":     bool(search_single_aa_mod),
            "peptide_mod":       bool(search_peptide_mod),
            "multi_mod_k2":      bool(search_multi_mod_k2),
            "multi_mod_k3":      bool(search_multi_mod_k3),
            "two_aa":            bool(search_two_aa),
            "peptide_two_mods":  bool(search_peptide_two_mods),
            "multi_loss":        bool(search_multi_loss),
        }
    else:
        # 旧 API: search_combinations > combo_mode > "single"
        if search_combinations is not None:
            if isinstance(search_combinations, bool):
                combo_mode = "single" if search_combinations else "off"
            else:
                combo_mode = search_combinations
        if combo_mode is None:
            combo_mode = "single"
        if combo_mode not in VALID_COMBO_MODES:
            raise ValueError(
                f"combo_mode 必须是 {VALID_COMBO_MODES} 之一, got {combo_mode!r}"
            )
        flags = {
            "single_aa_mod":    combo_mode != "off",
            "peptide_mod":      combo_mode in ("mixed", "aggressive"),
            "multi_mod_k2":     combo_mode in ("mixed", "aggressive"),
            "two_aa":           combo_mode in ("mixed", "aggressive"),
            "multi_mod_k3":     combo_mode == "aggressive",
            "peptide_two_mods": combo_mode == "aggressive",
            "multi_loss":       combo_mode == "multi_loss",
        }

    # multi_loss 专属参数 clamp
    if flags["multi_loss"]:
        loss_count = _clamp_int(loss_count, default=2, lo=1, hi=6)
        loss_mode = _ensure_mode(loss_mode, "truncation",
                                 ("truncation", "subset"), "loss_mode")
        mod_count = _clamp_int(mod_count, default=0, lo=0, hi=3)

    # v4.9 新参数检测: 任一 search_* 非 None → 走 v4.9 调度 (跳过 7 flag)
    _v4_9_new = (search_aa_loss, search_aa_insertion, search_byproduct)
    use_v4_9 = any(f is not None for f in _v4_9_new)

    if use_v4_9:
        use_loss = bool(search_aa_loss)
        use_ins = bool(search_aa_insertion)
        use_by = bool(search_byproduct)
        loss_K = _clamp_int(aa_loss_count, default=1, lo=1, hi=10)
        aa_loss_mode = _ensure_mode(aa_loss_mode, "subset",
                                    ("truncation", "subset"), "aa_loss_mode")
        ins_K = _clamp_int(aa_insertion_count, default=1, lo=1, hi=5)
        by_M = _clamp_int(byproduct_max_count, default=1, lo=1, hi=5)

        # 氨基酸缺失 (含可选 + 副产物组合)
        if use_loss:
            mod_count_for_loss = by_M if use_by else 0
            candidates.extend(_gen_combo_multi_loss(
                delta_m, eff_tol,
                loss_count=loss_K, loss_mode=aa_loss_mode,
                mod_count=mod_count_for_loss,
                seq_aa_counts=seq_aa_counts, seq_aa_set=seq_aa_set,
                seq_ordered=seq_ordered,
            ))
        # 氨基酸插入
        if use_ins:
            candidates.extend(_gen_combo_insertion(
                delta_m, eff_tol,
                loss_count=ins_K,
                seq_aa_set=seq_aa_set,
                seq_ordered=seq_ordered,
            ))
        # 副产物叠加 (±AA + mod + 纯多修饰)
        if use_by:
            candidates.extend(_gen_combo_single_aa_mod(delta_m, eff_tol, seq_aa_set))
            if by_M >= 2:
                candidates.extend(_gen_combo_multi_mod(
                    delta_m, eff_tol, max_mods=by_M, seq_aa_set=seq_aa_set))

        # v4.9: 副产物叠加与 inline ALL_MODIFICATIONS 共享同一份 mass 表,
        # 与 Unimod 同时启用时去重 (Unimod 中 mass 接近 inline 的条目不再单独展示).
        if use_unimod and use_by:
            inline_masses = {round(m, 3) for m, _ in ALL_MODIFICATIONS.values()}
            candidates = [c for c in candidates
                          if not (c.category == "修饰-Unimod"
                                  and round(c.mass_delta, 3) in inline_masses)]
        return _finalize_result(
            candidates, delta_m, eff_tol, sequence,
            theoretical_mass, observed_mz, charge, observed_neutral, tolerance_ppm)

    # 调度: 各 flag 独立启用 (v4.8 兼容)
    if flags["single_aa_mod"]:
        candidates.extend(_gen_combo_single_aa_mod(delta_m, eff_tol, seq_aa_set))
    if flags["peptide_mod"]:
        candidates.extend(_gen_combo_peptide_mod(delta_m, eff_tol, seq_aa_set))
    if flags["multi_mod_k2"]:
        candidates.extend(_gen_combo_multi_mod(delta_m, eff_tol, max_mods=2, seq_aa_set=seq_aa_set))
    if flags["two_aa"]:
        candidates.extend(_gen_combo_two_aa(delta_m, eff_tol, seq_aa_set))
    if flags["multi_mod_k3"]:
        candidates.extend(_gen_combo_multi_mod(delta_m, eff_tol, max_mods=3, seq_aa_set=seq_aa_set))
    if flags["peptide_two_mods"]:
        candidates.extend(_gen_combo_peptide_two_mods(delta_m, eff_tol, seq_aa_set))
    if flags["multi_loss"]:
        candidates.extend(_gen_combo_multi_loss(
            delta_m, eff_tol,
            loss_count=loss_count, loss_mode=loss_mode,
            mod_count=mod_count,
            seq_aa_counts=seq_aa_counts, seq_aa_set=seq_aa_set,
            seq_ordered=seq_ordered,
        ))

    # v4.9: 副产物叠加 (或 v4.8 single_aa_mod) 与 inline ALL_MODIFICATIONS 共享同一份 mass 表,
    # 与 Unimod 同时启用时去重 (Unimod 中 mass 接近 inline 的条目不再单独展示, 避免重复候选).
    if use_unimod:
        skip_inline = ((use_v4_9 and use_by)
                       or (not use_v4_9 and flags.get("single_aa_mod")))
        if skip_inline:
            inline_masses = {round(m, 3) for m, _ in ALL_MODIFICATIONS.values()}
            candidates = [c for c in candidates
                          if not (c.category == "修饰-Unimod"
                                  and round(c.mass_delta, 3) in inline_masses)]

    return _finalize_result(
        candidates, delta_m, eff_tol, sequence,
        theoretical_mass, observed_mz, charge, observed_neutral, tolerance_ppm)


def _finalize_result(candidates: List[MatchCandidate],
                     delta_m: float, eff_tol: float,
                     sequence: Optional[str],
                     theoretical_mass: float, observed_mz: float,
                     charge: int, observed_neutral: float,
                     tolerance_ppm: Optional[float]) -> AnalysisResult:
    """排序 + summary + 包装 AnalysisResult (v4.8/v4.9 共用)."""
    # 排序: 已匹配优先 → 组分数少优先 → |偏差| 升序
    candidates.sort(key=lambda c: (not c.matched,
                                   _candidate_component_count(c),
                                   abs(c.deviation)))
    matched_count = sum(1 for c in candidates if c.matched)
    if matched_count == 0:
        summary = f"未找到匹配 (容差 ±{eff_tol:.4f} Da)"
    else:
        summary = f"找到 {matched_count} 个匹配候选 (容差 ±{eff_tol:.4f} Da)"
    return AnalysisResult(
        theoretical_mass=round(float(theoretical_mass), 4),
        observed_mz=round(float(observed_mz), 4),
        charge=charge,
        observed_neutral=observed_neutral,
        delta_m=round(delta_m, 4),
        tolerance_da=round(eff_tol, 4),
        tolerance_ppm=tolerance_ppm,
        candidates=candidates,
        matched_count=matched_count,
        summary=summary,
        sequence=sequence or "",
    )