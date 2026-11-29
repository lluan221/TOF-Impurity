"""搜索参数配置 (把 analyze() 的 20 个 keyword 收拢成一个对象)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from .models import VALID_COMBO_MODES


@dataclass
class SearchConfig:
    """组合搜索参数.

    兼容两套 API:
    - legacy: combo_mode + 5 个旧 flag
    - v4.9:   search_aa_loss / search_aa_insertion / search_byproduct
    """

    combo_mode: Optional[str] = None
    search_single_aa_mod: Optional[bool] = None
    search_multi_mod_k2: Optional[bool] = None
    search_multi_mod_k3: Optional[bool] = None
    search_two_aa: Optional[bool] = None
    search_multi_loss: Optional[bool] = None
    loss_count: Optional[int] = None
    loss_mode: Optional[str] = None
    mod_count: Optional[int] = None

    search_aa_loss: Optional[bool] = None
    aa_loss_count: int = 1
    aa_loss_mode: str = "subset"
    search_aa_insertion: Optional[bool] = None
    aa_insertion_count: int = 1
    aa_insertion_mode: str = "positional"   # v8.3: positional | count
    search_byproduct: Optional[bool] = None
    byproduct_max_count: int = 1
    search_side_chain_loss: bool = False     # v8.3: 侧链片段缺失
    search_cross_combo: bool = False         # v8.3: 缺失+重复插入+修饰

    @property
    def use_v4_9(self) -> bool:
        """v4.9 路径: 三个新 flag 任一显式给出."""
        return (any(f is not None for f in (
            self.search_aa_loss, self.search_aa_insertion,
            self.search_byproduct,
        )) or bool(self.search_side_chain_loss)
            or bool(self.search_cross_combo))

    def resolve_flags(self,
                      search_combinations: Optional[object] = None
                      ) -> Dict[str, bool]:
        """解析成 5 个独立 flag (v4.9 路径不使用)."""
        explicit = (
            self.search_single_aa_mod, self.search_multi_mod_k2,
            self.search_multi_mod_k3, self.search_two_aa,
            self.search_multi_loss,
        )
        if any(f is not None for f in explicit):
            return {
                "single_aa_mod": bool(self.search_single_aa_mod),
                "multi_mod_k2": bool(self.search_multi_mod_k2),
                "multi_mod_k3": bool(self.search_multi_mod_k3),
                "two_aa": bool(self.search_two_aa),
                "multi_loss": bool(self.search_multi_loss),
            }

        combo = self.combo_mode
        if search_combinations is not None:
            if isinstance(search_combinations, bool):
                combo = "single" if search_combinations else "off"
            else:
                combo = search_combinations
        if combo is None:
            combo = "single"
        if combo not in VALID_COMBO_MODES:
            raise ValueError(
                f"combo_mode 必须是 {VALID_COMBO_MODES} 之一, got {combo!r}")
        self.combo_mode = combo
        return {
            "single_aa_mod": combo != "off",
            "multi_mod_k2": combo in ("mixed", "aggressive"),
            "two_aa": combo in ("mixed", "aggressive"),
            "multi_mod_k3": combo == "aggressive",
            "multi_loss": combo == "multi_loss",
        }
