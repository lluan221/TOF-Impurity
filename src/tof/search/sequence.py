"""序列 → 分析视图 (SequenceModel 的轻量投影)."""
from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from ..model.sequence import parse_sequence
from ..residues import AMINO_ACID_RESIDUE, NONSTD_RESIDUE
from .models import SequenceView

_AA_VOCAB = set(AMINO_ACID_RESIDUE) | set(NONSTD_RESIDUE)
_AA_VOCAB_SORTED = sorted(_AA_VOCAB, key=len, reverse=True)


def _split_sequence(peptide: str) -> Tuple[str, ...]:
    """把 3-letter 拼接序列 (e.g. 'AlaTrpLeuGly') 拆为 AA 元组."""
    components: List[str] = []
    s = peptide
    while s:
        matched = False
        for v in _AA_VOCAB_SORTED:
            if s.startswith(v):
                components.append(v)
                s = s[len(v):]
                matched = True
                break
        if not matched:
            components.append(s[0])
            s = s[1:]
    return tuple(components)


def _parse_sequence_view(sequence: Optional[str]) -> Optional[SequenceView]:
    """从序列字符串提取分析视图.

    None / 空 / 纯分子量 / 解析失败 → None (调用方走"不过滤"路径).
    """
    if not sequence or not sequence.strip():
        return None
    s = sequence.strip()

    try:
        float(s)
        return None
    except ValueError:
        pass

    try:
        model = parse_sequence(s)
    except (ValueError, KeyError, IndexError):
        return None

    return SequenceView(
        aa_set=model.aa_set,
        aa_counts=model.aa_counts,
        ordered=model.main_chain,
        prot_scope=model.prot_scope,
        prot_label=model.prot_label,
        n_term_token=model.n_term_token,
        side_protection=model.side_protection_tokens,
        side_chains=model.side_chains,
    )


def _sequence_aa_set(sequence: Optional[str]) -> Optional[Set[str]]:
    """从序列提取 3-letter AA 集合. None/空/解析失败 → None (不过滤)."""
    view = _parse_sequence_view(sequence)
    return view.aa_set if view else None


def _sequence_aa_counts(sequence: Optional[str]) -> Optional[dict]:
    """从序列提取 3-letter AA 在主链中的出现次数.
    None/纯分子量/解析失败 → None (不约束缺失数量, 只生成 -1X)."""
    view = _parse_sequence_view(sequence)
    return view.aa_counts if view else None


def _sequence_ordered_components(sequence: Optional[str]) -> Optional[Tuple[str, ...]]:
    """从序列提取主链 AA 的有序元组.
    None/空/纯分子量/解析失败 → None (调用方走 subset 兜底)."""
    view = _parse_sequence_view(sequence)
    return view.ordered if view else None
