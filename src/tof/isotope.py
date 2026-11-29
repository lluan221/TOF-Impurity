"""同位素包络顶点 (v8.4).

ESI-TOF 软件提取到的峰通常不是单同位素峰 M, 而是同位素包络里最高的那个峰
(顶点). 顶点位置由碳数决定: 13C 丰度 1.07%, Binomial(n_C, p) 的众数是
floor((n_C + 1) * p). 其他重同位素 (15N/18O/34S) 的卫星峰离纯 13C 峰
< 0.01 Da, 在 0.02 Da 容差内不影响匹配.

    >>> apex_index(36)   # 7 肽
    0
    >>> apex_index(121)  # 20 肽
    1
    >>> apex_index(227)  # 40 肽
    2

ponytail: 只算碳的 Binomial 众数, 不做全元素卷积. 若以后遇到高含硫肽
(多个 Cys) 顶点稳定偏 1, 再换成 C/H/N/O/S 全卷积 (isotope_distribution).
"""
from __future__ import annotations

from math import floor
from typing import Dict, List, Tuple

C13_SHIFT: float = 1.00335484
C13_ABUNDANCE: float = 0.0107


def carbon_count(comp: Dict[str, float] | None) -> int:
    """元素组成 dict → 碳原子数 (负值/非数字 → 0)."""
    if not comp:
        return 0
    try:
        n = int(round(float(comp.get("C", 0.0))))
    except (TypeError, ValueError):
        return 0
    return max(0, n)


def apex_index(carbon: int) -> int:
    """13C 个数 = Binomial(n, p) 的众数 floor((n+1)p)."""
    if carbon <= 0:
        return 0
    return max(0, floor((carbon + 1) * C13_ABUNDANCE))


def apex_shift(carbon: int) -> float:
    """顶点相对单同位素的质量偏移 (Da)."""
    return apex_index(carbon) * C13_SHIFT


def isotopologue_shifts(carbon: int, window: int = 1) -> List[Tuple[int, float]]:
    """顶点及两侧 window 个同位素峰的 (rank, shift).

    rank = 0 是顶点, 1 是最近的邻峰 (左右各一个), 2 次之 ...
    只保留碳数 >= 0 的偏移.
    """
    if window < 0:
        raise ValueError("window 必须 >= 0")
    k0 = apex_index(carbon)
    out: List[Tuple[int, float]] = []
    for off in range(-window, window + 1):
        k = k0 + off
        if k >= 0:
            out.append((abs(off), k * C13_SHIFT))
    out.sort(key=lambda item: (item[0], item[1]))
    return out
