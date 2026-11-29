"""组合候选生成器 (inline 之外的 AA / 修饰 / 肽段组合)."""
from __future__ import annotations

import itertools
from bisect import bisect_left, bisect_right
from typing import Dict, List, Optional, Set, Tuple

from ..modifications import ALL_MODIFICATIONS, PROTECTION_LOSS_CATEGORY
from ..plausibility import modification_score
from ..residues import AMINO_ACID_RESIDUE, NONSTD_RESIDUE
from .common import _emit_match, _join_names, _signed_mod_name
from .models import MatchCandidate, SequenceView
from .protection import (_allowed_mods, _format_site_labels,
                         _protection_token_of, _protection_sites,
                         _sites_feasible)


def _gen_combo_single_aa_mod(delta_m: float, eff_tol: float,
                             seq_aa_set: Optional[Set[str]] = None,
                             view: Optional[SequenceView] = None) -> List[MatchCandidate]:
    """1 单 AA ± + 1 修饰."""
    out: List[MatchCandidate] = []
    aa_items = [(a, m) for a, m in AMINO_ACID_RESIDUE.items()
                if seq_aa_set is None or a in seq_aa_set]
    mod_items = _allowed_mods(seq_aa_set, view)
    for aa, mass in aa_items:
        for aa_dir, aa_delta, removed, added in (
            (f"+{aa}", mass, {}, {aa: 1}),
            (f"-{aa}", -mass, {aa: 1}, {}),
        ):
            for mod_name, (mod_mass, mod_cat) in mod_items:
                # 保护基残留必须对应到改变后序列里的空闲位点
                sites: Set[Tuple] = set()
                token = _protection_token_of(mod_name, mod_cat)
                if (token and mod_cat != PROTECTION_LOSS_CATEGORY
                        and view is not None):
                    sites = _protection_sites(token, view, removed, added)
                    if not sites:
                        continue
                combined = aa_delta + mod_mass
                if abs(delta_m - combined) <= eff_tol:
                    shown = _join_names([aa_dir, _signed_mod_name(mod_name)])
                    mod_disp = _signed_mod_name(mod_name)
                    if sites:
                        anchor = _format_site_labels(sites, view)
                        if anchor:
                            mod_disp = f"{mod_disp}（{anchor}）"
                    desc = _join_names([aa_dir, mod_disp])
                    _emit_match(out, name=shown, description=desc,
                                mass_delta=combined, delta_m=delta_m,
                                category="组合修饰", plausibility=60)
    return out


def _gen_combo_multi_mod(delta_m: float, eff_tol: float,
                         max_mods: int = 2,
                         seq_aa_set: Optional[Set[str]] = None,
                         view: Optional[SequenceView] = None) -> List[MatchCandidate]:
    """2~max_mods 个修饰组合 (无序, 不同修饰)."""
    out: List[MatchCandidate] = []
    mod_items = _allowed_mods(seq_aa_set, view)

    for k in range(2, max_mods + 1):
        for combo in itertools.combinations(mod_items, k):
            # 多个保护基残留必须能分到**不同**的残基位点
            if view is not None:
                prot_sites: List[Set[Tuple]] = []
                for n, (m, cat) in combo:
                    token = _protection_token_of(n, cat)
                    if token and cat != PROTECTION_LOSS_CATEGORY:
                        prot_sites.append(_protection_sites(token, view))
                if prot_sites and not _sites_feasible(prot_sites):
                    continue
            shown = _join_names([_signed_mod_name(n) for n, _ in combo])
            combined = sum(m for _, (m, _) in combo)
            if abs(delta_m - combined) <= eff_tol:
                _emit_match(out, name=shown, description=shown,
                            mass_delta=combined, delta_m=delta_m,
                            category="组合修饰-多修饰",
                            plausibility=max(20, 55 - 5 * (k - 2)))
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
                                description=f"-{lost_aa} +{gained_aa}",
                                mass_delta=net_delta, delta_m=delta_m,
                                category="组合修饰-双AA", plausibility=50)
    return out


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
    """任意子集模式 (无序列兜底): 从 aa_items 选 loss_count 个不同 AA 的所有组合."""
    out: List[Tuple[str, float]] = []
    if loss_count < 1 or loss_count > len(aa_items):
        return out
    for combo in itertools.combinations(aa_items, loss_count):
        name = ", ".join(aa for aa, _ in combo)
        mass = sum(m for _, m in combo)
        out.append((name, mass))
    return out


def _enum_positional_subset_losses(loss_count: int,
                                   seq_ordered: Tuple[str, ...],
                                   mass_lookup: Dict[str, float]
                                   ) -> List[Tuple[str, float]]:
    """任意子集模式 (有序列): 按残基**位置**选 k 个, 尊重重复个数.

    例: 序列 Gly-Gly-Ala, K=2 → -Gly,Gly 合法; 序列只有 1 个 Gly 时不会出现。
    同一组成来自不同位置时按 (name, mass) 去重。
    """
    out: List[Tuple[str, float]] = []
    seen = set()
    items = [(i, aa) for i, aa in enumerate(seq_ordered) if aa in mass_lookup]
    for k in range(1, min(loss_count, len(items)) + 1):
        for combo in itertools.combinations(items, k):
            # subset 不关心位置 → 排序成规范顺序, 避免 "-Leu, His" / "-His, Leu" 重复
            name = ", ".join(sorted(aa for _, aa in combo))
            mass = sum(mass_lookup[aa] for _, aa in combo)
            key = (name, round(mass, 4))
            if key in seen:
                continue
            seen.add(key)
            out.append((name, mass))
    return out


def _enum_side_chain_suffix_losses(
        side_chains: Dict[int, Tuple[str, ...]],
        mass_lookup: Dict[str, float]) -> List[Tuple[str, float]]:
    """侧链后缀缺失 (v8.3).

    侧链文本按锚点→远端书写, 只枚举后缀 (化学上可发生的逐段截短):
    ``Lys(AEEA-AEEA-gGlu-C20)`` → ``C20`` / ``gGlu-C20`` / ...
    返回 [(name, mass), ...], 按 (name, mass) 去重.
    """
    out: List[Tuple[str, float]] = []
    seen = set()
    for items in side_chains.values():
        for start in range(len(items)):
            suffix = items[start:]
            if not all(aa in mass_lookup for aa in suffix):
                continue
            name = "-".join(suffix)
            mass = round(sum(mass_lookup[aa] for aa in suffix), 4)
            key = (name, mass)
            if key in seen:
                continue
            seen.add(key)
            out.append((name, mass))
    return out


def _gen_combo_multi_loss(delta_m: float, eff_tol: float,
                          loss_count: int = 2,
                          loss_mode: str = "truncation",
                          mod_count: int = 0,
                          seq_aa_set: Optional[Set[str]] = None,
                          seq_ordered: Optional[Tuple[str, ...]] = None,
                          seq_prot_scope: Optional[Dict[str, Tuple[str, ...]]] = None,
                          prot_label: Optional[str] = None,
                          view: Optional[SequenceView] = None,
                          side_losses: Optional[List[Tuple[str, float]]] = None,
                          ) -> List[MatchCandidate]:
    """多 AA 缺失 (可选 + 多修饰) 组合候选 (v4.7).

    Args:
        loss_mode: "truncation" (N/C 端连续) | "subset" (任意位置子集, 尊重重复个数).
        loss_count: **最多**缺失 AA 数 (1..6, 调用方负责 clamp); 实际枚举 1..K.
        mod_count: 附加修饰数 (0..3). 0 = 纯缺失.
        seq_ordered: 主链 AA 的有序元组 (v4.7: 给 truncation 用).
        seq_prot_scope: v6.1 {「X 丢失」条目名: 可随哪些残基丢失}. 这些不占
            mod_count 名额 — 序列文本已经告诉我们哪些保护基会随哪些残基一起丢.
        prot_label: v6.1 可读标签 (如 "Fmoc-Lys(ivDde)"), 用于描述.
    """
    out: List[MatchCandidate] = []
    # 主+非标合并质量表 (subset 模式用全表, truncation 模式只取主链里的 AA)
    mass_lookup: Dict[str, float] = {**AMINO_ACID_RESIDUE, **NONSTD_RESIDUE}
    aa_items = [(a, m) for a, m in mass_lookup.items()
                if seq_aa_set is None or a in seq_aa_set]
    if not aa_items and not side_losses:
        return out

    # 1. 枚举 loss 组合 (v6.2: K = 最多缺失数, 枚举 1..K;
    #    与 M 的「最多修饰数」语义一致 — K=2 时单残基缺失仍会命中).
    #    v8.3: 第三项 is_side 区分主链缺失 / 侧链片段缺失.
    losses: List[Tuple[str, float, bool]] = []
    if loss_mode == "truncation":
        if seq_ordered:
            for k in range(1, loss_count + 1):
                losses.extend((n, m, False) for n, m in _enum_truncation_losses(
                    k, seq_ordered, seq_aa_set, mass_lookup))
        else:
            # 无序列时 truncation 无法按位置切; 按 doc 回退到类型子集
            for k in range(1, loss_count + 1):
                losses.extend((n, m, False) for n, m in
                              _enum_subset_losses(k, aa_items))
    elif loss_mode == "subset":
        # v7.0: 有序列时按位置枚举 → 尊重重复个数; 无序列才退回类型子集.
        if seq_ordered:
            losses.extend((n, m, False) for n, m in
                          _enum_positional_subset_losses(
                              loss_count, seq_ordered, mass_lookup))
        else:
            for k in range(1, loss_count + 1):
                losses.extend((n, m, False) for n, m in
                              _enum_subset_losses(k, aa_items))
    elif loss_count > 0:
        return out  # 非法 loss_mode 静默忽略
    if side_losses:
        losses.extend((n, m, True) for n, m in side_losses)

    # 2. 枚举修饰组合 (K=0 时只有 1 个空组合)
    #    v6.1: 「保护基丢失」条目改由 seq_prot_scope 单独组合, 不占 M 名额,
    #    也不参与这里的盲搜 (避免重复与组合爆炸).
    mod_items = _allowed_mods(seq_aa_set, view, exclude_loss=True)
    # 预计算每个修饰 token (保护基残留), 避免内层循环反复解析 name
    mod_token: Dict[str, Optional[str]] = {}
    positive_tokens: Set[str] = set()
    for n, (_m, c) in mod_items:
        tok = _protection_token_of(n, c)
        mod_token[n] = tok
        if tok and c != PROTECTION_LOSS_CATEGORY:
            positive_tokens.add(tok)
    mod_combos: List[Tuple[str, float,
                           Tuple[Tuple[str, Tuple[float, str]], ...]]] = [
        ("", 0.0, ())]
    if mod_count >= 1:
        for k in range(1, min(mod_count, len(mod_items)) + 1):
            for combo in itertools.combinations(mod_items, k):
                name = " + ".join(_signed_mod_name(n) for n, _ in combo)
                mass = sum(m for _, (m, _) in combo)
                mod_combos.append((name, mass, combo))

    # mod_combos 按 mass 排序, 每个 loss 用二分只取容差内的组合 (mass 剪枝).
    # 保留原 (mod_idx, prot_idx) 顺序, 避免输出顺序变化.
    indexed_mod_combos = list(enumerate(mod_combos))
    sorted_mod_combos = sorted(indexed_mod_combos, key=lambda x: x[1][1])
    mod_masses = [item[1][1] for item in sorted_mod_combos]

    # 3. 三层循环, 命中检查.
    #    保护基「丢失」按每组的缺失残基现场取: 只有挂在被丢残基上的保护基
    #    才能跟着一起丢 (N 端保护基 → 首残基).
    cat = "组合修饰-多缺失" if mod_count == 0 else "组合修饰-多缺失+多修饰"
    prot_scope = seq_prot_scope or {}
    for loss_name, loss_mass, is_side in losses:
        cat_here = "组合修饰-侧链缺失" if is_side else cat
        lost_list = loss_name.split(", ")
        lost_aas = set(lost_list)
        removed_counts: Dict[str, int] = {}
        for aa in lost_list:
            removed_counts[aa] = removed_counts.get(aa, 0) + 1
        prot_items = [(n, ALL_MODIFICATIONS[n][0])
                      for n, aas in prot_scope.items()
                      if n in ALL_MODIFICATIONS and lost_aas & set(aas)]
        prot_combos: List[Tuple[Tuple[str, ...], float]] = [((), 0.0)]
        for k in range(1, len(prot_items) + 1):
            for combo in itertools.combinations(prot_items, k):
                prot_combos.append(
                    (tuple(n for n, _ in combo), sum(m for _, m in combo)))
        all_prot_names = tuple(n for n, _ in prot_items)
        # 位点集合只依赖 (token, 缺失残基), 与具体 mod 组合无关 → 每个 loss 预算一次
        token_sites: Dict[str, Set[Tuple]] = {}
        if view is not None and positive_tokens:
            token_sites = {
                tok: _protection_sites(tok, view, removed=removed_counts)
                for tok in positive_tokens
            }
        anchor_cache: Dict[int, Optional[List[Tuple[str, Set[Tuple]]]]] = {}
        emitted: List[Tuple[int, int, str, str, float]] = []
        for prot_idx, (prot_names, prot_mass) in enumerate(prot_combos):
            target = delta_m + loss_mass - prot_mass
            lo = bisect_left(mod_masses, target - eff_tol)
            hi = bisect_right(mod_masses, target + eff_tol)
            for pos in range(lo, hi):
                mod_idx, (mod_name, mod_mass, mod_combo) = sorted_mod_combos[pos]
                if mod_idx not in anchor_cache:
                    anchor_info: List[Tuple[str, Set[Tuple]]] = []
                    feasible = True
                    if token_sites and mod_combo:
                        for n, (_m, c) in mod_combo:
                            token = mod_token.get(n)
                            if not token or c == PROTECTION_LOSS_CATEGORY:
                                continue
                            sites = token_sites.get(token)
                            if not sites:
                                feasible = False
                                break
                            anchor_info.append((token, sites))
                        if feasible and len(anchor_info) > 1 and not _sites_feasible(
                                [s for _, s in anchor_info]):
                            feasible = False
                    anchor_cache[mod_idx] = anchor_info if feasible else None
                anchor_info = anchor_cache[mod_idx]
                if anchor_info is None:
                    continue
                combined = mod_mass + prot_mass - loss_mass
                if abs(delta_m - combined) > eff_tol:  # 浮点兜底
                    continue
                parts = ([mod_name] if mod_name else []) + \
                        [_signed_mod_name(n) for n in prot_names]
                full_name = _join_names([f"-{loss_name}"] + parts)
                desc = full_name
                if anchor_info:
                    anchor_parts = [
                        f"{tok}: {_format_site_labels(sites, view)}"
                        for tok, sites in anchor_info
                    ]
                    desc += f"（{'；'.join(anchor_parts)}）"
                # 保护基全丢 + 丢的正是首残基 → 追加可读标签
                if (prot_label and prot_names == all_prot_names
                        and seq_ordered and loss_name == seq_ordered[0]):
                    desc += f"（丢失 {prot_label}-）"
                if is_side:
                    k_loss = len(loss_name.split("-"))
                    base = 80 - 5 * (k_loss - 1)
                else:
                    k_loss = len(lost_list)
                    base = (85 - 5 * (k_loss - 1) if loss_mode == "truncation"
                            else 55 - 10 * (k_loss - 1))
                score = max(5, base - 5 * (len(parts) - 1))
                emitted.append((mod_idx, prot_idx, full_name, desc,
                                combined, score))
        emitted.sort(key=lambda x: (x[0], x[1]))
        for _, _, full_name, desc, combined, score in emitted:
            _emit_match(out, name=full_name, description=desc,
                        mass_delta=combined, delta_m=delta_m,
                        category=cat_here, plausibility=score)
    return out


def _gen_combo_insertion(delta_m: float, eff_tol: float,
                         loss_count: int = 1,
                         seq_aa_set: Optional[Set[str]] = None,
                         seq_ordered: Optional[Tuple[str, ...]] = None,
                         ) -> List[MatchCandidate]:
    """多 AA 插入候选 (正向子集). 与 _gen_combo_multi_loss(loss_mode='subset') 对称, 但符号反向.

    Args:
        loss_count: **最多**插入 AA 数 (1..5, 调用方负责 clamp); 实际枚举 1..K.
        seq_ordered: 主链 AA 的有序元组 (None → 返回空 list).

    Returns:
        1..K 个 AA 子集的正向插入候选 (`+Gly`, `+Gly+Ala` 等).
    """
    out: List[MatchCandidate] = []
    if not seq_ordered or loss_count < 1:
        return out
    mass_lookup: Dict[str, float] = {**AMINO_ACID_RESIDUE, **NONSTD_RESIDUE}
    if seq_aa_set is not None:
        items = [(i, a) for i, a in enumerate(seq_ordered)
                 if a in seq_aa_set and a in mass_lookup]
    else:
        items = [(i, a) for i, a in enumerate(seq_ordered)
                 if a in mass_lookup]
    # 子集位置 (itertools.combinations 按位置去重, 不重复同一位置)
    for k in range(1, min(loss_count, len(items)) + 1):
        for combo in itertools.combinations(items, k):
            names = [a for _, a in combo]
            mass = sum(mass_lookup[a] for _, a in combo)
            if abs(delta_m - mass) <= eff_tol:
                name_str = ", ".join(names)
                _emit_match(out, name=f"+{name_str}",
                            description=f"+{name_str}",
                            mass_delta=mass, delta_m=delta_m,
                            category="组合修饰-多插入",
                            plausibility=max(20, 70 - 10 * (k - 1)))
    return out


def _gen_count_insertion(delta_m: float, eff_tol: float,
                         seq_aa_set: Optional[Set[str]] = None,
                         max_count: int = 6,
                         mod_count: int = 0,
                         view: Optional[SequenceView] = None,
                         ) -> List[MatchCandidate]:
    """同一残基可重复的插入 (v8.3): +2Glu / +4Glu / +6Glu (+ ≤mod_count 修饰).

    与 ``_gen_combo_insertion`` (按位置、每个位置最多一次) 并行; 本生成器
    允许同一残基多副本, 用质量剪枝 + 最多 2 种残基限制组合爆炸.
    """
    out: List[MatchCandidate] = []
    if not seq_aa_set or max_count < 1:
        return out
    mass_lookup: Dict[str, float] = {**AMINO_ACID_RESIDUE, **NONSTD_RESIDUE}
    items = sorted(((a, mass_lookup[a]) for a in seq_aa_set if a in mass_lookup),
                   key=lambda x: x[1])
    if not items:
        return out

    mod_items = _allowed_mods(seq_aa_set, view) if mod_count > 0 else []
    mod_combos: List[Tuple[str, float, tuple]] = [("", 0.0, ())]
    if mod_count > 0:
        for k in range(1, min(mod_count, len(mod_items)) + 1):
            for combo in itertools.combinations(mod_items, k):
                name = " + ".join(_signed_mod_name(n) for n, _ in combo)
                mass = sum(m for _, (m, _) in combo)
                mod_combos.append((name, mass, combo))

    max_types = 2
    seen = set()

    def emit(ins_mass: float, counts, mod_name: str, mod_mass: float,
             mod_combo: tuple) -> None:
        total = ins_mass + mod_mass
        if not counts or abs(delta_m - total) > eff_tol:
            return
        ins_name = " ".join(f"+{c}{aa}" for aa, c in counts)
        full = (_join_names([ins_name, _signed_mod_name(mod_name)])
                if mod_name else ins_name)
        key = (full, round(total, 4))
        if key in seen:
            return
        seen.add(key)
        total_count = sum(c for _, c in counts)
        # 用户显式启用"按计数" → 至少给"中"层, 否则默认过滤会把它藏掉
        pl = max(40, 50 - 5 * (total_count - 1) - 5 * len(mod_combo))
        _emit_match(out, name=full, description=full,
                    mass_delta=total, delta_m=delta_m,
                    category=("组合修饰-重复插入+修饰" if mod_name
                              else "组合修饰-重复插入"),
                    plausibility=pl)

    def dfs(pos: int, remaining: int, types: int, ins_mass: float,
            counts, mod_name: str, mod_mass: float, mod_combo: tuple) -> None:
        if pos >= len(items) or remaining <= 0 or types >= max_types:
            emit(ins_mass, counts, mod_name, mod_mass, mod_combo)
            return
        aa, m = items[pos]
        # 不选这个残基
        dfs(pos + 1, remaining, types, ins_mass, counts,
            mod_name, mod_mass, mod_combo)
        # 选 c 个 (同一残基可重复)
        for c in range(1, min(max_count, remaining) + 1):
            new_mass = ins_mass + c * m
            if new_mass + mod_mass > delta_m + eff_tol:
                break
            if types + 1 > max_types:
                break
            dfs(pos + 1, remaining - c, types + 1, new_mass,
                counts + [(aa, c)], mod_name, mod_mass, mod_combo)

    for mod_name, mod_mass, mod_combo in mod_combos:
        dfs(0, max_count, 0, 0.0, [], mod_name, mod_mass, mod_combo)
    return out


def _find_count_insertions(target: float, eff_tol: float,
                           seq_aa_set: Optional[Set[str]],
                           max_count: int,
                           max_types: int = 2
                           ) -> List[Tuple[str, float, List[Tuple[str, int]]]]:
    """找出质量 = target 的“同一残基可重复”插入组合.

    Returns:
        [(name, mass, counts), ...]; name 如 ``+6Glu`` / ``+2Glu +1Ala``.
    """
    if not seq_aa_set or target <= 0 or max_count < 1:
        return []
    mass_lookup: Dict[str, float] = {**AMINO_ACID_RESIDUE, **NONSTD_RESIDUE}
    items = sorted(((a, mass_lookup[a]) for a in seq_aa_set if a in mass_lookup),
                   key=lambda x: x[1])
    out: List[Tuple[str, float, List[Tuple[str, int]]]] = []
    seen = set()

    def dfs(pos: int, remaining: int, types: int, mass: float, counts) -> None:
        if counts and abs(target - mass) <= eff_tol:
            name = " ".join(f"+{c}{aa}" for aa, c in counts)
            key = (name, round(mass, 4))
            if key not in seen:
                seen.add(key)
                out.append((name, round(mass, 4), list(counts)))
        if pos >= len(items) or remaining <= 0 or types >= max_types:
            return
        aa, m = items[pos]
        dfs(pos + 1, remaining, types, mass, counts)          # 不选
        for c in range(1, min(max_count, remaining) + 1):     # 选 c 个
            new_mass = mass + c * m
            if new_mass > target + eff_tol:
                break
            if types + 1 > max_types:
                break
            dfs(pos + 1, remaining - c, types + 1, new_mass,
                counts + [(aa, c)])

    dfs(0, max_count, 0, 0.0, [])
    return out


def _gen_combo_loss_insertion_mod(
        delta_m: float, eff_tol: float,
        losses: List[Tuple[str, float]],
        seq_aa_set: Optional[Set[str]],
        max_count: int = 6,
        mod_count: int = 1,
        max_insert_types: int = 1,
        view: Optional[SequenceView] = None,
        ) -> List[MatchCandidate]:
    """联合组合: 缺失 + 同一残基重复插入 + ≤mod_count 个常见修饰 (v8.3).

    例: ``-C20-gGlu-gGlu +6Glu +Ac``. 只对“缺失后剩余的插入质量”做 DFS,
    并用常见修饰 (可能性 ≥40) 限制修饰组合, 避免组合爆炸.
    """
    out: List[MatchCandidate] = []
    if not losses or not seq_aa_set:
        return out
    mod_items = [(n, mc) for n, mc in _allowed_mods(seq_aa_set, view)
                 if modification_score(n, mc[1]) >= 40]
    mod_combos: List[Tuple[str, float, tuple]] = [("", 0.0, ())]
    if mod_count > 0:
        for k in range(1, min(mod_count, len(mod_items)) + 1):
            for combo in itertools.combinations(mod_items, k):
                name = " + ".join(_signed_mod_name(n) for n, _ in combo)
                mass = sum(m for _, (m, _) in combo)
                mod_combos.append((name, mass, combo))
    seen = set()
    for loss_name, loss_mass in losses:
        for mod_name, mod_mass, mod_combo in mod_combos:
            target = delta_m + loss_mass - mod_mass
            for ins_name, ins_mass, counts in _find_count_insertions(
                    target, eff_tol, seq_aa_set, max_count,
                    max_types=max_insert_types):
                total = ins_mass + mod_mass - loss_mass
                if abs(delta_m - total) > eff_tol:
                    continue
                # 手工拼接: ins_name 已带 '+'，不能再用 _join_names (会变成 ' + +6Glu')
                full = f"-{loss_name} {ins_name}"
                if mod_name:
                    full += f" + {_signed_mod_name(mod_name)}"
                key = (full, round(total, 4))
                if key in seen:
                    continue
                seen.add(key)
                total_count = sum(c for _, c in counts)
                # 用户显式启用联合搜索 → 至少给"中"层, 否则默认过滤会把它藏掉
                pl = max(45, 60 - 5 * (total_count - 1) - 5 * len(mod_combo))
                _emit_match(out, name=full, description=full,
                            mass_delta=total, delta_m=delta_m,
                            category="组合修饰-联合组合",
                            plausibility=pl)
    return out
