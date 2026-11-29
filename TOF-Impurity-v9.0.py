#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TOF-Impurity v9.0 — 多肽质谱杂质解析工具.

v9.0 改动:
- FIO 反向比对: 完整序列 + FIO cycle + 峰表 → Fmoc 中间体杂质库 → 多峰匹配;
  新页签「FIO 反向比对」, `python -m tof.reverse <项目目录>` 批量.
- 包络顶点: 按碳数 Binomial 众数算 apex, 匹配 apex ± 邻峰.
- 输入模板: docs/fio_template/ (project.ini + peaks.csv).

v8.3.1 改动:
- +44 杂质归因: Boc 脱保护不完全 (氨基甲酸酯) = 43.98983 (单同位素 CO2),
  取代原 44.0095 (平均分子量); 所有游离胺适用, 可能性=高.
- 精确质量审计: 铵加合物改为 +NH3 (17.02656); -NHCH3 composition 修正;
  TFA/Acetate/Formate/Fmoc fluorene/Carbamylation/Glycation 补 composition;
  同位素自检扩展到 N 端 / C 端 / 侧链保护基段.
- 序列清洗页: 结果框可编辑, 手工修正后直接导入杂质解析.

v8.3 改动:
- 自定义组合: 直接输 -C20-Glu-Glu +6Glu +Ac, 工具自动算质量
- 展开备选: 每个候选单独一行 (组号 / 备选标记)
- 可能性分层: 高/中/低 + 只看高/中; data/modifications.csv 可选 priority 列
- 侧链片段缺失 / 重复插入 (+6Glu) / 联合组合 (缺失+插入+修饰)
- 降噪: 2BrZ/ClZ/ClTrt 等罕见条目默认低分; 默认高+中过滤

v8.2 改动:
- 与 M 比较: 结果表 / CSV / JSON / 报告显示 M+42.0106
- SPPS 侧链连接方式: 先接 (逐步) / 后接 (主链完成后, GUI 默认) / 预装 (整段)
- 新增「序列清洗」页: 去 α/β/γ、alpha/beta/gamma、位置编号; 一键填入杂质解析

数据层仍可热编辑: _internal/data/amino_acids.csv / modifications.csv.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.tof.gui import main

if __name__ == "__main__":
    main()
