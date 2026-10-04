"""报告打印 + CSV/JSON 导出 + 对齐表格.

公开 API: ``print_report``, ``format_report``, ``result_to_rows``,
``export_to_csv``, ``export_to_json``, ``aligned_table``.
"""
from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict
from typing import List, Optional

from .analyze import AnalysisResult

# 表格两列间隔 (避免单元格相互挤压, 也方便扫读)
_COL_GAP = "  "


def aligned_table(headers: List[str], rows: List[List[str]], aligns: str = "<") -> str:
    """行行对齐的表格. 返回字符串 (GUI 可直接用)."""
    widths = [
        max(len(h), *(len(r[i]) for r in rows)) if rows else len(h)
        for i, h in enumerate(headers)
    ]
    fmt = _COL_GAP.join(
        f"{{{i}:{a}{w}}}" for i, (w, a) in enumerate(zip(widths, aligns))
    )
    buf = io.StringIO()
    print(fmt.format(*headers), file=buf)
    print(fmt.format(*("-" * w for w in widths)), file=buf)
    for r in rows:
        print(fmt.format(*r), file=buf)
    return buf.getvalue()


def format_report(result: AnalysisResult, max_unmatched: int = 30) -> str:
    """与 print_report 输出等价, 但返回字符串 (GUI 复用)."""
    sep = "=" * 95
    lines: List[str] = []
    lines.append("")
    lines.append(sep)
    lines.append(" " * 33 + "质谱杂质分析报告")
    lines.append(sep)
    if result.sequence:
        lines.append(f"序列:                  {result.sequence}")
    lines.append(f"理论分子量:            {result.theoretical_mass:>12.4f} Da")
    lines.append(f"实测 m/z:              {result.observed_mz:>12.4f}")
    lines.append(f"电荷数:                {result.charge:>12d}")
    lines.append(f"实测中性质量:          {result.observed_neutral:>12.4f} Da")
    lines.append(f"质量差值 Δm:           {result.delta_m:>12.4f} Da")
    if result.tolerance_ppm:
        lines.append(f"有效容差:              {result.tolerance_da:>12.4f} Da "
                     f"({result.tolerance_ppm} ppm 取大)")
    else:
        lines.append(f"有效容差:              {result.tolerance_da:>12.4f} Da")
    lines.append(f"匹配候选数:            {result.matched_count:>12d} / {len(result.candidates)}")
    lines.append(f"说明:                  {result.summary}")
    lines.append(sep)

    matched = result.matched()
    if matched:
        lines.append("")
        lines.append(f"【精确匹配】({len(matched)} 个):")
        rows = [
            ["✓", c.name, c.description,
             f"{c.mass_delta:.4f}", f"{c.deviation:.4f}", c.category]
            for c in matched
        ]
        lines.append(aligned_table(
            headers=["状态", "名称", "描述", "质量变化 (Da)", "偏差 (Da)", "类型"],
            rows=rows,
            aligns="<<<<<><",
        ))

    unmatched = result.unmatched()
    if unmatched:
        show = min(max_unmatched, len(unmatched))
        lines.append("")
        lines.append(f"【其他候选】(共 {len(unmatched)} 个, 按偏差排序显示前 {show} 个):")
        rows = [
            ["", c.name, c.description,
             f"{c.mass_delta:.4f}", f"{c.deviation:.4f}", c.category]
            for c in unmatched[:show]
        ]
        lines.append(aligned_table(
            headers=["状态", "名称", "描述", "质量变化 (Da)", "偏差 (Da)", "类型"],
            rows=rows,
            aligns="<<<<<><",
        ))

    lines.append(sep)
    return "\n".join(lines) + "\n"


def print_report(result: AnalysisResult, max_unmatched: int = 30) -> None:
    """打印分析报告. 等价于 ``print(format_report(...))``."""
    print(format_report(result, max_unmatched=max_unmatched), end="")


def result_to_rows(result: AnalysisResult, max_unmatched: int = 30) -> List[dict]:
    """把 AnalysisResult 转成 GUI 行数据 (Treeview 直接吃).

    每行 dict: ``{idx, name, description, delta_m, deviation, category, matched}``.
    匹配行优先, 然后未匹配行按偏差排序取前 max_unmatched 个.
    """
    rows: List[dict] = []
    for i, c in enumerate(result.matched(), 1):
        rows.append({
            "idx": i,
            "name": c.name,
            "description": c.description,
            "delta_m": c.mass_delta,
            "deviation": c.deviation,
            "category": c.category,
            "matched": True,
        })
    base = len(rows)
    show = min(max_unmatched, len(result.candidates) - len(result.matched()))
    for j, c in enumerate(result.unmatched()[:show], 1):
        rows.append({
            "idx": base + j,
            "name": c.name,
            "description": c.description,
            "delta_m": c.mass_delta,
            "deviation": c.deviation,
            "category": c.category,
            "matched": False,
        })
    return rows


def export_to_csv(result: AnalysisResult, filepath: str) -> None:
    """导出到 CSV (UTF-8 BOM, Excel 直接打开)."""
    with open(filepath, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['# 分析参数'])
        if result.sequence:
            w.writerow(['序列', result.sequence])
        w.writerow(['理论分子量 (Da)', f"{result.theoretical_mass:.4f}"])
        w.writerow(['实测 m/z', f"{result.observed_mz:.4f}"])
        w.writerow(['电荷数', result.charge])
        w.writerow(['实测中性质量 (Da)', f"{result.observed_neutral:.4f}"])
        w.writerow(['Δm (Da)', f"{result.delta_m:.4f}"])
        w.writerow(['容差 (Da)', f"{result.tolerance_da:.4f}"])
        if result.tolerance_ppm is not None:
            w.writerow(['容差 (ppm)', result.tolerance_ppm])
        w.writerow(['匹配候选数', result.matched_count])
        w.writerow(['说明', result.summary])
        w.writerow([])
        w.writerow(['匹配', '名称', '描述', '质量变化 (Da)', '偏差 (Da)', '类型'])
        for c in result.candidates:
            w.writerow([
                '✓' if c.matched else '',
                c.name, c.description,
                f"{c.mass_delta:.4f}", f"{c.deviation:.4f}", c.category,
            ])
    print(f"已导出 CSV: {filepath}")


def export_to_csv_multi(
    results: List[AnalysisResult],
    filepath: str,
    timestamps: Optional[List[str]] = None,
    selected_indices: Optional[List[int]] = None,
) -> None:
    """合并多次解析结果到单个 CSV. GUI 累积 history 后用.

    CSV 列: 解析# / 时间 / 序列 / 理论分子量 / m/z / 电荷 / 容差 / Δm / 匹配 / 名称 / 描述 / Δm (Da) / 偏差 (Da) / 类型
    timestamps 为 None 时, 所有解析用导出时刻.
    selected_indices 为 None 时导出全部; 否则只导出指定索引对应的解析 (0-based).
    """
    from datetime import datetime
    if selected_indices is not None:
        results = [results[i] for i in selected_indices]
        if timestamps is not None:
            timestamps = [timestamps[i] for i in selected_indices]
    if timestamps is None:
        ts_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        timestamps = [ts_now] * len(results)

    headers = ['解析#', '时间', '序列', '理论分子量 (Da)', 'm/z', '电荷',
               '容差 (Da)', 'Δm (Da)', '匹配', '名称', '描述',
               '质量变化 (Da)', '偏差 (Da)', '类型']
    with open(filepath, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['# 多解析合并 ({} 次)'.format(len(results))])
        w.writerow(['# 导出时间: ' + datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
        w.writerow([])
        w.writerow(headers)
        for idx, (r, ts) in enumerate(zip(results, timestamps), 1):
            for c in r.candidates:
                w.writerow([
                    idx, ts, r.sequence or '',
                    f"{r.theoretical_mass:.4f}",
                    f"{r.observed_mz:.4f}",
                    r.charge,
                    f"{r.tolerance_da:.4f}",
                    f"{r.delta_m:.4f}",
                    '✓' if c.matched else '',
                    c.name, c.description,
                    f"{c.mass_delta:.4f}", f"{c.deviation:.4f}", c.category,
                ])
    print(f"已导出合并 CSV ({len(results)} 次解析): {filepath}")


def export_to_json(result: AnalysisResult, filepath: str) -> None:
    """导出到 JSON."""
    data = {
        'parameters': {
            'sequence': result.sequence,
            'theoretical_mass': result.theoretical_mass,
            'observed_mz': result.observed_mz,
            'charge': result.charge,
            'observed_neutral_mass': result.observed_neutral,
            'delta_m': result.delta_m,
            'tolerance_da': result.tolerance_da,
            'tolerance_ppm': result.tolerance_ppm,
            'matched_count': result.matched_count,
            'total_candidates': len(result.candidates),
        },
        'summary': result.summary,
        'matched': [{**asdict(c), 'matched': True} for c in result.matched()],
        'unmatched_sample': [{**asdict(c), 'matched': False}
                             for c in result.unmatched()[:50]],
    }
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"已导出 JSON: {filepath}")


def export_to_json_multi(
    results: List[AnalysisResult],
    filepath: str,
    timestamps: Optional[List[str]] = None,
    selected_indices: Optional[List[int]] = None,
) -> None:
    """合并多次解析结果到单个 JSON.

    selected_indices 为 None 时导出全部; 否则只导出指定索引对应的解析 (0-based).
    """
    from datetime import datetime
    if selected_indices is not None:
        results = [results[i] for i in selected_indices]
        if timestamps is not None:
            timestamps = [timestamps[i] for i in selected_indices]
    if timestamps is None:
        ts_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        timestamps = [ts_now] * len(results)
    data = {
        'session': {
            'count': len(results),
            'exported_at': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        },
        'parses': [
            {
                'parse_index': i,
                'timestamp': ts,
                'parameters': {
                    'sequence': r.sequence,
                    'theoretical_mass': r.theoretical_mass,
                    'observed_mz': r.observed_mz,
                    'charge': r.charge,
                    'observed_neutral_mass': r.observed_neutral,
                    'delta_m': r.delta_m,
                    'tolerance_da': r.tolerance_da,
                    'tolerance_ppm': r.tolerance_ppm,
                    'matched_count': r.matched_count,
                    'total_candidates': len(r.candidates),
                },
                'summary': r.summary,
                'matched': [{**asdict(c), 'matched': True} for c in r.matched()],
                'unmatched_sample': [{**asdict(c), 'matched': False}
                                     for c in r.unmatched()[:50]],
            }
            for i, (r, ts) in enumerate(zip(results, timestamps), 1)
        ],
    }
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"已导出合并 JSON ({len(results)} 次解析): {filepath}")