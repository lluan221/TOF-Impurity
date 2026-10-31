"""SPPS 逐 cycle 精确分子量 (v5.3 新增, v5.4 扩展, v6.0 修 bug).

给定肽序列, 按 SPPS 合成顺序 (C→N) 逐 cycle 给出"裂下来"的精确分子量. 三种形式:

- 裸肽 (bare)        : 完全脱保护 + 完全裂解后的肽 → 对应 MS 谱上的截短杂质峰
- 带Fmoc (fmoc)      : 只带 N 端 Fmoc, 侧链保护基已脱 (对照列)
- 带Fmoc+侧链 (mid)  : 偶联完成、尚未脱保护 (N 端 Fmoc + 各残基侧链保护基)

约定:
- cycle 1 = C 端残基 (SPPS 从 C 端往 N 端接), cycle N = N 端残基.
- 侧链保护基默认按 Fmoc-SPPS 惯例自动套用 (DEFAULT_SIDE_PROTECTION);
  序列里显式写的 (如 Lys(Dde)) 优先.
- C 端形式复用现有 C_TERM_SUFFIXES (-OH / -NH2 / -OMe ...), 三种形式用同一个值.
- 残基质量 / 端基修正 / 保护基质量全部复用现有表, 本模块不另立数值.

v5.4 新增:
- `parse_spps` / `format_sequence`: 序列文本 ↔ 结构互转 (GUI 的保护基下拉框靠它
  把表格里的选择实时写回序列文本).
- `common_protections`: 各残基的侧链保护基候选 (下拉框内容), 来自
  data/modifications.csv 的 side_chain_prot 行 applies_to 列 (改 CSV 即生效).

v6.0 修复:
- `Free` 哨兵 token: 序列里写 `Lys(Free)` = 该残基明确不加侧链保护基,
  自动保护基不再覆盖 (GUI 下拉清空 / 选 Free 时写入).
- 累计序列列 / 「填入杂质解析」保留侧链残基 (如 AEEA-gGlu), 只剥掉保护基.

公开 API: ``spps_cycles``, ``parse_spps``, ``format_sequence``, ``common_protections``,
``SppsResult``, ``SppsCycle``, ``SppsParse``, ``export_spps_csv``.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .constants import WATER_MASS
from .modifications import (C_TERM_SUFFIXES, FREE_SIDE_CHAIN, N_TERM_PREFIXES,
                            _SIDE_CHAIN_PROT_APPLIES_TO, _SIDE_CHAIN_PROT_GROUPS)
from .parse import parse_complex_sequence
from .sequence import _get_full_aa_dict, _normalize_sequence, predict_mz

# N 端 Fmoc 质量 (中间体 N 端保护基) — 复用 N_TERM_PREFIXES 的数值
FMOC_MASS: float = N_TERM_PREFIXES["Fmoc-"][1]

# 默认侧链保护策略 (Fmoc-SPPS 惯例): AA 3-letter → 保护基 token
# token 必须在 _SIDE_CHAIN_PROT_GROUPS 里 (质量从那里取, 不重复定义数值).
# 非标残基按同类型标准残基类比 (Orn/Dab/Dap/Hyl ≈ Lys, Pen/Sec ≈ Cys ...).
DEFAULT_SIDE_PROTECTION: Dict[str, str] = {
    "Lys": "Boc",    # 侧链 ε-NH2
    "Orn": "Boc",    # δ-NH2
    "Dab": "Boc",    # γ-NH2
    "Dap": "Boc",    # β-NH2
    "Hyl": "Boc",    # ε-NH2 (+羟基)
    "His": "Boc",    # 咪唑 N
    "Trp": "Boc",    # 吲哚 N
    "Pyl": "Boc",    # 吡咯啉亚胺 N
    "Cys": "Trt",    # 巯基
    "Pen": "Trt",    # 巯基
    "Sec": "Trt",    # 硒醇
    "Ser": "tBu",    # 羟基
    "Thr": "tBu",    # 羟基
    "Tyr": "tBu",    # 酚羟基
    "Hyp": "tBu",    # 羟基
    "Asp": "OtBu",   # 侧链羧基酯
    "Glu": "OtBu",   # 侧链羧基酯
    "Aad": "OtBu",   # 侧链羧基酯
    "gGlu": "OtBu",  # 侧链羧基酯
    "Arg": "Pbf",    # 胍基
    "Cit": "Pbf",    # 脲基
    "Asn": "Trt",    # 酰胺
    "Gln": "Trt",    # 酰胺
}

# GUI 下拉候选 = 侧链保护基表里"适用残基含该残基"的 token.
# 唯一真源 = data/modifications.csv 的 side_chain_prot 行 applies_to 列
# (改 CSV → 重启即可生效, 不需重打包). 侧链没有反应性官能团的残基
# (Phe/Leu/Ile/Val/Met/Ala/Gly/Pro/Nle/Nva/Phg/Sar/Bla/Aib/C20 ...) 不在
# 任何 token 的适用列表里 → GUI 不给它们弹下拉框.
# N 端前缀里算"保护基"而非最终修饰的 (最终产物里会被脱掉)
_N_TERM_PROTECTION_PREFIXES = frozenset({"Fmoc-"})


@dataclass(frozen=True)
class SppsCycle:
    """单个 cycle 的计算结果."""

    cycle: int                                  # 1-based, cycle 1 = C 端残基
    residue: str                                # 本 cycle 接上的残基 (3-letter)
    protections: Tuple[str, ...]                # 该残基上的侧链保护基 token
    sequence: str                               # 截至本 cycle 的累计序列 (N→C, '-' 分隔)
    mass_bare: float                            # 脱保护 + 完全裂解后的质量 (Da)
    mass_fmoc: float                            # 只带 N 端 Fmoc 的质量 (Da, 无侧链保护基)
    mass_intermediate: float                    # 树脂上中间体质量 (Da, 含 Fmoc + 侧链保护基)


@dataclass(frozen=True)
class SppsParse:
    """序列解析结果 (供 GUI 把「表格行」映射到「残基位置」)."""

    prefix: str                                 # N 端前缀 token ("" / "H-" / "Ac-" ...)
    c_suffix: str                               # C 端后缀 token ("" / "-OH" / "-NH2" ...)
    main_chain: Tuple[str, ...]                 # N→C 残基 (3-letter)
    side_chains: Dict[int, Tuple[str, ...]]     # 侧链附加残基 (如 AEEA-gGlu)
    side_protection: Dict[int, Tuple[str, ...]]  # 序列里显式写的保护基
    n_corr: float                               # N 端前缀质量修正
    c_corr: float                               # C 端后缀质量修正

    @property
    def n_desc(self) -> str:
        """N 端描述."""
        return N_TERM_PREFIXES.get(self.prefix, ("自由氨基 (H-)", 0.0))[0]

    @property
    def c_desc(self) -> str:
        """C 端描述."""
        return C_TERM_SUFFIXES.get(self.c_suffix, ("自由羧酸 (-OH)", 0.0))[0]

    @property
    def n_is_protection(self) -> bool:
        """N 端前缀是不是"最终会被脱掉"的保护基 (Fmoc-)."""
        return self.prefix in _N_TERM_PROTECTION_PREFIXES


@dataclass(frozen=True)
class SppsResult:
    """整条序列的逐 cycle 计算结果."""

    cycles: Tuple[SppsCycle, ...]
    parse: SppsParse                            # 序列解析结果 (含 main_chain / 端基)
    auto_protection: bool                       # 是否自动套用了侧链保护基

    @property
    def final_mass_bare(self) -> float:
        """最后一个 cycle (= 完整产物, 脱保护) 的质量."""
        return self.cycles[-1].mass_bare

    @property
    def final_mass_fmoc(self) -> float:
        """最后一个 cycle 的带 Fmoc 质量 (不带侧链保护基)."""
        return self.cycles[-1].mass_fmoc

    @property
    def final_mass_intermediate(self) -> float:
        """最后一个 cycle 的中间体质量 (仍带侧链保护基)."""
        return self.cycles[-1].mass_intermediate

    @property
    def n_term(self) -> str:
        """N 端描述."""
        return self.parse.n_desc

    @property
    def c_term(self) -> str:
        """C 端描述."""
        return self.parse.c_desc


def _clean_sequence(sequence: str) -> str:
    """序列文本清洗: 非字符串 → ValueError; 去 BOM / 空白."""
    if sequence is None:
        return ""
    if not isinstance(sequence, str):
        raise ValueError(f"序列必须是字符串, got {type(sequence).__name__}")
    # lstrip("﻿"): 从带 BOM 的文件粘贴的序列 (checklist 教训 #2/#10)
    return sequence.strip().lstrip("﻿").strip()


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


def _token_residues(token: str, offset: int = 0) -> List[str]:
    """一个 token → 残基列表 (1-letter / 3-letter / 3-letter 拼接串).

    归一化规则与主程序 _normalize_sequence 完全一致 (含大小写处理),
    免得同一序列在两个页面算出不同结果.
    """
    full = _get_full_aa_dict()
    if token in full:
        return [token]
    seq3 = _normalize_sequence(token)
    if not seq3:
        raise ValueError(f"残基为空 (位置 {offset + 1})")
    out: List[str] = []
    for i in range(0, len(seq3), 3):
        tok = seq3[i:i + 3]
        if tok not in full:
            raise ValueError(f"未知氨基酸: '{tok}' (位置 {offset + i // 3 + 1})")
        out.append(tok)
    return out


def _parse_body(body: str):
    """解析序列主体 → (main_chain, side_chains, side_protection, c_suffix, c_corr, c_desc).

    先剥 C 端后缀 (这样 1-letter + 后缀 "GFLK-NH2" 也能解析), 再:
    - 含 '(' → 复杂序列解析 (Lys(Boc) / Lys(AEEA-gGlu) 等)
    - 否则按 '-' 切分, 每段用主程序的归一化规则展开
    """
    suffix, c_corr, c_desc = _match_c_term(body)
    if suffix:
        body = body[:-len(suffix)]

    if "(" in body:
        cs = parse_complex_sequence(body)
        prot = {i: tuple(tok for tok, _m in lst)
                for i, lst in cs.side_protection.items()}
        chains = {i: tuple(lst) for i, lst in cs.side_chains.items()}
        return cs.main_chain, chains, prot, suffix, c_corr, c_desc

    main: List[str] = []
    for part in body.split("-"):
        part = part.strip()
        if not part:
            continue
        main.extend(_token_residues(part, len(main)))
    if not main:
        raise ValueError("没有可用的残基")
    return main, {}, {}, suffix, c_corr, c_desc


def parse_spps(sequence: str) -> SppsParse:
    """解析 SPPS 序列 → SppsParse (只解析, 不算质量).

    Raises:
        ValueError: 序列为空 / 不是字符串 / 未知氨基酸 / 剥掉 N 端前缀后没有残基.
    """
    seq = _clean_sequence(sequence)
    if not seq:
        raise ValueError("序列为空")

    prefix, body = _split_n_term_prefix(seq)
    if not body.strip():
        raise ValueError(f"序列 '{seq}' 只有 N 端前缀, 没有残基")

    main_chain, side_chains, side_protection, c_suffix, c_corr, c_desc = _parse_body(body)
    if not main_chain:
        raise ValueError(f"序列 '{seq}' 没有可用的残基")

    n_corr = N_TERM_PREFIXES.get(prefix, ("", 0.0))[1]
    return SppsParse(
        prefix=prefix,
        c_suffix=c_suffix,
        main_chain=tuple(main_chain),
        side_chains=side_chains,
        side_protection=side_protection,
        n_corr=n_corr,
        c_corr=c_corr,
    )


def _chain_residue_text(parse: SppsParse, i: int) -> str:
    """单个残基的链文本 (含侧链残基, 不含保护基) — 累计序列列用."""
    aa = parse.main_chain[i]
    items = parse.side_chains.get(i, ())
    return f"{aa}({'-'.join(items)})" if items else aa


def _residue_text(parse: SppsParse, i: int,
                  prot_map: Optional[Dict[int, str]] = None) -> str:
    """单个残基的完整文本 (侧链 + 保护基).

    prot_map 命中 i 时用 prot_map[i] ("" = 剥掉保护基, 保留侧链);
    否则沿用 parse 里显式写的保护基 (含 Free 哨兵).
    """
    aa = parse.main_chain[i]
    items: List[str] = list(parse.side_chains.get(i, ()))
    if prot_map is not None and i in prot_map:
        tok = prot_map[i]
        if tok:
            items.append(tok)
    else:
        items.extend(parse.side_protection.get(i, ()))
    return f"{aa}({'-'.join(items)})" if items else aa


def format_sequence(parse: SppsParse,
                    prot_map: Optional[Dict[int, str]] = None,
                    *, prefix: Optional[str] = None,
                    start: int = 0) -> str:
    """把解析结果重新拼成序列文本 (GUI 的保护基下拉框靠它写回文本).

    Args:
        parse: 解析结果.
        prot_map: 残基下标 (N→C) → 保护基 token; "" = 剥掉保护基 (侧链残基保留),
            FREE_SIDE_CHAIN ("Free") = 显式无保护基 (写回文本后自动保护基不再覆盖).
            没给到的下标沿用 parse 里显式写的保护基.
        prefix: 覆盖 N 端前缀 (None = 沿用 parse.prefix). 跨页面搬序列时用
            "H-" 剥掉 Fmoc- 这类保护基.
        start: 从哪个残基下标开始拼 (0 = 整条; SPPS 截短序列用 n-cycle).

    Returns:
        序列文本, 格式与 parse_complex_sequence 一致 (可再次被解析).
    """
    pfx = parse.prefix if prefix is None else prefix
    parts = [_residue_text(parse, i, prot_map)
             for i in range(start, len(parse.main_chain))]
    return f"{pfx}{'-'.join(parts)}{parse.c_suffix}"


def common_protections(aa: str) -> Tuple[str, ...]:
    """某残基常用的侧链保护基 (下拉框候选).

    候选 = 保护基表里"适用残基含 aa"的 token (顺序 = 保护基表顺序).
    空元组 = 该残基侧链没有反应性官能团 (Phe/Leu/Ile/... ), 不该弹下拉框.
    """
    return tuple(tok for tok, residues in _SIDE_CHAIN_PROT_APPLIES_TO.items()
                 if aa in residues)


def has_side_protection(aa: str) -> bool:
    """该残基的侧链能不能带保护基 (Phe/Leu/... → False)."""
    return bool(common_protections(aa))


def is_protection(token: str) -> bool:
    """token 是否是已知保护基 (自定义输入时的校验)."""
    return token == FREE_SIDE_CHAIN or token in _SIDE_CHAIN_PROT_GROUPS


def known_protections() -> Tuple[str, ...]:
    """所有已知保护基 token + Free 哨兵 (排序)."""
    return tuple(sorted({*_SIDE_CHAIN_PROT_GROUPS, FREE_SIDE_CHAIN}))


def _resolve_protections(main_chain: List[str],
                         side_protection: Dict[int, Tuple[str, ...]],
                         side_chains: Dict[int, Tuple[str, ...]],
                         auto: bool) -> List[Tuple[str, ...]]:
    """逐残基定保护基 token: 序列显式写的优先, 否则按惯例自动套.

    侧链已被接枝基团占用的残基 (如 Lys(AEEA-gGlu)) 不再自动加保护基 ——
    那个反应性官能团已经被别的基团占了.
    """
    out: List[Tuple[str, ...]] = []
    for i, aa in enumerate(main_chain):
        explicit = side_protection.get(i)
        if explicit:
            out.append(tuple(tok for tok in explicit))
            continue
        if side_chains.get(i):
            out.append(())
            continue
        if auto:
            tok = DEFAULT_SIDE_PROTECTION.get(aa)
            if tok and tok in _SIDE_CHAIN_PROT_GROUPS:
                out.append((tok,))
                continue
        out.append(())
    return out


def spps_cycles(sequence: str, *, auto_protection: bool = True) -> SppsResult:
    """按 SPPS 合成顺序逐 cycle 计算精确分子量.

    Args:
        sequence: 肽序列. 支持 1-letter ("GFLK") / 3-letter ("GlyPheLeuLys") /
            复杂序列 ("H-Gly-Phe-Leu-Lys-OH", "H-Gly-Lys(Dde)-OH").
        auto_protection: 是否自动套用默认侧链保护基 (Fmoc-SPPS 惯例).

    Returns:
        SppsResult (cycles 顺序 = 合成顺序, cycle 1 = C 端残基).

    Raises:
        ValueError: 序列为空 / 未知氨基酸 / 剥掉 N 端前缀后没有残基.
    """
    parse = parse_spps(sequence)
    main_chain = list(parse.main_chain)
    n = len(main_chain)

    # 最终产物 N 端: Fmoc- 是保护基 (会被脱掉) → 0; Ac-/Boc-/Z- 等是真实修饰 → 保留
    n_final = 0.0 if parse.prefix in _N_TERM_PROTECTION_PREFIXES else parse.n_corr
    # 中间体 N 端: 最后一个 cycle 用真实修饰 (Ac- 之类的封端), 其余 cycle 是 Fmoc
    use_prefix_at_final = (parse.prefix not in _N_TERM_PROTECTION_PREFIXES
                           and parse.n_corr != 0.0)

    protections = _resolve_protections(list(main_chain), parse.side_protection,
                                       parse.side_chains, auto_protection)
    full = _get_full_aa_dict()

    base = 0.0    # 残基累计 (含侧链残基)
    prot = 0.0    # 保护基累计
    cycles: List[SppsCycle] = []

    for k in range(1, n + 1):
        idx = n - k                      # 本 cycle 接上的残基 (N→C 下标)
        aa = main_chain[idx]
        base += full[aa]
        for extra in parse.side_chains.get(idx, ()):
            base += full[extra]
        # Free 是 0 质量哨兵 (不在保护基表里), get(..., 0.0) 兼容它
        prot += sum(_SIDE_CHAIN_PROT_GROUPS.get(t, 0.0) for t in protections[idx])

        n_mid = parse.n_corr if (k == n and use_prefix_at_final) else FMOC_MASS
        bare = base + WATER_MASS + parse.c_corr + (n_final if k == n else 0.0)
        fmoc = base + WATER_MASS + parse.c_corr + n_mid
        mid = fmoc + prot

        cycles.append(SppsCycle(
            cycle=k,
            residue=aa,
            protections=protections[idx],
            # v6.0: 累计序列必须带侧链残基 (AEEA-gGlu 等), 否则和裸肽质量对不上
            sequence="-".join(_chain_residue_text(parse, i)
                              for i in range(n - k, n)),
            mass_bare=round(bare, 4),
            mass_fmoc=round(fmoc, 4),
            mass_intermediate=round(mid, 4),
        ))

    return SppsResult(
        cycles=tuple(cycles),
        parse=parse,
        auto_protection=bool(auto_protection),
    )


def _mz_columns(mass: float) -> Tuple[str, str]:
    """(m/z z=1, m/z z=2) 字符串."""
    mzs = predict_mz(mass, max_charge=2)
    return f"{mzs[0][1]:.4f}", f"{mzs[1][1]:.4f}"


def export_spps_csv(result: SppsResult, filepath: str) -> None:
    """导出逐 cycle 表到 CSV (UTF-8 BOM, Excel 直接打开)."""
    final_b = result.final_mass_bare
    final_f = result.final_mass_fmoc
    final_m = result.final_mass_intermediate
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["# SPPS 逐 cycle 精确分子量"])
        w.writerow(["# N-端", result.n_term, "C-端", result.c_term,
                    "自动侧链保护基", "是" if result.auto_protection else "否"])
        w.writerow(["cycle", "接上残基", "保护基", "累计序列(N→C)",
                    "裸肽质量(Da)", "Δ裸肽(Da)", "m/z(1+)", "m/z(2+)",
                    "带Fmoc质量(Da)", "Δ带Fmoc(Da)", "m/z(1+)", "m/z(2+)",
                    "带Fmoc+侧链质量(Da)", "Δ带Fmoc+侧链(Da)", "m/z(1+)", "m/z(2+)"])
        for c in result.cycles:
            mz1_b, mz2_b = _mz_columns(c.mass_bare)
            mz1_f, mz2_f = _mz_columns(c.mass_fmoc)
            mz1_m, mz2_m = _mz_columns(c.mass_intermediate)
            w.writerow([
                c.cycle, c.residue, "+".join(c.protections) or "-", c.sequence,
                f"{c.mass_bare:.4f}", f"{c.mass_bare - final_b:.4f}", mz1_b, mz2_b,
                f"{c.mass_fmoc:.4f}", f"{c.mass_fmoc - final_f:.4f}", mz1_f, mz2_f,
                f"{c.mass_intermediate:.4f}",
                f"{c.mass_intermediate - final_m:.4f}", mz1_m, mz2_m,
            ])
