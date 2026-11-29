"""CSV 批量导入 + 容错.

公开 API: ``parse_csv``, ``batch_analyze``.

设计:
- 必填列 (大小写不敏感): sequence (或 mass), mz, charge
- 可选列: tolerance_da, tolerance_ppm, combo_mode, use_unimod,
  custom_composition, label
- 失败行跳过+收集错误, 不阻塞整批
"""
from __future__ import annotations

import csv as _csv
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from .analyze import AnalysisResult, analyze
from .input_resolver import resolve_sequence_or_mass


# 大小写不敏感的标准列名映射
_COL_ALIASES: Dict[str, str] = {
    "sequence": "sequence",
    "seq": "sequence",
    "peptide": "sequence",
    "mass": "mass",
    "mz": "mz",
    "m/z": "mz",
    "obs_mz": "mz",
    "observed_mz": "mz",
    "observed m/z": "mz",
    "obs m/z": "mz",
    "charge": "charge",
    "z": "charge",
    "tolerance_da": "tolerance_da",
    "tol_da": "tolerance_da",
    "tolerance_ppm": "tolerance_ppm",
    "tol_ppm": "tolerance_ppm",
    "combo_mode": "combo_mode",
    "combo": "combo_mode",
    "use_unimod": "use_unimod",
    "unimod": "use_unimod",
    "custom_composition": "custom_composition",
    "custom": "custom_composition",
    "label": "label",
    "note": "label",
}

REQUIRED = ("sequence", "mz", "charge")  # mass 替代 sequence
DEFAULTS: Dict[str, object] = {
    "tolerance_da": 0.05,
    "tolerance_ppm": None,
    "combo_mode": "single",
    "use_unimod": False,
    "label": "",
}


@dataclass
class ImportRow:
    """一行 CSV 解析后的标准化数据."""
    sequence: str = ""
    mass: Optional[float] = None
    mz: float = 0.0
    charge: int = 1
    tolerance_da: float = 0.05
    tolerance_ppm: Optional[float] = None
    combo_mode: str = "single"
    use_unimod: bool = False
    custom_composition: str = ""
    label: str = ""

    @classmethod
    def from_dict(cls, raw: Dict[str, str], defaults: Optional[Dict[str, object]] = None) -> "ImportRow":
        """从 dict (列名已标准化) 构造. 缺列用 defaults."""
        d = dict(DEFAULTS)
        if defaults:
            d.update(defaults)
        tol_v = cls._opt_float(raw.get("tolerance_da"))
        ppm_v = cls._opt_float(raw.get("tolerance_ppm"))
        return cls(
            sequence=raw.get("sequence", "").strip(),
            mass=cls._opt_float(raw.get("mass")),
            mz=cls._req_float(raw, "mz"),
            charge=cls._req_int(raw, "charge"),
            tolerance_da=tol_v if tol_v is not None else d["tolerance_da"],
            tolerance_ppm=ppm_v if ppm_v is not None else d["tolerance_ppm"],
            combo_mode=(raw.get("combo_mode") or d["combo_mode"]).strip().lower() or d["combo_mode"],
            use_unimod=cls._opt_bool(raw.get("use_unimod"), d["use_unimod"]),
            custom_composition=(raw.get("custom_composition")
                                or d.get("custom_composition") or "").strip(),
            label=raw.get("label", d["label"]).strip(),
        )

    @staticmethod
    def _req_float(raw: Dict[str, str], key: str) -> float:
        v = raw.get(key, "").strip()
        if not v:
            raise ValueError(f"missing required column '{key}'")
        try:
            return float(v)
        except ValueError as e:
            raise ValueError(f"invalid float for '{key}': {v!r}") from e

    @staticmethod
    def _req_int(raw: Dict[str, str], key: str) -> int:
        v = raw.get(key, "").strip()
        if not v:
            raise ValueError(f"missing required column '{key}'")
        # 整数列: 必须能精确解析为 int, 不接受 "2.5" 这种 (会静默截断)
        try:
            # 先试纯 int, 兼容 "2"
            return int(v)
        except ValueError:
            # 再试 "2.0" 这种 (float 表示的整数)
            try:
                f = float(v)
                if f.is_integer():
                    return int(f)
                raise ValueError(f"non-integer value for '{key}': {v!r}")
            except ValueError as e:
                raise ValueError(f"invalid int for '{key}': {v!r}") from e

    @staticmethod
    def _opt_float(v: Optional[str]) -> Optional[float]:
        if v is None:
            return None
        v = v.strip()
        if not v:
            return None
        try:
            return float(v)
        except ValueError:
            return None

    @staticmethod
    def _opt_bool(v: Optional[str], default: object) -> bool:
        if v is None:
            return bool(default)
        v = v.strip().lower()
        if v in ("1", "true", "yes", "y", "t"):
            return True
        if v in ("0", "false", "no", "n", "f", ""):
            return False
        return bool(default)

    def resolve_sequence(self) -> Tuple[float, str]:
        """返回 (mass, sequence). 优先用 sequence, 否则用 mass 列."""
        if self.sequence:
            # 与 CLI/GUI 共用解析器: 复杂序列保留完整保护基文本
            resolved = resolve_sequence_or_mass(self.sequence)
            return resolved.mass, resolved.sequence
        if self.mass is None:
            raise ValueError("need either 'sequence' or 'mass' column")
        return self.mass, ""


def parse_csv(filepath: str) -> List[Dict[str, str]]:
    """读 CSV, 标准化列名 (lowercase + strip + alias). 返回行 dict 列表.

    抛 FileNotFoundError 如果文件不存在.

    跳过注释行 (以 '#' 开头, 整行视为注释) 和空行.
    如果首行有注释, 自动扫描找到首个含多列的真实 header 行.
    """
    with open(filepath, "r", encoding="utf-8-sig", newline="") as f:
        # 先扫描, 找真正的 header 行 (跳过开头的 # 注释行)
        raw_lines = f.readlines()
        header_idx = -1
        for i, line in enumerate(raw_lines):
            stripped = line.lstrip()
            if not stripped or stripped.startswith("#"):
                continue
            # 这是首个非注释/空行, 当 header
            header_idx = i
            break
        if header_idx < 0:
            raise ValueError("CSV is empty or all comment lines")
        header_line = raw_lines[header_idx]
        # 解析 header cells
        header_reader = _csv.reader([header_line])
        header_cells = next(header_reader)
        # 把 header 之后的行喂给 DictReader
        body = "".join(raw_lines[header_idx + 1 :])
        from io import StringIO
        body_io = StringIO(body)
        reader = _csv.DictReader(body_io, fieldnames=header_cells)
        # 标准化 header: lowercase + strip + 去 BOM + alias
        col_map: Dict[str, str] = {}
        for raw in header_cells:
            if raw is None:
                continue
            # 去 BOM (Excel 导出的 CSV 有时残留)
            cleaned = raw.lstrip("﻿").strip().lower()
            std = _COL_ALIASES.get(cleaned, cleaned)
            col_map[raw] = std
        rows: List[Dict[str, str]] = []
        for row in reader:
            # 跳过整行注释 / 空行
            non_empty_vals = [v for v in row.values() if v is not None and str(v).strip()]
            if not non_empty_vals:
                continue
            if str(non_empty_vals[0]).lstrip().startswith("#"):
                continue
            std_row: Dict[str, str] = {}
            for raw, value in row.items():
                if raw is None:
                    continue  # 防御: 数据行有更多 cells 时
                std_key = col_map.get(raw, raw)
                std_row[std_key] = (value or "").strip() if value else ""
            rows.append(std_row)
        return rows


def batch_analyze(
    rows: List[Dict[str, str]],
    defaults: Optional[Dict[str, object]] = None,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> Tuple[List[AnalysisResult], List[Tuple[int, str]]]:
    """对每行跑 analyze(), 跳过失败的.

    参数:
        rows: parse_csv 的输出
        defaults: 列缺省值 (覆盖 DEFAULTS)
        progress_cb: 可选回调 fn(idx, total), 用于 GUI 进度条

    返回: (成功结果列表, 失败行列表 [(0-based 行索引, 错误), ...])
    """
    results: List[AnalysisResult] = []
    failures: List[Tuple[int, str]] = []
    total = len(rows)
    for i, row in enumerate(rows):
        if progress_cb:
            progress_cb(i, total)
        try:
            ir = ImportRow.from_dict(row, defaults)
            mass, seq = ir.resolve_sequence()
            # v7.0: GUI 批量导入参数 (v4.9 3-flag) 真正传给 analyze;
            # 没有 v4.9 参数时保留旧 combo_mode 路径 (向后兼容 CSV 的 combo_mode 列).
            d = defaults or {}
            v49_keys = ("search_aa_loss", "search_aa_insertion",
                        "search_byproduct", "search_side_chain_loss",
                        "search_cross_combo")
            use_v49 = any(d.get(k) is not None for k in v49_keys)
            # CSV 行里显式写了 combo_mode 时, 行内模式优先于弹窗/默认参数
            row_combo = (row.get("combo_mode") or "").strip()
            if use_v49 and not row_combo:
                search_kwargs = dict(
                    search_aa_loss=bool(d.get("search_aa_loss")),
                    aa_loss_count=int(d.get("aa_loss_count") or 1),
                    aa_loss_mode=d.get("aa_loss_mode") or "subset",
                    search_aa_insertion=bool(d.get("search_aa_insertion")),
                    aa_insertion_count=int(d.get("aa_insertion_count") or 1),
                    aa_insertion_mode=d.get("aa_insertion_mode") or "positional",
                    search_byproduct=bool(d.get("search_byproduct")),
                    byproduct_max_count=int(d.get("byproduct_max_count") or 1),
                    search_side_chain_loss=bool(d.get("search_side_chain_loss")),
                    search_cross_combo=bool(d.get("search_cross_combo")),
                )
            else:
                search_kwargs = dict(combo_mode=ir.combo_mode)
            result = analyze(
                theoretical_mass=mass,
                observed_mz=ir.mz,
                charge=ir.charge,
                tolerance_da=ir.tolerance_da,
                tolerance_ppm=ir.tolerance_ppm,
                sequence=seq or None,
                use_unimod=ir.use_unimod,
                custom_composition=ir.custom_composition or None,
                **search_kwargs,
            )
            results.append(result)
        except (KeyboardInterrupt, SystemExit, MemoryError):
            raise  # 系统异常, 不当行失败吞掉
        except Exception as e:
            failures.append((i, f"{type(e).__name__}: {e}"))
    if progress_cb:
        progress_cb(total, total)
    return results, failures