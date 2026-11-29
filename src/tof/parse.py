"""复杂序列解析: N-端保护 / 侧链 / C-端酰胺.

公开 API: ``parse_complex_sequence``, ``print_parse_details``, ``ComplexSequence``.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Tuple

from .constants import WATER_MASS
from .modifications import (FREE_SIDE_CHAIN, N_TERM_PREFIXES, C_TERM_SUFFIXES,
                            _SIDE_CHAIN_PROT_GROUPS)
from .sequence import _get_full_aa_dict
from .residues import AA_1TO3


@dataclass
class ComplexSequence:
    """复杂序列解析结果."""
    n_term: str
    c_term: str
    main_chain: List[str]
    side_chains: Dict[int, List[str]]
    side_protection: Dict[int, List[Tuple[str, float]]]
    n_term_correction: float
    c_term_correction: float
    total_mass: float
    # v6.1: 实际前缀/后缀 token (上面的 n_term/c_term 是中文描述, 不能当 token 用)
    n_term_token: str = ""
    c_term_token: str = ""


def _parse_residue_token(tok: str) -> str:
    """token → 3-letter 残基名. 支持 1-letter / 3-letter / 4-letter (AEEA) / 混合大小写."""
    tok = tok.strip()
    if not tok:
        raise ValueError("空 token")
    full_dict = _get_full_aa_dict()
    upper = tok.upper()

    if len(tok) == 1 and upper in AA_1TO3:
        return AA_1TO3[upper]
    if upper in full_dict:
        return upper
    if tok in full_dict:
        return tok
    raise ValueError(f"无法识别的残基: '{tok}'")


def ensure_no_c_term_typo(s: str) -> None:
    """v6.1: '-HN2' 是 '-NH2' 的常见笔误 — 只提示, 不按酰胺解析."""
    if s.strip().upper().endswith("-HN2"):
        raise ValueError(
            "C 端酰胺应写作 '-NH2'；'-HN2' 疑似笔误（未按酰胺解析）")


def parse_complex_sequence(input_str: str) -> ComplexSequence:
    """解析复杂序列: 'H-Tyr-Aib-...-Lys(AEEA-AEEA-gGlu-C20)-NH2'.

    支持语法: N-端前缀, C-端后缀, 主链 '-', 括号侧链 (残基 或 保护基).
    """
    s = input_str.strip()
    if not s:
        raise ValueError("序列为空")
    ensure_no_c_term_typo(s)

    # 1) N-端前缀 (按长度倒序匹配, 避免误匹配)
    n_term = ''
    n_term_correction = 0.0
    n_term_desc = '自由氨基 (H-)'
    for prefix in sorted(N_TERM_PREFIXES.keys(), key=len, reverse=True):
        if prefix and s.startswith(prefix):
            n_term = prefix
            n_term_desc, n_term_correction = N_TERM_PREFIXES[prefix]
            s = s[len(prefix):]
            break

    # 2) C-端后缀
    c_term = ''
    c_term_correction = 0.0
    c_term_desc = '自由羧酸 (-OH)'
    for suffix in sorted(C_TERM_SUFFIXES.keys(), key=len, reverse=True):
        if suffix and s.endswith(suffix):
            c_term = suffix
            c_term_desc, c_term_correction = C_TERM_SUFFIXES[suffix]
            s = s[:-len(suffix)]
            break

    if not s:
        raise ValueError("剥除 N/C 端后主链为空")

    # 3) 切分主链 (按 '-' 但跳过括号内 '-')
    tokens = re.split(r'-(?![^(]*\))', s)
    tokens = [t.strip() for t in tokens if t.strip()]
    if not tokens:
        raise ValueError("主链 token 列表为空")

    # 4) 处理每个 token (可能含 '(side_chain)')
    main_chain: List[str] = []
    side_chains: Dict[int, List[str]] = {}
    side_protection: Dict[int, List[Tuple[str, float]]] = {}
    full_dict = _get_full_aa_dict()

    for tok in tokens:
        if '(' in tok:
            head_end = tok.index('(')
            tail_end = tok.rindex(')')
            if tail_end != len(tok) - 1:
                raise ValueError(f"括号位置异常 (token '{tok}')")
            residue_tok = tok[:head_end]
            side_str = tok[head_end + 1:tail_end]

            main_aa = _parse_residue_token(residue_tok)
            side_items = [t for t in side_str.split('-') if t.strip()]
            if not side_items:
                raise ValueError(f"空侧链 (token '{tok}')")

            # 分流: 保护基 (附加质量) / 显式无保护哨兵 / 侧链残基 (参与求和)
            res_list: List[str] = []
            prot_list: List[Tuple[str, float]] = []
            for item in side_items:
                if item == FREE_SIDE_CHAIN:
                    # v6.0: Free = "这个残基明确不加保护基" (质量 0).
                    # 必须记进 side_protection, 否则 SPPS 自动保护基会把它加回来.
                    prot_list.append((FREE_SIDE_CHAIN, 0.0))
                elif item in _SIDE_CHAIN_PROT_GROUPS:
                    prot_list.append((item, _SIDE_CHAIN_PROT_GROUPS[item]))
                else:
                    res_list.append(_parse_residue_token(item))
            for r in res_list:
                if r not in full_dict:
                    raise ValueError(f"未知侧链残基: '{r}'")

            main_chain.append(main_aa)
            if res_list:
                side_chains[len(main_chain) - 1] = res_list
            if prot_list:
                side_protection[len(main_chain) - 1] = prot_list
        else:
            main_chain.append(_parse_residue_token(tok))

    # 5) 校验主链残基
    for aa in main_chain:
        if aa not in full_dict:
            raise ValueError(f"未知主链残基: '{aa}'")

    # 6) 计算质量 (残基已为脱水形式, 加 1 H2O 闭合两端)
    main_residue_sum = sum(full_dict[aa] for aa in main_chain)
    side_residue_sum = sum(
        full_dict[aa] for side_list in side_chains.values() for aa in side_list
    )
    side_protection_sum = sum(
        mass for prot_list in side_protection.values() for _, mass in prot_list
    )

    total = (main_residue_sum
             + side_residue_sum
             + side_protection_sum
             + WATER_MASS
             + n_term_correction
             + c_term_correction)

    return ComplexSequence(
        n_term=n_term_desc,
        c_term=c_term_desc,
        main_chain=main_chain,
        side_chains=side_chains,
        side_protection=side_protection,
        n_term_correction=n_term_correction,
        c_term_correction=c_term_correction,
        total_mass=round(total, 4),
        n_term_token=n_term,
        c_term_token=c_term,
    )


def print_parse_details(cs: ComplexSequence) -> None:
    """打印复杂序列解析明细."""
    print(f"  N-端:        {cs.n_term} (修正 {cs.n_term_correction:+.4f} Da)")
    print(f"  C-端:        {cs.c_term} (修正 {cs.c_term_correction:+.4f} Da)")
    print(f"  主链残基数:  {len(cs.main_chain)}")
    print(f"  主链序列:    {'-'.join(cs.main_chain)}")
    if cs.side_chains:
        print("  侧链:")
        for idx, side_list in cs.side_chains.items():
            anchor = cs.main_chain[idx]
            print(f"    位置 {idx + 1} ({anchor}): {'-'.join(side_list)} "
                  f"({len(side_list)} 个残基)")
    else:
        print("  侧链:        (无)")
    if cs.side_protection:
        print("  侧链保护基:")
        for idx, prot_list in cs.side_protection.items():
            anchor = cs.main_chain[idx]
            prot_str = ', '.join(f"{tok}({mass:+.4f})" for tok, mass in prot_list)
            print(f"    位置 {idx + 1} ({anchor}): {prot_str}")
    print(f"  总分子量:    {cs.total_mass:.4f} Da")