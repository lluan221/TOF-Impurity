# peak_analyze 工作流程 (v3 — 双程序 / Excel 模板版)

## 概述

`peak_analyze` 流水线由**两个独立的 .exe** 组成, 都读取**同目录**下的固定文件名表格, 适合每天跑几十次的日常使用:

```
                         同项目目录
                         ├── project.ini
                         ├── peaks.xlsx   (用户填 MS 信号)  ← Excel 模板
                         ├── peaks_draft.xlsx  (TOF-Parse 生成)
                         ├── peaks_final.xlsx  (TOF-Report 生成)
                         ├── peaks_final.md    (TOF-Report 生成, 周报用)
                         ├── TOF-Parse.exe     (双击)
                         └── TOF-Report.exe    (双击)
```

| 步骤 | 程序 | 输入 | 输出 |
|---|---|---|---|
| 1. 录入 | Excel 手动 | — | `peaks.xlsx` |
| 2. 解析 | `TOF-Parse.exe` | `peaks.xlsx` (或 `peaks.csv`) | `peaks_draft.xlsx` |
| 3. 确认 | Excel 手动 | `peaks_draft.xlsx` | (打勾) |
| 4. 报告 | `TOF-Report.exe` | `peaks_draft.xlsx` | `peaks_final.xlsx` + `peaks_final.md` |
| 5. 周报 | 手动复制 | `peaks_final.md` | 贴到周报 |

> 也可用 CLI 模式: `peak_analyze.exe run <project_dir>` (单程序, 智能判断) — 适合脚本/CI 场景, 日常双击推荐用 TOF-Parse / TOF-Report 两个 .exe.

---

## 阶段 0: 准备项目目录

每个项目一个独立目录。**最简部署** (4 步):

1. 新建一个文件夹, 例如 `./projects/2026-W01/`
2. 把 `dist\TOF-Parse.exe` 和 `dist\TOF-Report.exe` 复制过去
3. 在文件夹里新建 `project.ini` (用记事本, 见下)
4. 双击 `TOF-Parse.exe` 一次 → 会自动创建空的 `peaks.xlsx` 模板

之后每天/每次跑样品:
- 在 `peaks.xlsx` 填 MS 信号
- 双击 `TOF-Parse.exe`
- 打开生成的 `peaks_draft.xlsx`, 勾确认列
- 双击 `TOF-Report.exe`
- 把 `peaks_final.md` 贴进周报

**典型时间**: 录数据 1 分钟 + 解析 1 分钟 + 勾选 1 分钟 + 报告生成 10 秒 ≈ 3 分钟/样品

---

## 阶段 1: 编辑 `project.ini`

```ini
[project]
# 必填: 序列或理论质量
sequence = AWLG
# theoretical_mass = 444.2340

# 可选 (有默认值)
tolerance_da = 0.05
combo_mode = single
use_unimod = false     # 默认关闭, 见下面
main_rrt = 1.000
```

字段说明见 `projects\_template\project.ini` 顶部注释 (中文).

### 关于 `use_unimod`

- **默认 `false`** (本地精选 ~30 修饰, 覆盖常见多肽工艺杂质, 速度快)
- 设 `true` 时启用 Unimod 全量库 (**1560+ 修饰**, 已内置在 .exe 里, 双击就能用)
- 切换时不需要重打包, 改 `project.ini` 重跑即可

---

## 阶段 2: 录入 MS 信号到 `peaks.xlsx`

双击 `TOF-Parse.exe` 一次, 会自动在同目录创建 `peaks.xlsx` (含格式 + 数据验证). 在 Excel 中:

| 列 | 类型 | 例子 | 说明 |
|---|---|---|---|
| `rrt` | 浮点 3 位 | 1.000 / 0.970 | 该 UV 峰的相对保留时间 |
| `uv_pct` | 浮点 2 位 | 92.50 | 该 UV 峰 UV 占比% |
| `mz` | 浮点 4 位 | 446.2399 | MS 信号 m/z |
| `charge` | 整数 | 1 | 带电荷数 (通常 1 或 2) |

**录入规则** (与 v2 相同):
- 同一 RRT 多行 = 同一 UV 峰多个 MS 信号
- 同一 RRT 内按强度从强到弱排序
- 该峰最强信号 ≤ 5% 的可不录

---

## 阶段 3: 解析 (Pass 1) — 双击 `TOF-Parse.exe`

输出 `peaks_draft.xlsx` (11 列, 含确认列 + 数字格式).

### 数字格式
- `rrt` 3 位小数
- `mz` 4 位小数
- `mass_delta` / `deviation` 4 位小数
- 底层值仍保 float 全精度, 只显示格式化

### 确认列
- 默认 `FALSE`
- TRUE/FALSE 下拉 (DataValidation)
- 勾选 `TRUE` = "我认为这个候选是真的"

---

## 阶段 4: 报告 (Pass 2) — 双击 `TOF-Report.exe`

输出:
- `peaks_final.xlsx` (3 列: RRT, UV%, 杂质解析)
- `peaks_final.md` (周报用, 含汇总块)

### `peaks_final.md` 格式

```markdown
# 多肽粗肽杂质解析报告

## 汇总

- **主产物 RRT**: 1.000
- **主产物纯度 (UV%)**: 92.50%
- **理论质量 (Da)**: 445.2326
- **实测主产物质量**: 445.2326 Da (主峰最强信号 m/z=446.2399, z=1)
- **质量偏差 (实测-理论)**: +0.0000 Da
- **杂质峰数 (非主峰, 有候选)**: 4
- **isomer 峰数 (mass==主产物)**: 2
- **解析候选总数**: 19
- **已确认候选数**: 0

## 详细杂质列表 (RRT 升序, 分子量 4 位小数)

| RRT | UV% | 杂质解析 |
|---:|---:|---|
| 0.780 | 0.40 | isomer |
| 0.850 | 0.80 | +Unimod#2132 b-type-ion (-18.0106) |
...
```

**直接复制整段 md 贴进周报** (飞书/钉钉/Word/邮件都支持 markdown).

### 数字约定 (强制)

| 字段 | 精度 | 例子 |
|---|---|---|
| RRT | 3 位小数 | `1.000`, `0.970`, `0.780` |
| 分子量 (mass_delta / 杂质解析里) | 4 位小数 | `42.0106`, `-18.0106` |
| UV% | 2 位小数 | `92.50%` |

### 杂质解析列标记

| 标记 | 含义 |
|---|---|
| `M` | 主产物峰 (RRT=1.000 严格匹配), 不展开杂质 |
| `isomer` | 该信号 m/z 反算质量 = 主产物质量 (容差内), 同分异构体 |
| `+名称 (mass.xxxx) ✓` | 候选已确认, 4 位小数 |
| `+名称 (mass.xxxx)` | 候选未确认但仍列出 |
| `(无候选)` | 该峰所有信号都被序列过滤或无匹配 |

### isomer 位置规则

按 CSV 录入顺序插入: 强→弱. 例:
- `[isomer, +Ac]` → `isomer; +Ac ...`
- `[+Ac, isomer]` → `+Ac ...; isomer`
- `[isomer]` → `isomer`

---

## CLI 模式 (高级/脚本)

`peak_analyze.exe` 单文件, 三子命令:

```bash
# 推荐: 项目目录模式, 智能判断
peak_analyze run ./projects/2026-W01

# 显式指定
peak_analyze run ./projects/2026-W01 --draft      # 只跑 draft
peak_analyze run ./projects/2026-W01 --finalize   # 只跑 finalize
peak_analyze run ./projects/2026-W01 --all        # 都跑

# 旧 CLI (兼容, 不需要 project.ini)
peak_analyze draft --in peaks.csv --out peaks_draft.xlsx --sequence "AWLG"
peak_analyze finalize --in peaks_draft.xlsx --out peaks_final.xlsx --md peaks_final.md --sequence "AWLG"
```

智能判断规则:
- `peaks.xlsx`/`peaks.csv` mtime > `peaks_draft.xlsx` mtime → 跑 draft, 然后强制跑 finalize
- `peaks_draft.xlsx` mtime > `peaks_final.xlsx` mtime → 跑 finalize
- 否则 → "已是最新", 啥也不做

---

## 完整示例 (一周的节奏)

```bash
# 周一: 新建项目文件夹
mkdir ./projects/2026-W01
# 复制 TOF-Parse.exe / TOF-Report.exe / 编辑 project.ini

# 每天跑样品 A:
# 1. 打开 peaks.xlsx, 填 A 的 MS 信号, 保存
# 2. 双击 TOF-Parse.exe
# 3. 打开 peaks_draft.xlsx, 勾确认, 保存
# 4. 双击 TOF-Report.exe
# 5. 复制 peaks_final.md 里的内容, 贴进今天的记录

# 每天跑样品 B, C, ...
# peaks.xlsx / draft.xlsx 每次覆盖 (只保留最新的)

# 周五汇总:
# 把 5 天的 peaks_final.md 拼起来 = 周报
```

---

## 常见问题

**Q: peaks.xlsx 第一次用, 跑 TOF-Parse.exe 自动创建空模板, 但格式跟我预期不一样?**
A: 默认模板有: 冻结首行, charge 正整数验证, 数字列十进制验证, F 列说明. 如果要完全空模板, 第一次跑之前在 `TOF-Parse.py` 里改 `_create_peaks_template`.

**Q: peaks_draft.xlsx 没有候选怎么办?**
A: 检查 `project.ini` 里 `tolerance_da` 是否太严 (默认 0.05 Da). 也可能是 `sequence` 模式过滤掉了不匹配残基的修饰 — 改用 `theoretical_mass` 看完整候选池.

**Q: Unimod 没生效?**
A: 检查 `use_unimod = true` (改完保存 project.ini). .exe 已经内置 unimod.db (532 KB), 不用单独建. 第一次跑会显示 `Unimod: 启用 (unimod.db, 532 KB)`.

**Q: 主产物 RRT 偏离 1.000 怎么办?**
A: `project.ini` 改 `main_rrt = 0.997` (你的值). 程序会 round 到 3 位小数后比较.

**Q: 一键 run 的智能判断会不会漏跑?**
A: 不会. 规则: peaks.xlsx 比 draft 新 → 重跑; draft 比 final 新 → 重跑 final. 加 `--all` 强制都跑.

**Q: peaks.csv 还能用吗?**
A: 完全兼容. `peaks.xlsx` 优先, 没有就回落到 `peaks.csv`. 旧 CLI 也能直接用.

**Q: Unimod 模式 `import unimod.db` 报错, 怎么办?**
A: 你没建 db. 跑 `python scripts\build_unimod_db.py` (需要联网, 首次 ~30s). 生成 `data\unimod.db` 后放到项目目录同级的 `data\` 文件夹.

