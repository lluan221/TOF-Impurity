"""肽段字典 (n=2/3/4 残基组合), 模块加载时构建.

依赖 sequence.build_peptide_dict, 必须 data.py 加载完后才能跑.
"""
from __future__ import annotations

import time
from typing import Dict

from .sequence import build_peptide_dict

_T0 = time.time()
PEPTIDE_DBS: Dict[int, Dict[str, float]] = {
    2: build_peptide_dict(2),
    3: build_peptide_dict(3),
    4: build_peptide_dict(4),
}
_BUILD_TIME = time.time() - _T0


def get_dict_stats() -> str:
    """返回字典统计信息 (供诊断用)."""
    total = sum(len(d) for d in PEPTIDE_DBS.values())
    parts = ", ".join(f"{n}肽 {len(d)}" for n, d in PEPTIDE_DBS.items())
    return f"{parts}, 共 {total} 条 (构建耗时 {_BUILD_TIME:.4f}s)"