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

v8.2 侧链连接方式 (``side_chain_mode``):
- 预装 ``preassembled``: 整段侧链计入锚点 cycle (v8.1 行为, API 默认).
- 先接 ``stepwise``: 锚点偶联后, 侧链按顺序逐段接, 每段一行.
- 后接 ``post``: 主链全部完成后, 再按锚点 C→N 逐段接侧链.
先接/后接时锚点残基的侧链官能团先带保护基, 第一段侧链接上时减掉;
三种模式的终产物质量一致.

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
from .model.sequence import parse_sequence
from .modifications import (C_TERM_SUFFIXES, FREE_SIDE_CHAIN, N_TERM_PREFIXES,
                            _SIDE_CHAIN_PROT_APPLIES_TO, _SIDE_CHAIN_PROT_GROUPS)
from .sequence import _get_full_aa_dict, predict_mz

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

# v8.2: 侧链连接方式
#   preassembled = 预装: 整段侧链预先接在锚点残基上 (v8.1 行为)
#   stepwise     = 先接: 锚点偶联后, 侧链按顺序逐段接
#   post         = 后接: 主链全部完成后, 再逐段接侧链
SIDE_CHAIN_MODE_PRE = "preassembled"
SIDE_CHAIN_MODE_STEPWISE = "stepwise"
SIDE_CHAIN_MODE_POST = "post"
VALID_SIDE_CHAIN_MODES = (
    SIDE_CHAIN_MODE_PRE, SIDE_CHAIN_MODE_STEPWISE, SIDE_CHAIN_MODE_POST)
_SIDE_CHAIN_MODE_LABELS = {
    "预装": SIDE_CHAIN_MODE_PRE,
    "预装（整段）": SIDE_CHAIN_MODE_PRE,
    "先接": SIDE_CHAIN_MODE_STEPWISE,
    "先接（逐步）": SIDE_CHAIN_MODE_STEPWISE,
    "后接": SIDE_CHAIN_MODE_POST,
    "后接（主链完成后）": SIDE_CHAIN_MODE_POST,
}
_SIDE_CHAIN_MODE_CN = {
    SIDE_CHAIN_MODE_PRE: "预装",
    SIDE_CHAIN_MODE_STEPWISE: "先接",
    SIDE_CHAIN_MODE_POST: "后接",
}


def normalize_side_chain_mode(mode: object) -> str:
    """接受 API 值 / 中文标签 → 标准 mode. None → 预装 (向后兼容)."""
    if mode is None:
        return SIDE_CHAIN_MODE_PRE
    text = str(mode).strip()
    if text in _SIDE_CHAIN_MODE_LABELS:
        return _SIDE_CHAIN_MODE_LABELS[text]
    lowered = text.lower()
    if lowered in VALID_SIDE_CHAIN_MODES:
        return lowered
    raise ValueError(
        f"未知侧链连接方式: {mode!r} (可选: 预装 / 先接 / 后接, "
        f"或 {', '.join(VALID_SIDE_CHAIN_MODES)})")


@dataclass(frozen=True)
class SppsCycle:
    """单个 cycle 的计算结果."""

    cycle: int                                  # 1-based, 合成步骤序号
    residue: str                                # 本 cycle 接上的残基 (3-letter)
    protections: Tuple[str, ...]                # 该残基上的侧链保护基 token
    sequence: str                               # 截至本 cycle 的累计序列 (N→C, '-' 分隔)
    mass_bare: float                            # 脱保护 + 完全裂解后的质量 (Da)
    mass_fmoc: float                            # 只带 N 端 Fmoc 的质量 (Da, 无侧链保护基)
    mass_intermediate: float                    # 树脂上中间体质量 (Da, 含 Fmoc + 侧链保护基)
    # v8.2: 侧链连接方式
    kind: str = "main"                          # "main" (主链残基) / "side" (侧链残基)
    main_idx: int = 0                           # 主链 N→C 下标; side 步骤 = 锚点下标
    side_step: int = 0                          # side 步骤序号 (1..m); main = 0
    fragment_start: int = 0                     # 当前累计片段在 main_chain 的起始下标
    side_attached: int = 0                      # 当前锚点已接上的侧链残基数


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
    side_chain_mode: str = SIDE_CHAIN_MODE_PRE   # v8.2: 预装 / 先接 / 后接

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


def parse_spps(sequence: str) -> SppsParse:
    """解析 SPPS 序列 → SppsParse (只解析, 不算质量).

    与 analyze / 批量导入共用 model.sequence.parse_sequence.
    Raises:
        ValueError: 序列为空 / 不是字符串 / 未知氨基酸 / 剥掉 N 端前缀后没有残基.
    """
    seq = _clean_sequence(sequence)
    if not seq:
        raise ValueError("序列为空")
    model = parse_sequence(seq)
    if not model.main_chain:
        raise ValueError(f"序列 '{seq}' 没有可用的残基")
    return SppsParse(
        prefix=model.n_term_token,
        c_suffix=model.c_term_token,
        main_chain=model.main_chain,
        side_chains={i: tuple(v) for i, v in model.side_chains.items()},
        side_protection={i: tuple(tok for tok, _m in items)
                         for i, items in model.side_protection.items()},
        n_corr=model.n_term_correction,
        c_corr=model.c_term_correction,
    )


def _chain_residue_text(parse: SppsParse, i: int,
                        side_progress: Optional[Dict[int, int]] = None) -> str:
    """单个残基的链文本 (含侧链残基, 不含保护基) — 累计序列列用.

    side_progress=None → 显示完整侧链 (预装模式);
    side_progress[i]=n → 只显示前 n 个侧链残基 (先接/后接的中间步骤).
    """
    aa = parse.main_chain[i]
    items = parse.side_chains.get(i, ())
    if side_progress is not None:
        items = items[:side_progress.get(i, 0)]
    return f"{aa}({'-'.join(items)})" if items else aa


def _residue_text(parse: SppsParse, i: int,
                  prot_map: Optional[Dict[int, str]] = None,
                  side_limit: Optional[Dict[int, int]] = None) -> str:
    """单个残基的完整文本 (侧链 + 保护基).

    prot_map 命中 i 时用 prot_map[i] ("" = 剥掉保护基, 保留侧链);
    否则沿用 parse 里显式写的保护基 (含 Free 哨兵).
    side_limit 命中 i 时只保留前 n 个侧链残基 (部分侧链).
    """
    aa = parse.main_chain[i]
    items: List[str] = list(parse.side_chains.get(i, ()))
    if side_limit is not None:
        items = items[:side_limit.get(i, len(items))]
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
                    start: int = 0,
                    side_limit: Optional[Dict[int, int]] = None) -> str:
    """把解析结果重新拼成序列文本 (GUI 的保护基下拉框靠它写回文本).

    Args:
        parse: 解析结果.
        prot_map: 残基下标 (N→C) → 保护基 token; "" = 剥掉保护基 (侧链残基保留),
            FREE_SIDE_CHAIN ("Free") = 显式无保护基 (写回文本后自动保护基不再覆盖).
            没给到的下标沿用 parse 里显式写的保护基.
        prefix: 覆盖 N 端前缀 (None = 沿用 parse.prefix). 跨页面搬序列时用
            "H-" 剥掉 Fmoc- 这类保护基.
        start: 从哪个残基下标开始拼 (0 = 整条; SPPS 截短序列用 n-cycle).
        side_limit: 残基下标 → 只保留前 n 个侧链残基 (部分侧链); None = 完整侧链.

    Returns:
        序列文本, 格式与 parse_complex_sequence 一致 (可再次被解析).
    """
    pfx = parse.prefix if prefix is None else prefix
    parts = [_residue_text(parse, i, prot_map, side_limit)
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
                         auto: bool,
                         protect_side_chain_anchors: bool = False
                         ) -> List[Tuple[str, ...]]:
    """逐残基定保护基 token: 序列显式写的优先, 否则按惯例自动套.

    预装模式: 侧链已被接枝基团占用的残基 (如 Lys(AEEA-gGlu)) 不再自动加保护基
    —— 那个反应性官能团已经被别的基团占了.
    先接/后接模式: 侧链还没接上时, 锚点残基的侧链官能团仍需保护基; 接侧链前
    由 ``spps_cycles`` 把该保护基减掉.
    """
    out: List[Tuple[str, ...]] = []
    for i, aa in enumerate(main_chain):
        explicit = side_protection.get(i)
        if explicit:
            out.append(tuple(tok for tok in explicit))
            continue
        if side_chains.get(i) and not protect_side_chain_anchors:
            out.append(())
            continue
        if auto:
            tok = DEFAULT_SIDE_PROTECTION.get(aa)
            if tok and tok in _SIDE_CHAIN_PROT_GROUPS:
                out.append((tok,))
                continue
        out.append(())
    return out


def _side_progress_for_step(parse: SppsParse, mode: str, kind: str,
                            current_idx: int, attached: int
                            ) -> Optional[Dict[int, int]]:
    """累计序列显示用: 每个锚点当前已接上的侧链残基数.

    预装 → None (完整侧链); 后接主链阶段 → 全部 0; 其余按合成顺序推进.
    """
    if mode == SIDE_CHAIN_MODE_PRE:
        return None
    counts = {i: len(v) for i, v in parse.side_chains.items()}
    if mode == SIDE_CHAIN_MODE_POST and kind == "main":
        return {i: 0 for i in counts}
    progress: Dict[int, int] = {}
    for i, total in counts.items():
        if i > current_idx:
            progress[i] = total
        elif i == current_idx:
            progress[i] = attached
        else:
            progress[i] = 0
    return progress


def spps_cycles(sequence: str, *, auto_protection: bool = True,
                side_chain_mode: str = SIDE_CHAIN_MODE_PRE) -> SppsResult:
    """按 SPPS 合成顺序逐 cycle 计算精确分子量.

    Args:
        sequence: 肽序列. 支持 1-letter ("GFLK") / 3-letter ("GlyPheLeuLys") /
            复杂序列 ("H-Gly-Phe-Leu-Lys-OH", "H-Gly-Lys(Dde)-OH").
        auto_protection: 是否自动套用默认侧链保护基 (Fmoc-SPPS 惯例).
        side_chain_mode: 侧链连接方式:
            ``preassembled`` (预装, 默认/向后兼容) — 整段侧链计入锚点 cycle;
            ``stepwise`` (先接) — 锚点偶联后, 侧链逐段接 (每个侧链残基一行);
            ``post`` (后接) — 主链完成后, 侧链逐段接.
            中文标签 "预装" / "先接" / "后接" 也接受.

    Returns:
        SppsResult (cycles 顺序 = 合成顺序, cycle 1 = C 端主链残基).

    Raises:
        ValueError: 序列为空 / 未知氨基酸 / 剥掉 N 端前缀后没有残基 /
            未知 side_chain_mode.
    """
    parse = parse_spps(sequence)
    mode = normalize_side_chain_mode(side_chain_mode)
    main_chain = list(parse.main_chain)
    n = len(main_chain)

    # 最终产物 N 端: Fmoc- 是保护基 (会被脱掉) → 0; Ac-/Boc-/Z- 等是真实修饰 → 保留
    n_final = 0.0 if parse.prefix in _N_TERM_PROTECTION_PREFIXES else parse.n_corr
    # 中间体 N 端: 最后一个 step 用真实修饰 (Ac- 之类的封端), 其余 step 是 Fmoc
    use_prefix_at_final = (parse.prefix not in _N_TERM_PROTECTION_PREFIXES
                           and parse.n_corr != 0.0)

    protections = _resolve_protections(
        list(main_chain), parse.side_protection, parse.side_chains,
        auto_protection,
        protect_side_chain_anchors=(mode != SIDE_CHAIN_MODE_PRE))
    full = _get_full_aa_dict()
    side_chains = {i: tuple(v) for i, v in parse.side_chains.items() if v}

    # 1) 生成步骤描述 (主链 step + 侧链 step, 按合成顺序)
    steps: List[dict] = []
    for k in range(1, n + 1):
        idx = n - k
        aa = main_chain[idx]
        add = [full[aa]]
        if mode == SIDE_CHAIN_MODE_PRE:
            add.extend(full[s] for s in side_chains.get(idx, ()))
        steps.append({
            "kind": "main", "idx": idx, "residue": aa, "side_step": 0,
            "fragment_start": idx, "main_steps_done": k,
            "add_residues": tuple(add),
            "add_prot": tuple(protections[idx]),
            "remove_prot": (),
            "side_attached": (len(side_chains.get(idx, ()))
                              if mode == SIDE_CHAIN_MODE_PRE else 0),
        })
        if mode == SIDE_CHAIN_MODE_STEPWISE:
            for j, side_aa in enumerate(side_chains.get(idx, ()), 1):
                steps.append({
                    "kind": "side", "idx": idx, "residue": side_aa,
                    "side_step": j, "fragment_start": idx,
                    "main_steps_done": k,
                    "add_residues": (full[side_aa],),
                    "add_prot": (),
                    "remove_prot": (tuple(protections[idx]) if j == 1 else ()),
                    "side_attached": j,
                })

    if mode == SIDE_CHAIN_MODE_POST:
        # 主链完成后, 按锚点 C→N 顺序逐段接侧链
        for idx in range(n - 1, -1, -1):
            for j, side_aa in enumerate(side_chains.get(idx, ()), 1):
                steps.append({
                    "kind": "side", "idx": idx, "residue": side_aa,
                    "side_step": j, "fragment_start": 0,
                    "main_steps_done": n,
                    "add_residues": (full[side_aa],),
                    "add_prot": (),
                    "remove_prot": (tuple(protections[idx]) if j == 1 else ()),
                    "side_attached": j,
                })

    # 2) 按步骤累计质量
    base = 0.0    # 残基累计 (主链 + 已接侧链)
    prot = 0.0    # 保护基累计
    cycles: List[SppsCycle] = []
    last_step = len(steps) - 1
    for step_no, st in enumerate(steps):
        base += sum(st["add_residues"])
        # Free 是 0 质量哨兵 (不在保护基表里), get(..., 0.0) 兼容它
        for tok in st["add_prot"]:
            prot += _SIDE_CHAIN_PROT_GROUPS.get(tok, 0.0)
        for tok in st["remove_prot"]:
            prot -= _SIDE_CHAIN_PROT_GROUPS.get(tok, 0.0)

        main_complete = (st["main_steps_done"] == n)
        is_final = (step_no == last_step)
        bare = (base + WATER_MASS + parse.c_corr
                + (n_final if main_complete else 0.0))
        n_mid = parse.n_corr if (is_final and use_prefix_at_final) else FMOC_MASS
        fmoc = base + WATER_MASS + parse.c_corr + n_mid
        mid = fmoc + prot

        progress = _side_progress_for_step(
            parse, mode, st["kind"], st["idx"], st["side_attached"])
        cycles.append(SppsCycle(
            cycle=step_no + 1,
            residue=st["residue"],
            protections=(() if st["kind"] == "side"
                         else tuple(protections[st["idx"]])),
            sequence="-".join(
                _chain_residue_text(parse, i, progress)
                for i in range(st["fragment_start"], n)),
            mass_bare=round(bare, 4),
            mass_fmoc=round(fmoc, 4),
            mass_intermediate=round(mid, 4),
            kind=st["kind"],
            main_idx=st["idx"],
            side_step=st["side_step"],
            fragment_start=st["fragment_start"],
            side_attached=st["side_attached"],
        ))

    return SppsResult(
        cycles=tuple(cycles),
        parse=parse,
        auto_protection=bool(auto_protection),
        side_chain_mode=mode,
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
                    "自动侧链保护基", "是" if result.auto_protection else "否",
                    "侧链连接方式",
                    _SIDE_CHAIN_MODE_CN.get(result.side_chain_mode,
                                           result.side_chain_mode)])
        w.writerow(["cycle", "步骤", "锚点", "接上残基", "保护基", "累计序列(N→C)",
                    "裸肽质量(Da)", "Δ裸肽(Da)", "m/z(1+)", "m/z(2+)",
                    "带Fmoc质量(Da)", "Δ带Fmoc(Da)", "m/z(1+)", "m/z(2+)",
                    "带Fmoc+侧链质量(Da)", "Δ带Fmoc+侧链(Da)", "m/z(1+)", "m/z(2+)"])
        for c in result.cycles:
            mz1_b, mz2_b = _mz_columns(c.mass_bare)
            mz1_f, mz2_f = _mz_columns(c.mass_fmoc)
            mz1_m, mz2_m = _mz_columns(c.mass_intermediate)
            w.writerow([
                c.cycle,
                "主链" if c.kind == "main" else f"侧链{c.side_step}",
                result.parse.main_chain[c.main_idx],
                c.residue, "+".join(c.protections) or "-", c.sequence,
                f"{c.mass_bare:.4f}", f"{c.mass_bare - final_b:.4f}", mz1_b, mz2_b,
                f"{c.mass_fmoc:.4f}", f"{c.mass_fmoc - final_f:.4f}", mz1_f, mz2_f,
                f"{c.mass_intermediate:.4f}",
                f"{c.mass_intermediate - final_m:.4f}", mz1_m, mz2_m,
            ])
