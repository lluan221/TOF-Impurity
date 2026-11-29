"""统一的「序列或分子量」输入解析 (CLI / GUI / 批量导入共用).

序列解析统一走 model.sequence.parse_sequence; 纯数字才回落到质量.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .model.sequence import SequenceModel, parse_sequence
from .parse import ComplexSequence

MIN_MASS = 50.0
MAX_MASS = 100000.0


@dataclass(frozen=True)
class ResolvedInput:
    """解析后的输入.

    sequence: complex 输入保留**完整原文** (保护基/端基/侧链不丢);
              简单序列保留归一化 3-letter; 纯质量输入为空串.
    model:    序列输入的统一模型 (纯质量时为 None).
    """
    mass: float
    sequence: str
    complex_sequence: Optional[ComplexSequence] = None
    model: Optional[SequenceModel] = None


def resolve_sequence_or_mass(raw: str) -> ResolvedInput:
    """解析用户输入: 复杂序列 / 1-letter / 3-letter / 分子量.

    Raises:
        ValueError: 空输入 / 复杂序列语法错误 / 无法识别 / 质量超出范围.
    """
    s = (raw or "").strip()
    if not s:
        raise ValueError("输入为空")

    # 含 '-' / '(' 的输入按序列解析; 语法错误直接上抛 (保留 -HN2 提示等)
    if "-" in s or "(" in s:
        model = parse_sequence(s)
        return ResolvedInput(model.total_mass, model.normalized,
                             model.complex_sequence, model)

    # 简单序列 (1-letter / 3-letter / 单残基)
    try:
        model = parse_sequence(s)
    except ValueError:
        pass
    else:
        return ResolvedInput(model.total_mass, model.normalized,
                             model.complex_sequence, model)

    # 纯质量
    try:
        mass = float(s)
    except ValueError as e:
        raise ValueError(f"无法识别为序列或分子量: {s!r}") from e
    if not (MIN_MASS <= mass <= MAX_MASS):
        raise ValueError(
            f"分子量 {mass:.4f} 超出合理范围 [{MIN_MASS:g}, {MAX_MASS:g}]")
    return ResolvedInput(mass, "")
