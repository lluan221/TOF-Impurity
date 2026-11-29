"""GUI 分析参数对象 (v8.3 debug: 16 元 tuple → dataclass).

把 `_collect_analysis_args` / `_run_and_display` / `_display_result` /
后台线程之间传递的 16 个位置参数收拢成一个不可变对象, 避免加参数时
漏改某一个 unpack 点.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class AnalysisArgs:
    theoretical_mass: float
    observed_mz: float
    charge: int
    tolerance_da: float
    tolerance_ppm: Optional[float]
    sequence: str
    use_unimod: bool
    combo_flags: Tuple[bool, bool, bool]
    aa_loss_count: int
    aa_loss_mode: str
    aa_insertion_count: int
    byproduct_max_count: int
    custom_composition: str = ""
    search_side_chain_loss: bool = False
    aa_insertion_mode: str = "positional"
    search_cross_combo: bool = False

    def to_analyze_kwargs(self) -> dict:
        """转成 analyze(**kwargs) 的参数字典."""
        return {
            "theoretical_mass": self.theoretical_mass,
            "observed_mz": self.observed_mz,
            "charge": self.charge,
            "tolerance_da": self.tolerance_da,
            "tolerance_ppm": self.tolerance_ppm,
            "sequence": self.sequence or None,
            "search_aa_loss": self.combo_flags[0],
            "aa_loss_count": self.aa_loss_count,
            "aa_loss_mode": self.aa_loss_mode,
            "search_aa_insertion": self.combo_flags[1],
            "aa_insertion_count": self.aa_insertion_count,
            "aa_insertion_mode": self.aa_insertion_mode,
            "search_byproduct": self.combo_flags[2],
            "byproduct_max_count": self.byproduct_max_count,
            "search_side_chain_loss": self.search_side_chain_loss,
            "search_cross_combo": self.search_cross_combo,
            "use_unimod": self.use_unimod,
            "custom_composition": self.custom_composition or None,
        }
