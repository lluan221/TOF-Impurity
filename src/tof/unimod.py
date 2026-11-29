"""Unimod 全量修饰库适配 (可选, 需 data/unimod.db).

公开 API: ``_ensure_unimod``, ``_query_unimod``.
"""
from __future__ import annotations

import sqlite3
import sys
from typing import List, Optional, Set

from .residues import AA_1TO3
from .analyze import MatchCandidate  # 后续定义, 运行时解析无问题 (analyze 不会反向依赖 unimod)


_UNIMOD_CONN: Optional[sqlite3.Connection] = None
_UNIMOD_DISABLED: bool = False  # 缺库/坏库后不再反复重试 + 刷 stderr


def _resolve_data_path(name: str):
    """复用 data._resolve_data_path (避免循环 import 通过模块属性)."""
    from .data import _resolve_data_path as _resolve
    return _resolve(name)


def _ensure_unimod() -> Optional[sqlite3.Connection]:
    """懒加载 Unimod SQLite. 缺失/损坏则 warn 一次并返回 None."""
    global _UNIMOD_CONN, _UNIMOD_DISABLED
    if _UNIMOD_CONN is not None:
        return _UNIMOD_CONN
    if _UNIMOD_DISABLED:
        return None

    db_path = _resolve_data_path("unimod.db")
    if not db_path:
        print("[unimod] data/unimod.db not found; "
              "run `python scripts/build_unimod_db.py` to build it",
              file=sys.stderr)
        _UNIMOD_DISABLED = True
        return None

    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("SELECT value FROM metadata WHERE key='record_count'").fetchone()
        _UNIMOD_CONN = conn
        return conn
    except sqlite3.DatabaseError as e:
        print(f"[unimod] db corrupt ({e}); Unimod search disabled", file=sys.stderr)
        _UNIMOD_DISABLED = True
        return None


def _query_unimod(delta_m: float, eff_tol: float,
                   limit: int = 50,
                   seq_aa_set: Optional[Set[str]] = None,
                   skip_masses: Optional[Set[float]] = None) -> List[MatchCandidate]:
    """按 delta_m ± eff_tol 范围查询 Unimod 修饰. 详见 v3.0 文档.

    Args:
        skip_masses: 跳过 mass (round 到 1e-3) 在该集合内的 Unimod 条目.
            用于「副产物叠加 + Unimod 同时启用时」自动去重 inline 修饰.
    """
    conn = _ensure_unimod()
    if conn is None:
        return []

    lo, hi = delta_m - eff_tol, delta_m + eff_tol

    if seq_aa_set is None:
        rows = conn.execute(
            "SELECT id, title, mono_mass FROM modifications "
            "WHERE mono_mass BETWEEN ? AND ? "
            "ORDER BY ABS(mono_mass - ?) LIMIT ?",
            (lo, hi, delta_m, limit),
        ).fetchall()
    else:
        residues_3 = list(seq_aa_set)
        residues_1 = [c for c, t in AA_1TO3.items() if t in seq_aa_set]
        all_residues = sorted(set(residues_3 + residues_1))
        n_res = len(all_residues)
        if n_res == 0:
            return []
        placeholders = ",".join(["?"] * n_res)
        sql = (
            "SELECT DISTINCT m.id, m.title, m.mono_mass "
            "FROM modifications m "
            "WHERE m.mono_mass BETWEEN ? AND ? "
            "AND ("
            "  EXISTS (SELECT 1 FROM specificities s "
            f"    WHERE s.mod_id = m.id AND s.residue IN ({placeholders})) "
            "  OR EXISTS (SELECT 1 FROM specificities s "
            "    WHERE s.mod_id = m.id AND s.residue IN ('N-term', 'C-term')) "
            "  OR NOT EXISTS (SELECT 1 FROM specificities s "
            "    WHERE s.mod_id = m.id)"
            ") "
            "ORDER BY ABS(m.mono_mass - ?) LIMIT ?"
        )
        rows = conn.execute(sql, [lo, hi] + all_residues + [delta_m, limit]).fetchall()

    out: List[MatchCandidate] = []
    for r in rows:
        if skip_masses is not None and round(r["mono_mass"], 3) in skip_masses:
            continue  # 与 inline ALL_MODIFICATIONS 重复, 跳过
        dev = delta_m - r["mono_mass"]
        out.append(MatchCandidate(
            name=f"Unimod#{r['id']} {r['title']}",
            description=f"Unimod 记录 #{r['id']} ({r['title']})",
            mass_delta=round(float(r["mono_mass"]), 4),
            deviation=round(float(dev), 4),
            category="修饰-Unimod",
            matched=abs(dev) <= eff_tol,
            # 用户显式启用 Unimod → 至少给"中"层, 默认高+中过滤可见
            plausibility=40,
            plausibility_reason="Unimod 全量库 (用户启用)",
        ))
    return out