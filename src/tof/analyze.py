"""核心分析入口 (v7.0 拆分后).

公开 API 保持兼容:
    analyze, MatchCandidate, AnalysisResult, VALID_COMBO_MODES,
    _AA_VOCAB, _parse_sequence_view, _sequence_aa_set, ...
实现已拆到 src/tof/search/:
    models / common / sequence / protection / generators / pipeline
"""
from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple, Union

from .composition import parse_composition
from .constants import DEFAULT_TOLERANCE
from .modifications import (ALL_MODIFICATIONS, FREE_SIDE_CHAIN,
                            MODIFICATION_APPLIES_TO, N_TERM_PREFIXES,
                            PROTECTION_LOSS_CATEGORY,
                            _SIDE_CHAIN_PROT_APPLIES_TO,
                            _SIDE_CHAIN_PROT_GROUPS, protection_loss_name)
from .parse import parse_complex_sequence
from .plausibility import modification_score
from .residues import AA_1TO3, AMINO_ACID_RESIDUE, NONSTD_RESIDUE
from .search.common import (_candidate_component_count, _clamp_int,
                            _emit_match, _ensure_mode, _join_names,
                            _signed_mod_name)
from .search.config import SearchConfig
from .search.generators import (_enum_positional_subset_losses,
                                _enum_side_chain_suffix_losses,
                                _enum_subset_losses,
                                _enum_truncation_losses,
                                _gen_combo_insertion,
                                _gen_combo_loss_insertion_mod,
                                _gen_combo_multi_loss,
                                _gen_combo_multi_mod,
                                _gen_combo_single_aa_mod,
                                _gen_combo_two_aa,
                                _gen_count_insertion)
from .search.models import (AnalysisResult, MatchCandidate, SequenceView,
                            VALID_COMBO_MODES)
from .search.pipeline import _finalize_result
from .search.protection import (_allowed_mods, _format_site_labels,
                                _modification_allowed, _protection_allowed,
                                _protection_anchor, _protection_sites,
                                _protection_token_of, _sites_feasible)
from .search.sequence import (_AA_VOCAB, _parse_sequence_view,
                              _split_sequence, _sequence_aa_counts,
                              _sequence_aa_set, _sequence_ordered_components)
from .sequence import compute_neutral_mass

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
            search_multi_mod_k2: Optional[bool] = None,
            search_multi_mod_k3: Optional[bool] = None,
            search_two_aa: Optional[bool] = None,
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
            aa_insertion_mode: str = "positional",
            search_byproduct: Optional[bool] = None,
            byproduct_max_count: int = 1,
            search_side_chain_loss: bool = False,
            search_cross_combo: bool = False,
            custom_composition: Optional[str] = None) -> AnalysisResult:
    """质谱杂质分析.

    Args:
        combo_mode: 旧参数 (v4.7), "off"/"single"/"mixed"/"aggressive"/"multi_loss".
                    v4.8 起推荐用下方 7 个独立 flag; 同时传则 flag 优先.
        search_single_aa_mod:    启用 1AA × 1修饰 组合 (默认 True).
        search_multi_mod_k2:     启用 K=2 修饰组合 (1AA + 2修饰).
        search_multi_mod_k3:     启用 K=3 修饰组合.
        search_two_aa:           启用 双 AA 组合 (-AA1-AA2).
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
        aa_insertion_count:     插入 AA 数 (positional 1..5 / count 1..12).
        aa_insertion_mode:      v8.3 "positional" (按位置, 默认) 或 "count"
            (同一残基可重复, 如 +6Glu).
        search_byproduct:       启用「副产物叠加 (Ac/Boc/Fmoc/piperidine)」 (默认 False).
        byproduct_max_count:    副产物数 1..5 (默认 1).
        search_side_chain_loss: v8.3 启用侧链片段缺失 (C20/AEEA/gGlu 后缀).
        search_cross_combo:     v8.3 联合组合: 缺失 + 重复插入 + ≤1 个常见修饰
            (如 -C20-gGlu-gGlu +6Glu +Ac). 组合数较大, 默认关闭.
        custom_composition:     v8.3 自定义组合表达式, 如
            ``"-C20 -2gGlu +6Glu +Ac"``. 工具自动算净 Δ, 不要求用户写分子量.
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

    cfg = SearchConfig(
        combo_mode=combo_mode,
        search_single_aa_mod=search_single_aa_mod,
        search_multi_mod_k2=search_multi_mod_k2,
        search_multi_mod_k3=search_multi_mod_k3,
        search_two_aa=search_two_aa,
        search_multi_loss=search_multi_loss,
        loss_count=loss_count,
        loss_mode=loss_mode,
        mod_count=mod_count,
        search_aa_loss=search_aa_loss,
        aa_loss_count=aa_loss_count,
        aa_loss_mode=aa_loss_mode,
        search_aa_insertion=search_aa_insertion,
        aa_insertion_count=aa_insertion_count,
        aa_insertion_mode=aa_insertion_mode,
        search_byproduct=search_byproduct,
        byproduct_max_count=byproduct_max_count,
        search_side_chain_loss=search_side_chain_loss,
        search_cross_combo=search_cross_combo,
    )
    use_v4_9 = cfg.use_v4_9

    # 0. 产品候选 - 仅在 |delta_m| <= eff_tol 时显示 (v4.2)
    if abs(delta_m) <= eff_tol:
        _emit_match(candidates, name="产品 (主峰)",
                    description=f"主产物 (实测-理论 = {delta_m:+.4f} Da)",
                    mass_delta=0.0, delta_m=delta_m,
                    category="产品", plausibility=100)

    # 0.5 v8.3 自定义组合: 用户显式假设, 不要求写分子量.
    if custom_composition:
        comp = parse_composition(custom_composition)
        _emit_match(candidates, name=comp.normalized,
                    description=f"自定义组合 {comp.normalized} "
                                f"(M{comp.mass_delta:+.4f})",
                    mass_delta=comp.mass_delta, delta_m=delta_m,
                    eff_tol=eff_tol, category="自定义组合",
                    plausibility=100,
                    plausibility_reason="用户指定组合")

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
                    category="单氨基酸-添加", plausibility=80)
        # 缺失 - 多重数量约束 (v4.2): 序列中 AA X 出现 N 次 → 生成 -X, -2X, ..., -NX
        max_loss = (seq_aa_counts.get(aa, 1) if seq_aa_counts is not None else 1)
        for k in range(1, max_loss + 1):
            _emit_match(candidates,
                        name=f"-{k}{aa}" if k > 1 else f"-{aa}",
                        description=f"缺失 {k} 个 {aa} 残基" if k > 1 else f"缺失 {aa} 残基",
                        mass_delta=-k * mass, delta_m=delta_m, eff_tol=eff_tol,
                        category="单氨基酸-缺失" if k == 1 else "单氨基酸-重复缺失",
                        plausibility=85 if k == 1 else max(40, 80 - 10 * (k - 1)))

    # 2. v7.0: 2/3/4 肽字典搜索已删除 — 与 K/I 数字设置重复.
    #    多残基添加/缺失统一由 search_aa_insertion / search_aa_loss 处理.

    # 3. 小分子修饰
    for mod_name, (mod_mass, mod_cat) in ALL_MODIFICATIONS.items():
        if not _modification_allowed(mod_name, mod_cat, seq_aa_set, seq_view):
            continue
        # 保护基候选在描述里标明对应残基位置 (如 "Boc residue（Lys2）"),
        # 避免用户看到 +100.05 却不知道它挂在哪个氨基酸上.
        desc = mod_name
        if seq_view is not None:
            anchor = _protection_anchor(mod_name, mod_cat, seq_view)
            if anchor:
                desc = f"{mod_name}（{anchor}）"
        _emit_match(candidates, name=mod_name, description=desc,
                    mass_delta=mod_mass, delta_m=delta_m, eff_tol=eff_tol,
                    category=f"修饰-{mod_cat}",
                    plausibility=modification_score(mod_name, mod_cat))

    # 3.5 Unimod (可选) — 先扩展候选, 后面 v4.9 / v4.8 flag 决策后再按需去重
    if use_unimod:
        candidates.extend(_query_unimod(delta_m, eff_tol, limit=50,
                                        seq_aa_set=seq_aa_set,
                                        skip_masses=None))

    # 4. Combo — 参数解析统一交给 SearchConfig (legacy + v4.9)
    flags = cfg.resolve_flags(search_combinations)

    # multi_loss 专属参数 clamp
    if flags["multi_loss"]:
        cfg.loss_count = _clamp_int(cfg.loss_count, default=2, lo=1, hi=6)
        cfg.loss_mode = _ensure_mode(cfg.loss_mode, "truncation",
                                     ("truncation", "subset"), "loss_mode")
        cfg.mod_count = _clamp_int(cfg.mod_count, default=0, lo=0, hi=3)

    # v4.9 调度 (use_v4_9 已在 §2 之前算好)
    if use_v4_9:
        use_loss = bool(cfg.search_aa_loss)
        use_side = bool(cfg.search_side_chain_loss)
        use_ins = bool(cfg.search_aa_insertion)
        use_by = bool(cfg.search_byproduct)
        loss_K = _clamp_int(cfg.aa_loss_count, default=1, lo=1, hi=10)
        aa_loss_mode = _ensure_mode(cfg.aa_loss_mode, "subset",
                                    ("truncation", "subset"), "aa_loss_mode")
        ins_K = _clamp_int(cfg.aa_insertion_count, default=1, lo=1, hi=5)
        ins_K_count = _clamp_int(cfg.aa_insertion_count, default=1, lo=1, hi=12)
        ins_mode_raw = str(cfg.aa_insertion_mode or "positional").strip().lower()
        ins_mode = ("count" if ins_mode_raw in
                    ("count", "repeat", "按计数", "按计数(可重复)", "重复")
                    else "positional")
        by_M = _clamp_int(cfg.byproduct_max_count, default=1, lo=1, hi=5)
        mass_lookup = {**AMINO_ACID_RESIDUE, **NONSTD_RESIDUE}

        # 氨基酸缺失 / 侧链片段缺失 (含可选 + 副产物组合)
        if use_loss or use_side:
            mod_count_for_loss = by_M if use_by else 0
            # v6.1: 序列已知的保护基随缺失残基一起丢, 不占 M 名额.
            prot_scope = seq_view.prot_scope if (use_by and seq_view) else None
            prot_label = seq_view.prot_label if (use_by and seq_view) else None
            side_losses = None
            if use_side and seq_view is not None:
                side_losses = _enum_side_chain_suffix_losses(
                    seq_view.side_chains, mass_lookup)
            candidates.extend(_gen_combo_multi_loss(
                delta_m, eff_tol,
                loss_count=loss_K if use_loss else 0,
                loss_mode=aa_loss_mode,
                mod_count=mod_count_for_loss,
                seq_aa_set=seq_aa_set,
                seq_ordered=seq_ordered,
                seq_prot_scope=prot_scope, prot_label=prot_label,
                view=seq_view,
                side_losses=side_losses,
            ))
        # 氨基酸插入: 按位置 (默认) 或按计数 (同一残基可重复)
        if use_ins:
            if ins_mode == "count":
                candidates.extend(_gen_count_insertion(
                    delta_m, eff_tol,
                    seq_aa_set=seq_aa_set,
                    max_count=ins_K_count,
                    mod_count=(by_M if use_by else 0),
                    view=seq_view,
                ))
            else:
                candidates.extend(_gen_combo_insertion(
                    delta_m, eff_tol,
                    loss_count=ins_K,
                    seq_aa_set=seq_aa_set,
                    seq_ordered=seq_ordered,
                ))

        # v8.3 联合组合: 缺失 (主链/侧链) + 重复插入 + ≤1 个常见修饰
        if (cfg.search_cross_combo and use_ins and ins_mode == "count"
                and (use_loss or use_side) and seq_view is not None):
            cross_losses: List[Tuple[str, float]] = []
            if use_loss and seq_ordered:
                # 联合组合最多 2 个主链缺失 (更高 K 由普通 loss+mod 路径覆盖)
                cross_loss_K = min(loss_K, 2)
                if aa_loss_mode == "truncation":
                    for k in range(1, cross_loss_K + 1):
                        cross_losses.extend(_enum_truncation_losses(
                            k, seq_ordered, seq_aa_set, mass_lookup))
                else:
                    cross_losses.extend(_enum_positional_subset_losses(
                        cross_loss_K, seq_ordered, mass_lookup))
            if use_side and side_losses:
                cross_losses.extend(side_losses)
            seen_losses = set()
            unique_losses = []
            for item in cross_losses:
                if item in seen_losses:
                    continue
                seen_losses.add(item)
                unique_losses.append(item)
            candidates.extend(_gen_combo_loss_insertion_mod(
                delta_m, eff_tol, unique_losses, seq_aa_set,
                max_count=ins_K_count, mod_count=1, view=seq_view))

        # 副产物叠加 (±AA + mod + 纯多修饰)
        if use_by:
            candidates.extend(_gen_combo_single_aa_mod(
                delta_m, eff_tol, seq_aa_set, view=seq_view))
            if by_M >= 2:
                candidates.extend(_gen_combo_multi_mod(
                    delta_m, eff_tol, max_mods=by_M, seq_aa_set=seq_aa_set,
                    view=seq_view))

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
        candidates.extend(_gen_combo_single_aa_mod(
            delta_m, eff_tol, seq_aa_set, view=seq_view))
    if flags["multi_mod_k2"]:
        candidates.extend(_gen_combo_multi_mod(
            delta_m, eff_tol, max_mods=2, seq_aa_set=seq_aa_set, view=seq_view))
    if flags["two_aa"]:
        candidates.extend(_gen_combo_two_aa(delta_m, eff_tol, seq_aa_set))
    if flags["multi_mod_k3"]:
        candidates.extend(_gen_combo_multi_mod(
            delta_m, eff_tol, max_mods=3, seq_aa_set=seq_aa_set, view=seq_view))
    if flags["multi_loss"]:
        candidates.extend(_gen_combo_multi_loss(
            delta_m, eff_tol,
            loss_count=cfg.loss_count, loss_mode=cfg.loss_mode,
            mod_count=cfg.mod_count,
            seq_aa_set=seq_aa_set,
            seq_ordered=seq_ordered,
            view=seq_view,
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
