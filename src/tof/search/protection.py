"""保护基 ↔ 残基位点 / 修饰过滤 (唯一真源派生后的运行时判断)."""
from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from ..modifications import (ALL_MODIFICATIONS, MODIFICATION_APPLIES_TO,
                             N_TERM_PREFIXES, PROTECTION_LOSS_CATEGORY,
                             _SIDE_CHAIN_PROT_APPLIES_TO,
                             _SIDE_CHAIN_PROT_GROUPS)
from .common import _LOSS_SUFFIX, _PROTECTION_RESIDUE_SUFFIX
from .models import SequenceView

def _protection_token_of(name: str, cat: str) -> Optional[str]:
    """「X residue」/「X 丢失」→ X; 其它修饰 → None.

    只认 side_chain_prot 里真实存在的 token, 避免把
    "Fmoc fluorene residue"/"Pseudoproline ... residue" 误当保护基.
    """
    token: Optional[str] = None
    if cat == PROTECTION_LOSS_CATEGORY and name.endswith(_LOSS_SUFFIX):
        token = name[:-len(_LOSS_SUFFIX)]
    elif name.endswith(_PROTECTION_RESIDUE_SUFFIX):
        # 历史别名: "Z (Cbz) residue" → Z; "Pseudoproline (...)" 不会被误认
        token = name[:-len(_PROTECTION_RESIDUE_SUFFIX)].split(" (", 1)[0]
    if token and token in _SIDE_CHAIN_PROT_GROUPS:
        return token
    return None


def _n_term_is_free(view: SequenceView) -> bool:
    """N 端是否自由氨基 ('' / H- / NH2- / H2N-)."""
    tok = (view.n_term_token or "").rstrip("-")
    return tok in ("", "H", "NH2", "H2N")


def _explicit_protection_tokens(view: SequenceView) -> Set[str]:
    """序列文本里实际写出的保护基 token (侧链 + N 端前缀)."""
    tokens: Set[str] = set()
    for items in view.side_protection.values():
        tokens.update(items)
    ntok = (view.n_term_token or "").rstrip("-")
    if ntok and ntok not in ("", "H", "NH2", "H2N"):
        tokens.add(ntok)
    return tokens


def _has_free_prot_site(token: str, view: SequenceView) -> bool:
    """序列里是否还有能被 token 保护的空闲位点."""
    applies = set(_SIDE_CHAIN_PROT_APPLIES_TO.get(token, ()))
    if applies and view.ordered:
        for idx, aa in enumerate(view.ordered):
            if aa not in applies:
                continue
            # 已挂保护基 / 侧链已被接枝基团占用 → 这个位点不空
            if view.side_protection.get(idx):
                continue
            if view.side_chains.get(idx):
                continue
            return True
    # N 端位点: 只在 token 有 N 端前缀写法 (Boc-/Fmoc-/Z-/Alloc-) 时考虑
    if f"{token}-" in N_TERM_PREFIXES and _n_term_is_free(view):
        return True
    return False


def _protection_allowed(name: str, cat: str,
                        view: SequenceView) -> Optional[bool]:
    """保护基候选的序列上下文判断. None = 不是保护基, 走原 applies_to 逻辑."""
    token = _protection_token_of(name, cat)
    if token is None:
        return None
    if cat == PROTECTION_LOSS_CATEGORY:
        # 只有序列里实际写了这个保护基, 才谈得上"丢失"
        return token in _explicit_protection_tokens(view)
    # 正向残留候选: 必须存在空闲且可被它保护的位点
    return _has_free_prot_site(token, view)


def _protection_anchor(name: str, cat: str, view: SequenceView) -> str:
    """保护基候选 → 对应的残基位置, 如 "Lys2" / "N 端, Lys7".

    只用于**展示** (MatchCandidate.description), 让用户知道这个保护基
    挂在哪个氨基酸上; 候选是否允许由 _protection_allowed 判定.
    """
    token = _protection_token_of(name, cat)
    if token is None or not view.ordered:
        return ""
    if cat != PROTECTION_LOSS_CATEGORY:
        return _format_site_labels(_protection_sites(token, view), view)

    labels: List[str] = []
    for idx, aa in enumerate(view.ordered):
        if token in view.side_protection.get(idx, ()):
            labels.append(f"{aa}{idx + 1}")
    ntok = (view.n_term_token or "").rstrip("-")
    if ntok == token and not _n_term_is_free(view):
        labels.append("N 端")
    if not labels:
        return ""
    if len(labels) > 5:
        return ", ".join(labels[:5]) + f" 等 {len(labels)} 处"
    return ", ".join(labels)


def _protection_sites(token: str, view: SequenceView,
                      removed: Optional[Dict[str, int]] = None,
                      added: Optional[Dict[str, int]] = None) -> Set[Tuple]:
    """token 在**改变后的序列**里可用的空闲位点集合.

    removed / added: 组合候选里缺失/插入的残基个数 (defaultdict-like).
    位点: ("N",) 或 ("side", idx) 或 ("new", aa, n).
    """
    applies = set(_SIDE_CHAIN_PROT_APPLIES_TO.get(token, ()))
    sites: Set[Tuple] = set()
    removed = removed or {}
    added = added or {}
    if applies and view.ordered:
        for idx, aa in enumerate(view.ordered):
            if aa not in applies:
                continue
            if view.side_protection.get(idx) or view.side_chains.get(idx):
                continue
            sites.add(("side", idx))
    # 缺失的残基把它对应的空闲位点一起带走 (按类型近似: 先删空闲位点)
    for aa, count in removed.items():
        for _ in range(max(0, count)):
            for s in list(sites):
                if s[0] == "side" and view.ordered[s[1]] == aa:
                    sites.discard(s)
                    break
    # 插入的残基可能带来新的侧链位点
    new_idx = 0
    for aa, count in added.items():
        if aa not in applies:
            continue
        for _ in range(max(0, count)):
            sites.add(("new", aa, new_idx))
            new_idx += 1
    # N 端位点: 只要改变后还有残基, 且原 N 端是自由的
    total = (len(view.ordered) - sum(max(0, c) for c in removed.values())
             + sum(max(0, c) for c in added.values()))
    if total > 0 and f"{token}-" in N_TERM_PREFIXES and _n_term_is_free(view):
        sites.add(("N",))
    return sites


def _site_labels(sites: Set[Tuple], view: SequenceView) -> List[str]:
    """位点集合 → 可读标签 (只用于描述)."""
    out: List[str] = []
    for s in sorted(sites, key=lambda x: (x[0] != "N", x)):
        if s[0] == "N":
            out.append("N 端")
        elif s[0] == "side":
            idx = s[1]
            out.append(f"{view.ordered[idx]}{idx + 1}")
        elif s[0] == "new":
            out.append(f"新增 {s[1]}")
    return out


def _format_site_labels(sites: Set[Tuple], view: SequenceView) -> str:
    labels = _site_labels(sites, view)
    if not labels:
        return ""
    if len(labels) > 5:
        return ", ".join(labels[:5]) + f" 等 {len(labels)} 处"
    return ", ".join(labels)


def _sites_feasible(site_lists: List[Set[Tuple]]) -> bool:
    """多个保护基能否各自分到不同位点 (小型回溯; 保护基 ≤ 3 个)."""
    if not site_lists or any(not s for s in site_lists):
        return False
    ordered = sorted(site_lists, key=len)

    def assign(i: int, used: Set[Tuple]) -> bool:
        if i == len(ordered):
            return True
        for s in ordered[i]:
            if s in used:
                continue
            if assign(i + 1, used | {s}):
                return True
        return False

    return assign(0, set())


def _modification_allowed(name: str, cat: str, seq_aa_set: Optional[Set[str]],
                          view: Optional[SequenceView] = None) -> bool:
    """判断修饰在序列上下文中是否可用.

    view 不为 None 时, 保护基类候选先按序列的实际保护态过滤:
    无保护基序列不会出现任何「X 丢失」, Cys(Trt) 也不会冒出 Acm/StBu 丢失.
    """
    if view is not None:
        prot = _protection_allowed(name, cat, view)
        if prot is not None:
            return prot
    if seq_aa_set is None:
        return True
    applies_to = MODIFICATION_APPLIES_TO.get(name, [])
    if not applies_to:
        return True
    return bool(set(applies_to) & seq_aa_set)


def _allowed_mods(seq_aa_set: Optional[Set[str]],
                  view: Optional[SequenceView] = None,
                  *, exclude_loss: bool = False) -> List[Tuple[str, Tuple[float, str]]]:
    """当前序列/保护态下允许的修饰列表 (name, (mass, category))."""
    return [
        (n, v) for n, v in ALL_MODIFICATIONS.items()
        if (not exclude_loss or v[1] != PROTECTION_LOSS_CATEGORY)
        and _modification_allowed(n, v[1], seq_aa_set, view)
    ]
