#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TOF-Impurity v6.0 — 多肽质谱杂质解析工具 (SPPS 页 bug 修复).

v6.0 相对 v5.4 的改动 (全部为 bug 修复, 无新化学功能):
- SPPS 保护基可清空: 下拉选空 / 选 Free → 文本写 Lys(Free), 自动保护基不再覆盖
- 「填入杂质解析」保留侧链残基 (AEEA-gGlu 等), 只剥保护基 → 理论质量与裸肽列一致
- 序列文本改动未点「计算」→ 下拉/填入前先重算, 不再写到错残基
- 侧链已被接枝基团占用 → 不再提供保护基候选
- 批量导入参数对话框按内容高度打开, 底部按钮不再被裁
- run_all_tests.py: import 失败 = ERROR (非零退出), Skip 单独计数并打印;
  test_xlsm_structure 改 @skipUnless (缺 pywin32 / Excel / xlsm 时显式跳过)
- data 层: applies_to 空格容错; TOF_DATA_FORCE_INLINE 运行期完整还原 inline 表
- 关于对话框垂直居中修正 (460 → 540)

沿用 v5.4:
- 三种质量列: 裸肽 / 带Fmoc / 带Fmoc+侧链保护基
- 表格「保护基」列可双击下拉改 (常用 + Free + 自定义输入), 优先于序列里手写的
- 双击表格 / 「填入杂质解析」按钮: 把该 cycle 的截短序列送进杂质解析页

数据层零改动. 仍可在 _internal/data/amino_acids.csv / modifications.csv 热编辑.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.tof.gui import main

if __name__ == "__main__":
    main()
