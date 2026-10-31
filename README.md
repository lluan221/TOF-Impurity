# TOF-Impurity

> 多肽质谱杂质解析工具 (Peptide Mass Spectrometry Impurity Analyzer)
> 作者: Liqiang · 许可证: MIT · 当前版本: v6.0

[多肽杂质库 69 条] · [GUI + CLI 双模式] · [零第三方依赖] · [304 自动化测试]

---

## 简介

TOF-Impurity 是一款面向多肽合成 / 重组药物 / 质谱解析的杂质归属工具.
给定一条多肽序列与一个 m/z 信号, 它能枚举所有可能的"理论杂质"候选
(缺失 AA / 插入 AA / 副产物叠加 / 修饰 / 二硫键副产物 / 氧化产物 / ...)
并按 Δm (偏差) 排序, 帮助实验人员快速定位真实杂质.

化学库内置 **69 条杂质修饰** (SPPS 副反应 / 缩合剂封端 / 二硫键副产物 /
氧化扩展 / 磷酸 / 糖化 / 烷化 / 实验操作标志), NIST 单同位素原子量表
(P/Cl/Br 已扩), 同位素自检 (< 0.001 Da 警告阈值).

适合场景:
- 多肽合成杂质归属 (SPPS 缩合剂残留 / 保护基丢失 / 脱水 / 氧化)
- 重组药物二硫键副产物 (Trisulfide / Lanthionine)
- 蛋白 PTM 解析 (Phosphorylation / Glycation / Tyr chlorination)
- LC/MS 常见 artifact 排查 (NEM / IAM / DTT alkylation)
- 多峰 MS 信号统一解析 (peak_analyze Pass 1/2 双阶段)

---

## 特性

- **零第三方依赖**: 仅 Python 3.12+ 标准库 + Tkinter, 装好 Python 即可跑
- **GUI + CLI 双模式**: Tkinter 单窗口交互 (`src/tof/gui.py`) + 命令行 (`src/tof/cli.py`)
- **数据层热编辑**: 改 `data/amino_acids.csv` 或 `data/modifications.csv` 后重启即生效, 无需重新编译
- **304 自动化测试**: 23 个测试模块, glob 自动发现 (修过 BUG #57); 其中 6 项 xlsm 结构测试需要 pywin32 + Excel, 缺失时显式 SKIP
- **PyInstaller onedir 打包**: 24M 单 exe + `_internal/`, 启动 ~0.3s
- **v4.9 化学重组搜索**: 3 checkbox (氨基酸缺失 / 氨基酸插入 / 副产物叠加) + 3 Combobox (K/I/M)
- **v5.3+ SPPS 逐 cycle 页**: 裸肽 / 带 Fmoc / 带 Fmoc+侧链保护基三列精确质量, 保护基可下拉编辑 (v6.0 支持清空为 `Free`)

---

## 系统要求

- **Python**: 3.12+ (开发环境: 3.14, 含 PEP 604 union syntax)
- **操作系统**: Windows / macOS / Linux (Tkinter 跨平台)
- **磁盘**: 源码 < 5M, 打包后 ~24M
- **内存**: 启动 < 100M

---

## 安装

### 方式 A: 源码运行 (推荐开发)

```bash
git clone https://github.com/<user>/TOF-Impurity.git
cd TOF-Impurity
python TOF-Impurity-v6.0.py
```

### 方式 B: 预编译 exe (推荐用户)

下载 [Releases](https://github.com/<user>/TOF-Impurity/releases) 页面最新 `v6.0-onedir.zip`,
解压双击 `TOF-Impurity-v6.0-onedir.exe` 即可.

---

## 快速开始

### GUI 模式

```bash
python TOF-Impurity-v6.0.py
```

打开窗口后:
1. 序列框输入 `AWLG` (1-letter) 或 `H-Tyr-Leu-OH` (复杂序列)
2. m/z 输入 `446.24` (AWLG + 质子)
3. 电荷 `1`, 偏差 `0.5 Da`
4. 点"分析", 结果按 Δm 排序

### CLI 模式

```bash
python -m tof.cli --sequence AWLG --mz 446.24 --charge 1 --tolerance 0.5
```

### 多峰解析 (peak_analyze)

```bash
python peak_analyze.py run ./my_project
```

(读 `peaks.xlsx` + `project.ini` → 写 `peaks_draft.xlsx` → 用户勾确认 →
读 draft → 写 `peaks_final.xlsx` + `peaks_final.md` 周报)

---

## 项目结构

```
TOF-Impurity/
├── src/tof/                  # 主包 (15 .py, 零第三方依赖)
│   ├── constants.py          # NIST 原子量表 + 物理常量
│   ├── residues.py           # 残基表 (inline + CSV override)
│   ├── modifications.py      # 修饰表 (69 条 inline) + Free 侧链哨兵
│   ├── data.py               # CSV 加载 + 同位素自检
│   ├── sequence.py           # 序列 ↔ 分子量 / m/z ↔ 中性质量
│   ├── parse.py              # 复杂序列解析 (N 端保护 / 侧链 / C 端酰胺)
│   ├── peptides.py           # 2/3/4 肽段字典 (780/10660/111930)
│   ├── analyze.py            # 核心分析 + 组合候选生成
│   ├── unimod.py             # Unimod 全量库适配 (可选)
│   ├── importers.py          # CSV 批量导入
│   ├── report.py             # CSV/JSON 导出
│   ├── spps.py               # SPPS 逐 cycle 质量 / 序列格式化
│   ├── cli.py                # 命令行入口
│   └── gui.py                # Tkinter 单窗口 GUI (杂质解析 + SPPS 两页)
├── data/                     # 数据层 (热编辑)
│   ├── amino_acids.csv       # 39 残基 (20 标准 + 19 非标)
│   ├── modifications.csv     # 69 修饰 + 侧链保护基词表
│   └── unimod.db             # Unimod 子集 (SQLite, ~30 修饰)
├── tests/                    # 23 测试模块 (304 测试 + 6 可选 xlsm)
├── docs/                     # 文档 (CHANGELOG / 数据层 / 自审流程 / ...)
├── TOF-Impurity-v6.0.py      # 主入口脚本
├── TOF-Impurity-v6.0-onedir.spec  # PyInstaller spec
└── releases/                 # 打包产物 (v6.0-onedir/, 待构建)
```

---

## 文档

- [docs/v4_5_CHANGELOG.md](docs/v4_5_CHANGELOG.md) — v4.5 ~ v6.0 改动历史 + 自审 bug 记录
- [docs/ADD_NEW_AA.md](docs/ADD_NEW_AA.md) — 如何添加新氨基酸残基
- [docs/DATA_LAYER.md](docs/DATA_LAYER.md) — 数据层 (CSV) 架构说明
- [docs/CODE_REVIEW_CHECKLIST.md](docs/CODE_REVIEW_CHECKLIST.md) — 自审流程 (A-F 六块)
- [docs/历史记录.md](docs/历史记录.md) — 多仓库合并日志

---

## 测试

```bash
python run_all_tests.py
```

汇总输出 `passed/total passed, skipped, module load error(s)`; import 失败会以
非零退出码结束, 不再静默算作"全过". `test_xlsm_structure` 缺 pywin32 + Excel 时
显示为 6 个 skipped (不是失败).

v6.0 验收结果 (2026-10-31): **304/310 passed, 6 skipped, 0 module load error(s)**.

测试涵盖:

- 数据层加载 (CSV / inline / 同位素自检 / forced inline 还原)
- 序列解析 (1-letter / 3-letter / 复杂序列)
- 修饰匹配 (69 条全部)
- 组合搜索 (缺失 / 插入 / 副产物叠加)
- GUI 烟测 (实例化 / Ctrl+C / Treeview)
- Unimod 集成 (可选数据库)
- 端到端 (peak_analyze Pass 1/2)

---

## 打包

```bash
python -m PyInstaller --clean TOF-Impurity-v6.0-onedir.spec
cp -r dist/TOF-Impurity-v6.0-onedir releases/
```

打包瘦身策略 (v5.0):

1. **数据白名单**: 只打包 3 个运行时文件 (amino_acids.csv + modifications.csv + unimod.db), 砍 unimod.xml 2.4M
2. **二进制精简**: excludes `ssl`/`_ssl` + 手动剔除 `libcrypto-3.dll` / `libssl-3.dll` / `_ssl.pyd` (~5.2M)
3. **strip=True**: 删符号表 (~100-300K)

---

## 贡献

欢迎 Issues / PRs. 提交前请:

1. 跑 `python run_all_tests.py` 确保全部通过 (skipped / load error 均为 0 或有明确说明)
2. 改动功能时, 按 `docs/CODE_REVIEW_CHECKLIST.md` 的"实战模板"列边界条件
3. 自审发现 bug 时, **必须**更新:
   - [docs/v4_5_CHANGELOG.md](docs/v4_5_CHANGELOG.md) (加新 bug 行)
   - [docs/CODE_REVIEW_CHECKLIST.md](docs/CODE_REVIEW_CHECKLIST.md) (历史教训区加一条)

---

## 许可证

本项目使用 **MIT 许可证** — 见 [LICENSE](LICENSE) 文件.

---

## 作者与致谢

**作者**: Liqiang

化学库扩充受益于 SPPS / LC/MS 杂质研究文献与开源社区 (Unimod / Pyteomics / pyOpenMS).

AI 辅助开发:

- [Claude Code](https://claude.com/claude-code) (Anthropic 编码 agent)
- MiniMax-M3 (基础模型) — 自审流程沉淀于 `docs/CODE_REVIEW_CHECKLIST.md`.

---

## Star History

如果这个项目对你的工作有帮助, 欢迎 ⭐ Star!
