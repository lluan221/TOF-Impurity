"""候选发射 / 命名 / 排序辅助."""
from __future__ import annotations

import re
from typing import List, Optional

from .models import MatchCandidate

_LOSS_SUFFIX = " 丢失"
_PROTECTION_RESIDUE_SUFFIX = " residue"


def _emit_match(out, *, name: str, description: str,
                mass_delta: float, delta_m: float, category: str,
                eff_tol: Optional[float] = None,
                plausibility: int = 50,
                plausibility_reason: str = "") -> None:
    """append MatchCandidate (mass_delta/deviation 由 __post_init__ 自动 round 到 4 位).

    eff_tol 不传 → matched=True (combo 路径, 调用方已预过滤).
    eff_tol 传了  → matched 由 |delta_m - mass_delta| <= eff_tol 自动决定 (inline 路径).
    plausibility  → v8.3 可能性分 (0-100).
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
        plausibility=plausibility,
        plausibility_reason=plausibility_reason,
    ))


def _signed_mod_name(name: str) -> str:
    """展示用: 负质量的「X 丢失」条目显示为「-X」, 与「-Lys」同号惯例一致."""
    if name.endswith(_LOSS_SUFFIX):
        return "-" + name[:-len(_LOSS_SUFFIX)]
    return name


def _join_names(parts) -> str:
    """拼接展示名: 已带 '-' 的项用空格连接 (如 '-Lys - Fmoc'), 其余用 ' + '."""
    out = ""
    for p in parts:
        if not p:
            continue
        if not out:
            out = p
        elif p.startswith("-"):
            out += " " + p
        else:
            out += " + " + p
    return out


_COMPONENT_SPLIT_RE = re.compile(r"\s+\+\s*|\s+-\s*|,\s+")


def _candidate_component_count(c: MatchCandidate) -> int:
    """按语义返回候选的组分数, 用于排序.

    组合名可能是 "A + B" / "-Lys -Fmoc -ivDde" / "-Ala, Lys + Acetate adduct"
    / v8.3 "-C20-Glu-Glu +6Glu + Ac" 四种写法; 统一按顶层分隔符切分.
    """
    if not c.category.startswith("组合"):
        return 1
    parts = [p for p in _COMPONENT_SPLIT_RE.split(c.name) if p.strip()]
    return max(1, len(parts))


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
