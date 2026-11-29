"""分析结果 / 候选 / 序列视图数据模型."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from ..constants import DEFAULT_TOLERANCE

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
    # v8.3: 可能性 (0-100, 高≥70 / 中40-69 / 低<40)
    plausibility: int = 50
    plausibility_reason: str = ""

    def __post_init__(self) -> None:
        self.mass_delta = round(float(self.mass_delta), 4)
        self.deviation = round(float(self.deviation), 4)
        self.plausibility = max(0, min(100, int(self.plausibility)))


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


@dataclass(frozen=True)
class SequenceView:
    """序列的 3 种解析视图, 共享同一次解析结果 (analyze 内部优化).

    任一字段可能为 None (纯分子量 / 解析失败 / 空).
    """
    aa_set: Optional[Set[str]] = None            # 主链+侧链 (去重), _modification_allowed 用
    aa_counts: Optional[Dict[str, int]] = None   # 主链 AA 出现次数, 缺失数量约束用
    ordered: Optional[Tuple[str, ...]] = None    # 主链 AA 有序元组, 截断模式用
    # v6.1: 序列文本里实际挂着的保护基「X 丢失」→ 只能随哪些残基一起丢
    # (N 端保护基 → 首残基; 侧链保护基 → 该残基).
    prot_scope: Dict[str, Tuple[str, ...]] = field(default_factory=dict)
    # v6.1: 可读标签 (如 "Fmoc-Lys(ivDde)"), 仅当保护基集中在首残基时给出
    prot_label: Optional[str] = None
    # v7.0: 序列文本里实际写出的保护态 (用于抑制"凭空丢失"候选).
    n_term_token: str = ""                                  # "" / "H-" / "Fmoc-" ...
    side_protection: Dict[int, Tuple[str, ...]] = field(default_factory=dict)
    side_chains: Dict[int, Tuple[str, ...]] = field(default_factory=dict)
