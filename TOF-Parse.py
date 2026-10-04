#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TOF-Parse: 多肽 MS 信号解析 (Pass 1)
=====================================

读取**同目录**下的 peaks.xlsx (推荐) 或 peaks.csv, 解析每个 MS 信号,
生成 peaks_draft.xlsx (含确认列, 数字格式). 同目录还需要 project.ini.

用法:
  双击运行, 或命令行:
    TOF-Parse.exe

依赖:
  - project.ini   (同目录, 项目配置)
  - peaks.xlsx    (同目录, 4 列: rrt, uv_pct, mz, charge, 强→弱排序)
    或 peaks.csv  (兼容旧格式)

输出:
  - peaks_draft.xlsx  (同目录)

首次运行 (peaks.xlsx 不存在):
  自动创建 peaks.xlsx 模板, 你填好 MS 信号后再次运行.
"""
import sys
from pathlib import Path


def _app_dir() -> Path:
    """工作目录:
    - PyInstaller 模式 (frozen): .exe 同级目录
    - 开发模式: 当前工作目录 (用户 cd 到项目目录)
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path.cwd()


def _create_peaks_template(path: Path):
    """创建空 peaks.xlsx 模板, 用户在 Excel 填 MS 信号."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    ws = wb.active
    ws.title = "MS信号"

    # 表头
    headers = ["rrt", "uv_pct", "mz", "charge"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4472C4")

    # 列宽
    ws.column_dimensions["A"].width = 10
    ws.column_dimensions["B"].width = 10
    ws.column_dimensions["C"].width = 14
    ws.column_dimensions["D"].width = 10

    # 数字格式
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row + 50):
        row[0].number_format = "0.000"
        row[1].number_format = "0.00"
        row[2].number_format = "0.0000"
        row[3].number_format = "0"

    # 冻结首行
    ws.freeze_panes = "A2"

    # 说明
    ws["F1"] = "录入说明"
    ws["F1"].font = Font(bold=True, color="C00000")
    ws["F2"] = "1. 4 列: rrt, uv_pct, mz, charge"
    ws["F3"] = "2. 同一 RRT 多行 = 同一 UV 峰多个 MS 信号"
    ws["F4"] = "3. 录入顺序 = 强度顺序 (强→弱)"
    ws["F5"] = "4. rrt 保留 3 位小数, mz 4 位, charge 整数"
    ws["F6"] = "5. rrt, uv_pct 同一峰必须完全一致"
    ws["F7"] = "6. 填完保存, 然后再次运行 TOF-Parse.exe"
    for r in range(2, 8):
        ws[f"F{r}"].font = Font(color="595959")
    ws.column_dimensions["F"].width = 60

    # 数据验证: charge 必须是整数
    dv_charge = DataValidation(
        type="whole", operator="greaterThan", formula1=0,
        allow_blank=True,
        error="charge 必须是正整数",
        errorTitle="无效输入",
        prompt="正整数 (通常 1 或 2)",
        promptTitle="charge",
    )
    ws.add_data_validation(dv_charge)
    dv_charge.add("D2:D1000")

    # 数据验证: rrt, uv_pct, mz 必须是数字
    dv_num = DataValidation(
        type="decimal", operator="greaterThanOrEqual", formula1=0,
        allow_blank=True,
        error="必须是正数",
        errorTitle="无效输入",
    )
    ws.add_data_validation(dv_num)
    dv_num.add("A2:C1000")

    wb.save(path)


def main():
    # 强制 UTF-8 输出
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    # 把同目录加到 sys.path 以便找到 peak_analyze (开发模式)
    app_dir = _app_dir()
    if str(app_dir) not in sys.path:
        sys.path.insert(0, str(app_dir))

    # 延迟 import (在 app_dir 加入 path 之后)
    from openpyxl import Workbook
    from openpyxl.styles import Font

    import peak_analyze

    project_ini = app_dir / "project.ini"
    peaks_xlsx = app_dir / "peaks.xlsx"
    peaks_csv = app_dir / "peaks.csv"
    draft_xlsx = app_dir / "peaks_draft.xlsx"

    # 检查 project.ini
    if not project_ini.is_file():
        print("=" * 60, file=sys.stderr)
        print("错误: 找不到 project.ini", file=sys.stderr)
        print(f"  路径: {project_ini}", file=sys.stderr)
        print("  提示: 从原 TOF-Impurity 目录复制 project.ini 到这里", file=sys.stderr)
        print("  模板字段:", file=sys.stderr)
        print("    [project]", file=sys.stderr)
        print("    sequence = AWLG    # 或 theoretical_mass = 444.234", file=sys.stderr)
        print("    tolerance_da = 0.05", file=sys.stderr)
        print("    combo_mode = single", file=sys.stderr)
        print("    use_unimod = false", file=sys.stderr)
        print("    main_rrt = 1.000", file=sys.stderr)
        print("=" * 60, file=sys.stderr)
        sys.exit(1)

    # 确定输入文件
    if peaks_xlsx.is_file():
        in_path = peaks_xlsx
        in_kind = "xlsx"
    elif peaks_csv.is_file():
        in_path = peaks_csv
        in_kind = "csv"
    else:
        # 首次运行: 创建模板
        _create_peaks_template(peaks_xlsx)
        print("=" * 60)
        print(f"首次运行: 已创建空模板")
        print(f"  {peaks_xlsx}")
        print()
        print(f"下一步:")
        print(f"  1. 在 Excel 中打开 peaks.xlsx")
        print(f"  2. 填入 MS 信号 (4 列: rrt, uv_pct, mz, charge)")
        print(f"  3. 保存并关闭")
        print(f"  4. 再次双击 TOF-Parse.exe")
        print("=" * 60)
        sys.exit(0)

    print(f"读取: {in_path.name} ({in_kind})")
    print(f"项目配置: {project_ini.name}")

    # 解析
    try:
        cfg = peak_analyze._load_project(app_dir)
        # 检查 unimod.db 状态 (三处查找: exe 同级 / _MEIPASS bundle / 源码同级)
        candidates = [
            app_dir / "data" / "unimod.db",
            Path(getattr(sys, "_MEIPASS", "")) / "data" / "unimod.db",
        ]
        unimod_path = next((p for p in candidates if p.is_file()), None)
        use_unimod = cfg.get("use_unimod", False)
        if use_unimod:
            if unimod_path:
                size_kb = unimod_path.stat().st_size / 1024
                print(f"Unimod: 启用 ({unimod_path.name}, {size_kb:.0f} KB)")
            else:
                print(f"Unimod: 启用 (但 data\\unimod.db 不存在, 回落到本地字典)")
        else:
            print(f"Unimod: 关闭 (本地精选约 30 修饰)")

        peak_analyze.cmd_draft_project(app_dir, cfg, in_path, draft_xlsx)
    except SystemExit:
        raise
    except Exception as e:
        print(f"\n错误: {e}", file=sys.stderr)
        sys.exit(1)

    print()
    print("=" * 60)
    print(f"完成: {draft_xlsx.name}")
    print()
    print(f"下一步:")
    print(f"  1. 在 Excel 中打开 peaks_draft.xlsx")
    print(f"  2. 在 '确认' 列把认可的候选标记为 TRUE")
    print(f"  3. 保存并关闭")
    print(f"  4. 双击 TOF-Report.exe 生成报告")
    print("=" * 60)


if __name__ == "__main__":
    main()
