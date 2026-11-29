#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TOF-Impurity v8.3 — 多肽质谱杂质解析工具.

v8.2 改动:
- 与 M 比较: 结果表 / CSV / JSON / 报告显示 M+42.0106
- SPPS 侧链连接方式: 先接 (逐步) / 后接 (主链完成后, GUI 默认) / 预装 (整段)
- 新增「序列清洗」页: 去 α/β/γ、alpha/beta/gamma、位置编号; 一键填入杂质解析

v8.3 改动:
- 自定义组合: 直接输 -C20-Glu-Glu +6Glu +Ac, 工具自动算质量
- 展开备选: 每个候选单独一行 (组号 / 备选标记)
- 可能性分层: 高/中/低 + 只看高/中; data/modifications.csv 可选 priority 列
- 侧链片段缺失 / 重复插入 (+6Glu) / 联合组合 (缺失+插入+修饰)
- 降噪: 2BrZ/ClZ/ClTrt 等罕见条目默认低分; 默认高+中过滤
- v8.3 debug: AnalysisArgs dataclass / known-token 自定义组合解析 /
  CSV priority 全量填充 / CLI-batch-GUI 参数一致 / 12 项独立复审修复

数据层仍可热编辑: _internal/data/amino_acids.csv / modifications.csv.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.tof.gui import main

if __name__ == "__main__":
    main()
