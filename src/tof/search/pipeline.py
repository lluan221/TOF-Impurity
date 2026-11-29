"""候选收口: 去重 → 排序 → AnalysisResult."""
from __future__ import annotations

from typing import List, Optional

from .common import _candidate_component_count
from .models import AnalysisResult, MatchCandidate

def _finalize_result(candidates: List[MatchCandidate],
                     delta_m: float, eff_tol: float,
                     sequence: Optional[str],
                     theoretical_mass: float, observed_mz: float,
                     charge: int, observed_neutral: float,
                     tolerance_ppm: Optional[float]) -> AnalysisResult:
    """排序 + summary + 包装 AnalysisResult (v4.8/v4.9 共用)."""
    # v7.0: 同一 (name, mass_delta) 会被多个生成器重复产出
    # (如 -Ala 同时来自单氨基酸缺失和多缺失组合) → 去重, 保留先出现的
    # (单 AA 缺失生成在前, 语义更具体).
    seen = set()
    unique: List[MatchCandidate] = []
    for c in candidates:
        key = (c.name, round(c.mass_delta, 4))
        if key in seen:
            continue
        seen.add(key)
        unique.append(c)
    candidates = unique

    # 排序: 已匹配优先 → 自定义组合置顶 → 组分数少优先 → |偏差| 升序
    candidates.sort(key=lambda c: (not c.matched,
                                   0 if c.category == "自定义组合" else 1,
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
