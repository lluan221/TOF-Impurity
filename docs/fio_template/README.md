# FIO 反向解析项目模板

> v9.0 新功能。每个 FIO 样品 = 一个独立目录（复制本目录 → 改名，如 `S05`）。
> GUI 第 4 个页签「FIO 反向比对」或 `python -m tof.reverse <目录>` 可直接跑。

## 文件

| 文件 | 说明 |
|---|---|
| `project.ini` | 完整序列 + FIO cycle + 参数 |
| `peaks.csv` | 信号表（4 列，与 `peak_analyze` 完全一致） |
| `peaks_example.csv` | 用示例序列算出的理论峰，可删 |

---

## 运行

```bash
# 源码模式, 在项目根目录下:
PYTHONPATH=src python -m tof.reverse <项目目录>
# → <项目目录>/reverse_results.csv
```

GUI: 打开程序 → 第 4 个页签「FIO 反向比对」→「载入项目...」选本目录 → 自动比对。
没有项目目录时点「生成项目模板...」选一个新文件夹；想先看效果点「载入示例」。

---

## 1. `project.ini`

| 字段 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `sample` | 否 | 目录名 | 输出里的样品名 |
| `sequence` | 是 | — | 完整母肽，N→C，可带保护基和二肽块 |
| `fio_cycle` | 是 | — | 从 C 端数，1 = C 端残基 |
| `capped_cycles` | 否 | `none` | 做乙酸酐封端的 cycle，如 `2,4`；`all` = 全部 |
| `tolerance_da` | 否 | `0.02` | 绝对容差 |
| `charge_mode` | 否 | `hint_then_all` | 电荷策略 |
| `adducts` | 否 | `H,Na,K` | 加合物 |
| `peak_basis` | 否 | `apex` | 峰位基准：`apex` = 包络顶点，`mono` = 单同位素 |
| `isotope_window` | 否 | `1` | `apex` 模式下同时匹配顶点两侧几个最强同位素峰 |
| `max_deletions` | 否 | `4` | 主链缺失上限 |
| `endo_max` | 否 | `2` | 相邻重复插入的位置数上限 |
| `dkp` | 否 | `true` | 是否生成 DKP |
| `truncation_forms` | 否 | `fmoc,free,ac` | 截短形式 |

---

## 2. `peaks.csv`

前 4 列与 `projects/_template/peaks.csv` 一致，后 2 列可选：

```csv
rrt,uv_pct,mz,charge,intensity,rt
1.000,100.0,769.3993,1,1250000,5.32
0.850,12.4,682.3673,1,155000,5.10
```

- `rrt` / `uv_pct` / `intensity` / `rt`：可留空，只做排序和显示，不参与匹配。
- `charge`：**只是提示，允许错**。默认先按它算，算不到再放开全部电荷，并在结果里标 `charge_flag=opened`。
- 主产物建议 RRT 填 `1.000`。

---

## 3. 序列语法

```text
H-Ala-[Gly-Ser]-Lys(Boc)-Thr(tBu)-Arg(Pbf)-Gly-NH2
```

- **N→C** 顺序。
- 保护基写在括号里：`Ser(tBu)`、`Lys(Boc)`、`Arg(Pbf)`、`Cys(Trt)`。
  不写时按 Fmoc-SPPS 惯例自动套（Lys→Boc、Ser/Thr→tBu、Arg→Pbf…）。
- 二肽片段用方括号：`[Gly-Ser]`。块缺失会排在高可能性，块内单残基缺失仍保留但排低。
- 端基：`H-` / `...-OH` / `...-NH2`；也支持 `Ac-`、`Boc-`、`Z-`。
- **FIO 的 N 端固定按 Fmoc 处理**（取样在偶联后、脱保护前），
  所以全序列末尾的 `Ac-` 只影响最终产物，不影响 FIO 中间体。
- `fio_cycle` 按**主链偶联 cycle** 计；侧链预装（AEEA/gGlu/C20）算在锚点 cycle 里。

---

## 4. 每个 FIO 样品会生成什么

以 `fio_cycle = 5` 为例（主链 = C 端 5 个残基）：

| 类别 | 质量基准 | 带 Fmoc |
|---|---|---|
| 主峰 | `mass_fmoc(5)` | 是 |
| Fmoc 截短（脱保护不完全） | `mass_fmoc(j)`，j<5 | 是 |
| 游离胺截短（偶联失败未封端） | `mass_bare(j)` | 否 |
| Ac 封端截短（`capped_cycles` 里的 j） | `mass_bare(j)+42.01057` | 否 |
| 缺失肽 | 主峰 − 1~4 个残基（含二肽块） | 是 |
| endo 插入肽 | 主峰 + 同一残基再出现一次（最多 2 个不同位置） | 是 |
| DKP | 相邻二肽残基质量之和 | 否 |
| 侧链残留 | 任一骨架 + 一个保护基片段 | 跟随骨架 |

侧链规则（数据驱动，默认展开）：

| 位点 | 生成 |
|---|---|
| Ser / Thr / Tyr / Hyp | +56（tBu 残留） |
| 任意 Boc 注释位点 | +44（CO2 氨基甲酸酯）和 +56（tBu） |
| Arg / Cit（有 Pbf） | +252（Pbf 残留）和 +80（SO3 磺化片段） |
| 其他保护基 | 对应 token 质量（ivDde/Dde/Trt/OtBu…） |

**去重规则**：质量相同且结构相同的条目合并。例如
`-Ser`（缺失 N 端 Ser）与第 4 cycle 的 Fmoc 截短是同一个分子，
输出为一条，备注两种成因。

---

## 5. 匹配与标记

1. 先按 `peaks.csv` 的 `charge` 匹配；无结果再放开全部 z，标 `charge_flag=opened`。
2. 默认容差 0.02 Da；结果同时给 `error_ppm`。
3. **按包络顶点匹配**：每个理论物种先用元素组成算同位素分布，取顶点 `apex_shift`，
   再匹配顶点和两侧 `isotope_window` 个最强同位素峰；输出 `isotope_rank`
   （0 = 顶点，1/2 = 邻峰）。
4. 默认打开 Na/K 加合物，在 `adduct` 列标记。
5. 每峰默认显示前 3 条候选，其余折叠；未解释峰单独列出。
6. 排序：isotope_rank 小 → 缺陷少 → 质量误差小 → 位点匹配 → priority 高。

> 为什么不能固定 M+1/M+2：顶点取决于碳数。7 肽顶点 = M，20 肽 ≈ M+1，
> 40 肽 ≈ M+2；而且大肽顶点很平（20 肽 M、M+1、M+2 只差几个百分点），
> 所以必须按每个物种的实际组成算，并留一个邻峰窗口。

---

## 6. 输出列（计划）

```text
sample, fio_cycle, rrt, uv_pct, intensity, rt, mz_obs, z,
mz_calc, mz_mono, error_da, error_ppm, form, adduct,
apex_shift, isotope_rank, structure, kind, delta_vs_parent,
n_defects, site, plausibility, charge_flag, note
```

---

## 7. 批量

一个 FIO 样品一个目录。批量 = 多个目录一起跑：

```text
projects/
  2026-11-25-batch/
    S03/  (project.ini + peaks.csv)
    S05/
    S08/
```

---

## 8. 示例数据说明

`peaks_example.csv` 用上面的 7 肽序列按理论值算的，不是真实谱图：

| m/z | z | 对应 |
|---:|---:|---|
| 769.3993 | 1 | 主峰（Fmoc-cycle5） |
| 682.3673 | 1 | −Ser（= 第 4 cycle Fmoc 截短） |
| 825.4619 | 1 | +56（tBu 残留） |
| 849.3561 | 1 | +80（SO3） |
| 385.2033 | 2 | 主峰 2+ |
| 216.1343 | 1 | DKP(Ser-Lys) |
| 791.3812 | 1 | 主峰 +Na |
| 807.3552 | 1 | 主峰 +K |
| 770.4026 | 1 | 主峰 M+1 |
