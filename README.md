# TOF-Impurity

> Peptide Mass Spectrometry Impurity Analyzer

**给定多肽序列和实测 m/z，枚举杂质候选、按 Δm 排序，并给出可解释的归属建议。**

English: Given a peptide sequence and an observed m/z, TOF-Impurity enumerates
theoretical impurity candidates, ranks them by mass error, and returns an
interpretable shortlist for a manual first pass.

`Python 3.12+` · `MIT` · `31 test modules` · `GUI + CLI` · `zero dependencies`

![TOF-Impurity GUI](docs/images/gui.png)

## 30 秒示例

```bash
python scripts/demo.py
```

```text
AWLG: M = 445.2326 Da, observed m/z = 446.24 (z=1)
2 matched / 42 candidates

candidate                                  dm(Da)  category
产品 (主峰)                                   +0.0000  产品
-Ala + NN-Dimethylcarbamylation           -0.0000  组合修饰

closest non-matching candidates:
Methylation (+CH2)                       +14.0157  修饰-其他
Oxidation (+O)                           +15.9949  修饰-氧化
Ammonium adduct (+NH4-H)                 +17.0266  修饰-盐加合物
Sodium adduct (+Na-H)                    +21.9819  修饰-盐加合物
Formylation (CHO)                        +27.9949  修饰-保护基残留
```

> 读法：第一行是主峰；第二行是同一质量下的另一个候选；下面是按 |Δm| 排序的最近未匹配候选。

面向多肽合成 / 工艺化学与质谱分析：输入序列 + 实测 m/z，输出候选杂质、质量偏差和可能来源。
目标是在手工解析前先拿到一个**可验证的 first pass**。

## 快速开始

`Windows / macOS / Linux` · `Python 3.12+` · `no third-party packages`

```bash
git clone https://github.com/lluan221/TOF-Impurity.git
cd TOF-Impurity

python TOF-Impurity-v9.0.py        # GUI
python scripts/demo.py             # 30 秒命令行示例
PYTHONPATH=src python -m tof.cli   # 交互式 CLI
```

Windows x64：最新可执行包为 **v9.0** ——
[TOF-Impurity-v9.0-onedir.zip](https://github.com/lluan221/TOF-Impurity/releases/download/v9.0/TOF-Impurity-v9.0-onedir.zip)，
解压后双击 `TOF-Impurity-v9.0-onedir.exe`。v5.2 等历史包仍在
[Releases](https://github.com/lluan221/TOF-Impurity/releases) 页面。
macOS / Linux 请源码运行（零第三方依赖）。

## English overview

TOF-Impurity is a peptide impurity assignment tool for SPPS process chemistry
and mass spectrometry. It takes a known peptide sequence plus an observed m/z,
enumerates chemically plausible impurities (missing/inserted residues,
byproducts, modifications, disulfide artifacts), and ranks them by mass error.
It ships with a Tkinter GUI, an interactive CLI, and a batch importer.
No third-party Python packages are required; everything runs offline.

## 工作原理

```text
sequence + m/z
   → parse sequence (residues, side-chain protections, termini)
   → theoretical mass
   → candidate generation (loss / insertion / byproduct / modification)
   → mass matching (Δm, isotope envelope)
   → ranking + report (GUI table / CSV / JSON / Markdown)
```

化学问题被拆成 **解析 → 生成 → 匹配 → 排序** 四段，每段都能单独测试和替换。

## 核心特性

- **Sequence-aware candidate generation** — 缺失/插入残基、副产物叠加、修饰、二硫键副产物，按序列实际组成过滤。
- **SPPS-specific chemistry** — 133 条杂质修饰、37 个侧链保护基、伪脯/EDT 杂质、FIO 中间体反向比对。
- **Interpretable output** — 候选名称、Δm、置信层、可能性分层，可导出 CSV / JSON / Markdown。
- **GUI + CLI + batch** — 单样品交互、批量 CSV 导入、脚本调用。
- **Zero dependencies, offline** — Python 标准库 + Tkinter，不联网也能跑。
- **Tested** — 31 个测试模块，含 golden tests（质量计算 / 保护基 / 序列解析）。

## 适用场景

- 多肽合成杂质归属（缩合剂残留、保护基丢失、脱水、氧化）
- 重组药物/药物肽的二硫键副产物与氧化产物排查
- 常见蛋白 PTM / LC-MS artifact 的质量核对
- FIO 中间体反向比对：完整序列 + 取样 cycle + 峰表 → 中间体杂质库匹配

## 验证与限制

- **验证**：31 个测试模块；golden tests 覆盖质量计算、保护基、序列解析；示例数据全部为合成或公开序列。
- **性能**（开发机 Python 3.14，参见 `docs/benchmarks/`）：K=2/M=2 子集约 **24 ms**；批量 10 行约 **5 ms**（纯计算，不含 Excel I/O）。
- **限制**：需要已知序列；不做 de novo 测序；基于质量匹配，不预测保留时间；长肽候选组合多，需要按置信层/可能性过滤；结果用于缩小范围，不替代 MS/MS 验证。
- **数据政策**：仓库内所有示例均为合成或公开序列，不含客户数据。

## 文档

- [docs/v4_5_CHANGELOG.md](docs/v4_5_CHANGELOG.md) — 完整变更历史
- [docs/VERSION_HISTORY_v5.2-v9.0.md](docs/VERSION_HISTORY_v5.2-v9.0.md) — 版本沿革
- [docs/ADD_NEW_AA.md](docs/ADD_NEW_AA.md) — 添加新氨基酸 / 修饰
- [docs/DATA_LAYER.md](docs/DATA_LAYER.md) — CSV 数据层与热编辑
- [docs/fio_template/README.md](docs/fio_template/README.md) — FIO 反向比对项目模板
- [docs/CODE_REVIEW_CHECKLIST.md](docs/CODE_REVIEW_CHECKLIST.md) — 自审流程

## 参与与反馈

欢迎通过 [GitHub Issues](https://github.com/lluan221/TOF-Impurity/issues) 反馈问题或建议。
提交 PR 前请运行：

```bash
python run_all_tests.py
```

## 许可证

MIT — 见 [LICENSE](LICENSE)。

## 作者与致谢

**作者**: Liqiang

化学库扩充受益于 SPPS / LC/MS 杂质研究文献与开源社区（Unimod / Pyteomics / pyOpenMS）。

AI 辅助开发：

- v5.2 – v6.3：Claude Code + MiniMax-M3
- v6.3 之后（v7.0 起）：Claude Code + DeepSeek
