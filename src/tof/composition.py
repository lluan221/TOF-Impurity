"""自定义组合表达式 → 净质量变化 (v8.3).

例:
    -C20 -2gGlu +6Glu +Ac
    -C20-Glu-Glu +6Glu +Ac
    +2*gGlu +2Boc

Token 来源:
- 氨基酸残基 (Glu / gGlu / C20 / AEEA ...)
- 侧链保护基 token (Boc / Fmoc / Dde ...)
- 常见修饰别名 (Ac / Ox / Dehydration / ...)

表达式里的 ``+/-`` 是**组合符号**, 不是修饰名的一部分:
    +Ac        = +42.01057
    -Boc       = -100.05246
    +Dehydration = -18.0106 (修饰本身的质量保留)
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Tuple

from .modifications import ALL_MODIFICATIONS, _SIDE_CHAIN_PROT_GROUPS
from .residues import AMINO_ACID_RESIDUE, NONSTD_RESIDUE

MAX_COUNT = 99

# 常见修饰别名 → data/modifications.csv 里的完整名称.
# 完整名称里带空格/括号/正负号的条目无法直接写进表达式, 用别名.
_MOD_ALIASES: Dict[str, str] = {
    "Ac": "Ac (Acetylation)",
    "Acetyl": "Ac (Acetylation)",
    "Acetylation": "Ac (Acetylation)",
    "Ox": "Oxidation (+O)",
    "Oxidation": "Oxidation (+O)",
    "2Ox": "Double oxidation (+2O)",
    "DoubleOx": "Double oxidation (+2O)",
    "3Ox": "Triple oxidation (+3O)",
    "TripleOx": "Triple oxidation (+3O)",
    "Cysteic": "Cysteic acid (+3O)",
    "Dehydration": "Dehydration (-H2O)",
    "Deamidation": "Deamidation (Asn→Asp / Gln→Glu)",
    "Citrulline": "Citrulline (Arg→Cit)",
    "Piperidine": "Piperidine amide (Asp/Glu)",
    "Formylation": "Formylation (CHO)",
    "Methylation": "Methylation (+CH2)",
    "Dimethylation": "Dimethylation (+2CH2)",
    "Carbamylation": "Carbamylation (+CONH2)",
    "Glycation": "Glycation (CML +C2H2O2)",
    "Hexose": "Glycation (Hexose)",
    "Phospho": "Phosphorylation (+HPO3)",
    "PEG": "PEG-1 adduct (+CH2CH2O)",
    "NEM": "NEM adduct on Cys",
    "IAM": "IAM adduct on Cys",
    "DTT": "DTT reduction (+2H)",
    "TFA": "TFA adduct",
    "TFACovalent": "TFA covalent modification (+CF3CO)",
    "Na": "Sodium adduct (+Na-H)",
    "Potassium": "Potassium adduct (+K-H)",
    "Ammonium": "Ammonium adduct (+NH4-H)",
    "Trisulfide": "Trisulfide (+S)",
    "Lanthionine": "Lanthionine crosslink",
    "TyrCl": "Tyr chlorination (+Cl-H)",
    "TyrBr": "Tyr bromination (+Br-H)",
}

def _known_tokens() -> Dict[str, Tuple[str, float, str]]:
    """当前表里的 token → (显示名, 基准质量, 类型), 小写键.

    优先级: AA > 侧链保护基 > 常见修饰别名 > 不含 +/- 的完整修饰名.
    每次解析都重建, CSV 热编辑后仍生效.
    """
    reg: Dict[str, Tuple[str, float, str]] = {}
    for k, v in {**AMINO_ACID_RESIDUE, **NONSTD_RESIDUE}.items():
        reg.setdefault(k.lower(), (k, float(v), "AA"))
    for k, v in _SIDE_CHAIN_PROT_GROUPS.items():
        reg.setdefault(k.lower(), (k, float(v), "prot"))
    for alias, target in _MOD_ALIASES.items():
        if target in ALL_MODIFICATIONS:
            reg.setdefault(alias.lower(),
                           (alias, float(ALL_MODIFICATIONS[target][0]), "mod"))
    for name, (mass, _cat) in ALL_MODIFICATIONS.items():
        # 含 +/- 的名称无法用符号切分; 请用别名
        if not re.search(r"[+\-]", name):
            reg.setdefault(name.lower(), (name, float(mass), "mod"))
    return reg


def _term_regex(registry: Dict[str, Tuple[str, float, str]]):
    """按已知 token 构造单项正则 (最长匹配优先)."""
    alts = "|".join(re.escape(t) for t in sorted(registry, key=len, reverse=True))
    return re.compile(
        r"^(?:(?P<count>\d+)\s*[*x×]?\s*)?"
        r"(?P<token>" + alts + r")"
        r"(?:\s*[*x×]\s*(?P<count2>\d+))?$", re.IGNORECASE)


@dataclass(frozen=True)
class CompositionTerm:
    """表达式里的一项."""
    display: str          # 规范显示名 (Glu / gGlu / Ac ...)
    sign: int             # +1 / -1
    count: int
    base_mass: float      # 表里的基准质量 (修饰可能为负)
    kind: str             # "AA" / "prot" / "mod"

    @property
    def mass(self) -> float:
        return self.sign * self.count * self.base_mass


@dataclass(frozen=True)
class CompositionResult:
    """解析后的自定义组合."""
    source: str
    normalized: str
    terms: Tuple[CompositionTerm, ...]
    mass_delta: float


def parse_composition(expr: str) -> CompositionResult:
    """解析 ``-C20 -2gGlu +6Glu +Ac`` → CompositionResult.

    Raises:
        ValueError: 空表达式 / 未知 token / 计数非法 / 无法解析的字符.
    """
    if not isinstance(expr, str):
        raise ValueError(f"自定义组合必须是字符串, got {type(expr).__name__}")
    s = expr.strip().replace("，", ",")
    if not s:
        raise ValueError("自定义组合为空")
    # 第一个 term 允许省略 + 号
    if s[0] not in "+-":
        s = "+" + s

    registry = _known_tokens()
    term_re = _term_regex(registry)
    split_re = re.compile(r"([+-])\s*([^+\-]+)")
    terms: List[CompositionTerm] = []
    pos = 0
    for m in split_re.finditer(s):
        gap = s[pos:m.start()]
        if gap.strip(" \t,;\n"):
            raise ValueError(
                f"无法解析的自定义组合片段: {gap.strip()!r} (表达式 {expr!r})")
        sign = 1 if m.group(1) == "+" else -1
        term_text = m.group(2).strip(" \t,;\n")
        if not term_text:
            raise ValueError(f"空项: {m.group(0)!r} (表达式 {expr!r})")
        tm = term_re.match(term_text)
        if not tm:
            raise ValueError(
                f"未知 token/项: {term_text!r}. 可用: 3-letter 残基 "
                f"(Glu/gGlu/C20/AEEA), 保护基 (Boc/Fmoc/Dde...), "
                f"常见修饰别名 (Ac/Ox/Dehydration...)")
        count_raw = tm.group("count")
        count2_raw = tm.group("count2")
        token_raw = tm.group("token")
        if count_raw and count2_raw:
            # 2Ox*2 这种: 优先把 count+token 拼成已知 token (2Ox), 再用 *2 计数
            combined = (count_raw + token_raw).lower()
            if combined in registry:
                display, base_mass, kind = registry[combined]
                count = int(count2_raw)
            else:
                raise ValueError(f"计数重复: {term_text!r}")
        else:
            count = int(count_raw or count2_raw or "1")
            key = token_raw.lower()
            if key not in registry:
                raise ValueError(f"未知 token: {token_raw!r}")
            display, base_mass, kind = registry[key]
        if not (1 <= count <= MAX_COUNT):
            raise ValueError(
                f"计数必须在 1..{MAX_COUNT}: {term_text!r} (count={count})")
        terms.append(CompositionTerm(display, sign, count,
                                     float(base_mass), kind))
        pos = m.end()

    tail = s[pos:].strip(" \t,;\n")
    if tail:
        raise ValueError(f"无法解析的自定义组合片段: {tail!r} (表达式 {expr!r})")
    if not terms:
        raise ValueError(f"自定义组合没有可识别的项: {expr!r}")

    def _term_text(t: CompositionTerm) -> str:
        sign = "+" if t.sign > 0 else "-"
        if t.count <= 1:
            return f"{sign}{t.display}"
        # 2BrZ 这种以数字开头的 token: 用 * 分隔, 避免显示成 "22BrZ"
        if t.display[:1].isdigit():
            return f"{sign}{t.count}*{t.display}"
        return f"{sign}{t.count}{t.display}"

    normalized = " ".join(_term_text(t) for t in terms)
    mass_delta = round(sum(t.mass for t in terms), 4)
    return CompositionResult(
        source=expr, normalized=normalized,
        terms=tuple(terms), mass_delta=mass_delta)
