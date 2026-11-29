"""统一序列模型: 解析 / 质量 / 保护态 / 分析视图的唯一入口.

支持:
- 复杂序列:  H-Gly-Aib-Lys(Boc)-Asp-NH2 / Fmoc-Lys(ivDde)-OH
- 简单序列:  GAG / AlaTrpLeuGly / GFLK-NH2 / H-AWLG-OH
- 单残基:    K / Lys

`parse_complex_sequence()` 保留为复杂序列的底层解析器; 本模块负责
N/C 端剥离、简单序列归一化、以及给 analyze / SPPS / importers 的公共模型.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, Optional, Set, Tuple

from ..constants import WATER_MASS
from ..modifications import (C_TERM_SUFFIXES, FREE_SIDE_CHAIN, N_TERM_PREFIXES,
                             _SIDE_CHAIN_PROT_GROUPS, protection_loss_name)
from ..parse import ComplexSequence, ensure_no_c_term_typo, parse_complex_sequence
from ..sequence import _get_full_aa_dict, _normalize_sequence

MAX_RESIDUES = 200


@dataclass(frozen=True)
class SequenceModel:
    """一条序列的完整解析结果.

    main_chain 是 3-letter 残基元组; side_chains / side_protection 按主链下标存.
    ``complex_sequence`` 仅在复杂序列时给出 (兼容旧 ``print_parse_details``).
    """

    source: str
    main_chain: Tuple[str, ...]
    side_chains: Dict[int, Tuple[str, ...]] = field(default_factory=dict)
    side_protection: Dict[int, Tuple[Tuple[str, float], ...]] = field(
        default_factory=dict)
    n_term_token: str = ""
    c_term_token: str = ""
    n_term_desc: str = "自由氨基 (H-)"
    c_term_desc: str = "自由羧酸 (-OH)"
    n_term_correction: float = 0.0
    c_term_correction: float = 0.0
    total_mass: float = 0.0
    is_complex: bool = False
    complex_sequence: Optional[ComplexSequence] = None

    # ---------- 分析视图 ----------
    @property
    def normalized(self) -> str:
        """简单序列 → 3-letter 拼接; 复杂序列 → 原始文本 (保留保护基)."""
        return self.source if self.is_complex else "".join(self.main_chain)

    @property
    def aa_set(self) -> Set[str]:
        """主链 + 侧链残基 (去重)."""
        out: Set[str] = set(self.main_chain)
        for items in self.side_chains.values():
            out.update(items)
        return out

    @property
    def aa_counts(self) -> Dict[str, int]:
        """主链残基出现次数."""
        return dict(Counter(self.main_chain))

    @property
    def ordered(self) -> Tuple[str, ...]:
        """主链有序元组 (截断模式用)."""
        return self.main_chain

    @property
    def side_protection_tokens(self) -> Dict[int, Tuple[str, ...]]:
        """分析视图用: 下标 → 保护基 token 元组 (过滤 Free)."""
        out: Dict[int, Tuple[str, ...]] = {}
        for idx, items in self.side_protection.items():
            toks = tuple(t for t, _m in items if t != FREE_SIDE_CHAIN)
            if toks:
                out[idx] = toks
        return out

    @property
    def prot_scope(self) -> Dict[str, Tuple[str, ...]]:
        """「X 丢失」条目 → 可随哪些残基一起丢失."""
        scope: Dict[str, Tuple[str, ...]] = {}
        ntok = (self.n_term_token or "").rstrip("-")
        if ntok in _SIDE_CHAIN_PROT_GROUPS and self.main_chain:
            scope[protection_loss_name(ntok)] = (self.main_chain[0],)
        for idx, items in self.side_protection.items():
            if idx >= len(self.main_chain):
                continue
            for tok, _m in items:
                if tok != FREE_SIDE_CHAIN:
                    scope[protection_loss_name(tok)] = (self.main_chain[idx],)
        return scope

    @property
    def prot_label(self) -> Optional[str]:
        """可读标签: 保护基全部集中在首残基时给出 (如 Fmoc-Lys(ivDde))."""
        ntok = (self.n_term_token or "").rstrip("-")
        first_side = self.side_protection.get(0, ())
        if (self.main_chain and first_side
                and len(self.side_protection) == 1):
            first_tokens = [t for t, _m in first_side
                            if t != FREE_SIDE_CHAIN]
            if first_tokens:
                prefix = f"{ntok}-" if ntok in _SIDE_CHAIN_PROT_GROUPS else ""
                return (f"{prefix}{self.main_chain[0]}"
                        f"({'-'.join(first_tokens)})")
        return None


def _split_n_term_prefix(s: str) -> Tuple[str, str]:
    """剥掉 N 端前缀 → (prefix token, 剩余主体). 长前缀优先."""
    for prefix in sorted(N_TERM_PREFIXES, key=len, reverse=True):
        if prefix and s.startswith(prefix):
            return prefix, s[len(prefix):]
    return "", s


def _match_c_term(body: str) -> Tuple[str, float, str]:
    """匹配 C 端后缀 → (suffix, 质量修正, 描述). 长后缀优先."""
    for suffix in sorted(C_TERM_SUFFIXES, key=len, reverse=True):
        if suffix and body.endswith(suffix) and len(body) > len(suffix):
            desc, corr = C_TERM_SUFFIXES[suffix]
            return suffix, corr, desc
    return "", 0.0, "自由羧酸 (-OH)"


def _from_complex(source: str) -> SequenceModel:
    cs = parse_complex_sequence(source)
    return SequenceModel(
        source=source,
        main_chain=tuple(cs.main_chain),
        side_chains={i: tuple(v) for i, v in cs.side_chains.items()},
        side_protection={i: tuple((t, m) for t, m in v)
                         for i, v in cs.side_protection.items()},
        n_term_token=cs.n_term_token,
        c_term_token=cs.c_term_token,
        n_term_desc=cs.n_term,
        c_term_desc=cs.c_term,
        n_term_correction=cs.n_term_correction,
        c_term_correction=cs.c_term_correction,
        total_mass=cs.total_mass,
        is_complex=True,
        complex_sequence=cs,
    )


def _from_simple(source: str, prefix: str, body: str,
                 suffix: str, c_corr: float, c_desc: str) -> SequenceModel:
    full = _get_full_aa_dict()
    if body in full:
        # 单残基 (含 4-letter AEEA / C20 等)
        main = (body,)
    else:
        seq3 = _normalize_sequence(body)
        if not seq3 or len(seq3) % 3 != 0:
            raise ValueError(f"无法识别序列: {source!r}")
        main = tuple(seq3[i:i + 3] for i in range(0, len(seq3), 3))
    if not main:
        raise ValueError(f"序列 '{source}' 没有可用的残基")
    if len(main) > MAX_RESIDUES:
        raise ValueError(f"序列过长 ({len(main)} 残基, 上限 {MAX_RESIDUES})")
    for aa in main:
        if aa not in full:
            raise ValueError(f"未知氨基酸: '{aa}' (输入 {source!r})")

    n_desc, n_corr = N_TERM_PREFIXES.get(prefix, ("自由氨基 (H-)", 0.0))
    total = sum(full[aa] for aa in main) + WATER_MASS + n_corr + c_corr
    return SequenceModel(
        source=source,
        main_chain=main,
        n_term_token=prefix,
        c_term_token=suffix,
        n_term_desc=n_desc,
        c_term_desc=c_desc,
        n_term_correction=n_corr,
        c_term_correction=c_corr,
        total_mass=round(total, 4),
        is_complex=False,
    )


def parse_sequence(source: str) -> SequenceModel:
    """唯一序列解析入口.

    Raises:
        ValueError: 空输入 / '-HN2' 笔误 / 未知残基 / 无法识别.
    """
    if not isinstance(source, str):
        raise ValueError(f"序列必须是字符串, got {type(source).__name__}")
    s = source.strip()
    if not s:
        raise ValueError("序列为空")
    ensure_no_c_term_typo(s)

    prefix, body = _split_n_term_prefix(s)
    if not body.strip():
        raise ValueError(f"序列 '{s}' 只有 N 端前缀, 没有残基")
    suffix, c_corr, c_desc = _match_c_term(body)
    if suffix:
        body = body[:-len(suffix)]
    if not body.strip():
        raise ValueError(f"序列 '{s}' 剥掉端基后没有残基")

    if "-" in body or "(" in body:
        return _from_complex(s)
    return _from_simple(s, prefix, body, suffix, c_corr, c_desc)
