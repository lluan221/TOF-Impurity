"""Build release/v3.3-dual-exe: 创建 peaks.xlsx 模板和示例."""
import sys
from pathlib import Path

RELEASE = Path(__file__).resolve().parent.parent / "releases" / "v3.3-dual-exe"

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation


def make_template(path: Path, rows=None):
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

    # 录入说明 (F 列)
    ws["F1"] = "录入说明"
    ws["F1"].font = Font(bold=True, color="C00000")
    notes = [
        "1. 4 列: rrt, uv_pct, mz, charge",
        "2. 同一 RRT 多行 = 同一 UV 峰多个 MS 信号",
        "3. 录入顺序 = 强度顺序 (强→弱)",
        "4. rrt 保留 3 位小数, mz 4 位, charge 整数",
        "5. rrt, uv_pct 同一峰必须完全一致",
        "6. 填完保存, 然后再次运行 TOF-Parse.exe",
    ]
    for i, n in enumerate(notes, start=2):
        ws.cell(row=i, column=6).value = n
        ws.cell(row=i, column=6).font = Font(color="595959")
    ws.column_dimensions["F"].width = 60

    # 数据验证
    dv_charge = DataValidation(
        type="whole", operator="greaterThan", formula1=0,
        allow_blank=True, error="charge 必须是正整数",
        errorTitle="无效输入", prompt="正整数 (通常 1 或 2)",
        promptTitle="charge")
    ws.add_data_validation(dv_charge)
    dv_charge.add("D2:D1000")

    dv_num = DataValidation(
        type="decimal", operator="greaterThanOrEqual", formula1=0,
        allow_blank=True, error="必须是正数", errorTitle="无效输入")
    ws.add_data_validation(dv_num)
    dv_num.add("A2:C1000")

    if rows:
        for r in rows:
            ws.append(r)

    wb.save(path)
    print(f"  {path.name}: {len(rows) if rows else 0} 行")


# 空模板
make_template(RELEASE / "templates" / "peaks.xlsx", None)

# 示例 (8 行)
make_template(RELEASE / "sample_project" / "peaks.xlsx", [
    (1.000, 92.50, 446.2399, 1),
    (1.000, 92.50, 546.2798, 1),
    (1.000, 92.50, 462.2298, 1),
    (0.970, 2.10, 446.2399, 1),
    (0.970, 2.10, 488.2509, 1),
    (0.920, 1.50, 624.3066, 1),
    (0.850, 0.80, 428.2221, 1),
    (0.780, 0.40, 223.6233, 2),
])
