# TOF-Impurity 改进方向调研 (Improvement Research)

> **状态**: 调研已完成, 程序暂停改动. 待用户后续指示再实施.  
> **调研时间**: 2026-09-05  
> **对应版本**: v4.4 / v4.4.1-onedir

---

## 0. 调研背景

数据层 ([data/](data/) + [src/tof/data.py](src/tof/data.py) + [src/tof/residues.py](src/tof/residues.py)) 已确认可热编辑:
- CSV 改 → 重启 → 字典 (残基表/1-letter 映射/2-3-4 肽组合字典) 自动重建
- onedir 用户: 编辑 `v4.4.1-onedir/_internal/data/amino_acids.csv` 即可, **不需重打包**
- 源码用户: 编辑仓库根的 `data/amino_acids.csv`
- 同位素自检在 import 时跑, mass vs composition 偏差 > 0.001 Da 警告

数据层不是问题. 本文聚焦**其他层**的改进机会.

---

## 1. 当前架构 (13 模块, 175 KB)

```
数据层 (✅ 完整)         输入层 (✅ 完整)        计算层 (⚠️ 基础够用)
├─ constants.py          ├─ sequence.py         ├─ peptides.py  (n-gram dict)
├─ residues.py           └─ parse.py            └─ analyze.py   (combo/matching)
├─ data.py                                       (~20 KB, 核心)
├─ modifications.py
└─ unimod.py

输出层 (⚠️ 仅 CSV/JSON)   入口层 (⚠️ 功能齐, 体验粗)
├─ report.py             ├─ cli.py    (交互终端)
└─ aligned_table         └─ gui.py    (Tkinter 27 KB)
```

公开 API: [src/tof/__init__.py](src/tof/__init__.py) (~3.6 KB).

---

## 2. 行业标准 vs 现状对比

参考工具:
- [mMass 3](https://pubmed.gov/20465224/) — 单谱分析开源标杆 (已停更)
- [OpenMS / TOPPAS](https://www.openms.de/tutorials/batch-processing/) — 批处理工作流引擎
- [PEAKS / Spectronaut / Byonic](https://zipdo.co/best/peptide-analysis-software/) — 现代商业
- [Top 10 MS Software 2026](https://worldmetrics.org/best/mass-spectrometry-software/)
- [peptide impurity identification guide](https://www.chemverify.com/learn/peptide-impurities-deletion-sequences-truncations)
- [TOF MS software features](https://harrisonjack.co.uk/time-of-flight-mass-spectrometer/)
- [TOFHunter (RSC 2025)](https://pubs.rsc.org/id/content/articlehtml/2025/ja/d4ja00331d) — ICP-TOF 开源参考

| 行业标准功能 | 现状 | 差距 | 优先级 |
|---|---|---|---|
| 原始数据导入 (.mzML/.mzXML/.raw) | ❌ 手动输入 m/z+charge | 大 | 中 |
| 峰检测 / 去卷积 | ❌ | 大 | 低 |
| LC 保留时间对齐 | ❌ 不支持 LC 维度 | 大 | 低 |
| MS/MS 碎片匹配 (b/y 离子) | ❌ 仅 MS1 | 大 | 低 |
| PTM 位点定位评分 | ⚠️ 仅按总质量, 不区分位点 | 中 | 低 |
| 同位素分布模拟 + 谱图叠加 | ⚠️ 仅自检 CSV | 中 | **高** |
| FDR / 诱饵库 | ❌ | 中 | 低 |
| 定量 (峰面积积分) | ❌ 仅定性 | 中 | 低 |
| **批处理 (CSV→CSV)** | ❌ GUI 手动 | 大 | **高** |
| 校准 (Lock mass) | ❌ | 小 | 低 |
| **PDF 报告 (GMP)** | ❌ | 中 | **高** |
| **审计日志 / 21 CFR Part 11** | ❌ | 中 | 中 (合规场景) |
| **配置 / 持久化** | ❌ 硬编码 | 小 | **高** |
| 插件 / 自定义修饰 | ⚠️ 只能改 CSV | 小 | 中 |
| 多语言 i18n | ❌ 中文硬编码 | 小 | 低 |
| **深色模式** | ❌ vista 主题 | 小 | **高** |
| **进度反馈 (长任务)** | ❌ GUI 卡死假象 | 小 | **高** |
| **mzML 导入** | ❌ | 大 | 中 |
| **Excel (.xlsx) 导出** | ❌ 仅 CSV/JSON | 中 | **高** |
| **会话保存 / 加载** | ❌ 跨会话丢 | 小 | **高** |

---

## 3. 按优先级排序的改进项

### 🟢 快速胜利 (1 天, 用户立即受益)

| # | 改进 | 收益 | 备注 |
|---|---|---|---|
| 1 | Treeview 搜索/过滤框 | 100+ 行结果秒找目标 | 现有 ttk.Entry + 实时过滤 |
| 2 | 行按偏差着色 (绿/黄/红) | 一眼看出异常 | Treeview tag 配色, 阈值可配 |
| 3 | 深色模式开关 | 夜班 / 笔记本电池省眼 | ttk 切换 theme + 自定义配色 |
| 4 | 拖拽文件到 GUI 窗口 | 拖 CSV 直接批量 | tkinterdnd2 或内置 tk.dnd |
| 5 | CLI 批处理 (`--batch input.csv -o out.csv`) | **批量解析** | 已有 analyze() 函数, 只加 I/O |
| 6 | 进度条 (aggressive 模式) | 不再"卡死"假象 | ttk.Progressbar + 后台线程 |
| 7 | 容差 / 修饰 tooltip 提示 | 新手上手快 | balloon / ttk.Label.bind |
| 8 | 历史持久化 (退出自动存 `~/.tof_history.json`) | 跨会话保留 | 启动时读, 每次解析追加 |

### 🟡 中等投入 (3-7 天, 显著功能升级)

| # | 改进 | 收益 | 备注 |
|---|---|---|---|
| 9 | PDF 导出 (reportlab) | GMP/合规 | 现成库, 模板化报告 |
| 10 | Excel (.xlsx) 导出 (openpyxl) | 化学家最爱 | 现成库, 多 sheet |
| 11 | mzML 导入 (pyteomics) | LC-MS 数据接入 | 现成库, 单文件导入 |
| 12 | 同位素分布模拟 + 谱图叠加 | 验证组成 | matplotlib 一张图 |
| 13 | 工具栏图标 (PNG base64 内嵌) | 颜值 + 易用 | ttk 按钮 + 自绘图标 |
| 14 | 保存/加载会话 (.tofp 文件) | 跨天工作 | pickle + 自定义格式 |
| 15 | 配置文件 (~/.tof_config.yaml) | 用户自定义默认容差/组合/路径 | PyYAML, 几行代码 |
| 16 | 双窗口对比 (同一序列, 两个 m/z 并排) | 方法学比较 | 复制 App + 同步滚动 |
| 17 | Unimod 库 GUI 浏览器 | 用 Unimod 不再瞎猜 | 导入 unimod.db, Treeview + 过滤 |
| 18 | 电荷自动反卷积 (同位素间距推 z) | 输错电荷自动救 | 计算相邻峰 Δm, 找最大公约数 |

### 🔴 大型改造 (1 个月+, 战略价值)

| # | 改进 | 收益 | 风险 |
|---|---|---|---|
| 19 | MS/MS 碎片匹配 (b/y 离子理论谱) | 结构鉴定 | 复杂, 需新引擎 |
| 20 | FDR 诱饵库 + 评分 | 统计置信 | 需 PTM scoring 配合 |
| 21 | PTM 位点定位评分 (PTMProphet 风格) | 多位点候选排序 | 数学复杂 |
| 22 | 安装包 (NSIS / Inno Setup) | Start Menu + 卸载 | 打包复杂度上升 |
| 23 | 插件系统 (entry_points) | 第三方扩展 | API 稳定性负担 |
| 24 | i18n (gettext + .po) | 多语言分发 | 重构所有 UI 字符串 |
| 25 | LIMS REST API 适配器 | 自动化实验室 | 需接口规范 |

### ⏭️ 建议跳过 (ROI 低)

- ML 分类器 (数据量小, 规则够用)
- 云同步 / 协作 (个人工具, 无必要)
- KMD 分析 (聚合物专属, 与多肽无关)
- Web 版 (Tkinter exe 已够用, Web 维护成本高)

---

## 4. 代码层面的现有问题 (顺手修)

读源码时注意到:

1. **[src/tof/cli.py:189-225](src/tof/cli.py#L189-L225)** — CLI 主循环不支持 `--batch` 参数, 不能脚本调用. 想跑批处理目前只能 GUI 手动点.
2. **[src/tof/cli.py:18-22](src/tof/cli.py#L18-L22)** — stdout 编码重设在 `__init__` 顶部, 但 GUI 模式下也走 cli.py, 不必要.
3. **[src/tof/gui.py:39](src/tof/gui.py#L39)** — 字体硬编码 "Microsoft YaHei", 非 Windows 直接方块.
4. **[src/tof/analyze.py](src/tof/analyze.py)** — `aggressive` 模式无进度回调, 大序列 (>50 AA) 可能卡 5+ 秒, GUI 无响应.
5. **[src/tof/data.py](src/tof/data.py)** — `use_unimod` 是 bool, 但实际三态 (off / builtin / unimod) 更合理.
6. **测试覆盖** — 19 个测试主要集中在数据/报告, GUI/analyze 边界条件测试少.

---

## 5. Top 5 推荐 (你的 ROI 排序)

如果只能做 5 件事, 推荐:

| 优先级 | 功能 | 工作量 | 收益 |
|---|---|---|---|
| **1** | **CLI 批处理** (`--batch`) | 半天 | 打开新工作流, 不用 GUI 也能量产 |
| **2** | **行着色 + 过滤** | 半天 | 视觉提升, 100+ 行结果秒读 |
| **3** | **PDF/Excel 双导出** | 1 天 | GMP 友好, 上游/下游对接 |
| **4** | **历史持久化** | 半天 | 跨会话, 不会"误关丢数据" |
| **5** | **mzML 导入** | 2-3 天 | 从"手敲 m/z"升级到"拖谱图进来" |

合计 5-7 天, 把工具从"能用"推到"好用".

---

## 6. 后续行动

- **当前**: 程序冻结, 用户未指示改动.
- **待用户决策**: 选 1-2 个快速胜利开干 (推荐 #2 行着色 + #1 批处理 CLI).
- **归档触发**: 本次调研不写代码, 仅作参考.

---

## 7. 参考资源

### 文献
- [mMass 3: Cross-Platform MS Analysis (Strohalm et al., 2010)](https://pubmed.gov/20465224/)
- [TOFHunter (RSC J. Anal. At. Spectrom. 2025)](https://pubs.rsc.org/id/content/articlehtml/2025/ja/d4ja00331d)

### 工具
- [OpenMS TOPPAS 批处理](https://www.openms.de/tutorials/batch-processing/)
- [PEAKS / Spectronaut / Byonic](https://zipdo.co/best/peptide-analysis-software/)
- [Top 10 MS Software 2026](https://worldmetrics.org/best/mass-spectrometry-software/)
- [Top 8 Peptide Analysis Software](https://zipdo.co/best/peptide-analysis-software/)
- [MS Software List (Wikipedia)](https://en-wikipedia--on--ipfs-org.ipns.dweb.link/wiki/List_of_mass_spectrometry_software)

### 业务流程
- [Peptide Impurity Identification](https://www.chemverify.com/learn/peptide-impurities-deletion-sequences-truncations)
- [Peptide Purity Testing Guide](https://avmlabsusa.com/peptide-purity-testing/)
- [TOF MS Overview](https://harrisonjack.co.uk/time-of-flight-mass-spectrometer/)
- [HPLC vs MS for Peptide Testing](https://acslabtest.com/hplc-vs-mass-spectrometry)
- [LIMS + Mass Spec Integration](https://www.thermofisher.com/blog/lab-automation/best-practices-lims-mass-spectrometry)

### 自动化与合规
- [LIMS Batch Processing](https://www.labvantage.com/peptide-mass-spectrometry-automated-batch-processing)
- [21 CFR Part 11 + MS Labs](https://www.thermofisher.com/blog/lab-automation/best-practices-lims-mass-spectrometry)
- [CDMO Peptide QC Automation](https://www.chromatographyonline.com/view/automation-synthetic-peptide-qc-lc-ms-cdmo)
