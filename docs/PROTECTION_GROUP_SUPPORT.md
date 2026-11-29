# TOF-Impurity 保护基支持说明

本文档覆盖主链末端 + 侧链保护基的完整支持：设计、词表、语法、质量计算、序列过滤、扩展方式。

> 本次增强覆盖了 SPPS（固相多肽合成）中最常用的 16 个侧链保护基 + 4 个主链末端保护基，把它们从"无支持"提升到"可解析 + 可过滤 + 可识别为修饰候选"。

> **v5.4 更新 (2026-10-24)**: 数据层已从 `data/modifications.json` 迁到 `data/modifications.csv`；
> **侧链保护基 ↔ 残基的对应关系 (applies_to) 现在是 CSV 里的真源**，
> SPPS 页「保护基」下拉的候选直接由它生成 —— 改 CSV → 重启 → 生效, **不需要重打包**。
> 见本文第 7.1 节「新增侧链保护基」与文末「v5.4 附: 保护基 ↔ 残基对照表」。
>
> **v6.0 更新 (2026-10-31)**: 新增 0 质量哨兵 token **`Free`**, 表示"该残基显式不加侧链保护基"
> (如 `Lys(Free)`). SPPS 页把保护基下拉清空 / 选 `Free` 时写回文本的就是它, 这样自动保护基
> 重算时不再把 Boc 之类加回来. `Free` **不是保护基**, 不在 `_SIDE_CHAIN_PROT_GROUPS` / 下拉候选表 /
> CSV 的 `side_chain_prot` 行里, 只参与语法占位 (质量 0). 手写 `Lys(Free)` 同样有效.
>
> **v6.2 更新 (2026-11-12)**: 全部保护基质量改为**分子式推算的 5 位小数** (与氨基酸残基同精度),
> 修正 9 个错值 (Pmc / Mtt / Mmt / Mob / Boc / Pbf / Tos / Fmoc / StBu, 详见第 6 节),
> 并新增 17 个常用保护基, 侧链 token 共 **37 项**. 质量约定统一为
> **净保护质量 = 取代基分子式 − 被替换的 H**.
>
> **v7.0 更新 (2026-11-18)**: `side_chain_prot.applies_to` 成为**唯一真源**.
> 加载后统一覆盖 `X residue` (正向残留) 和 `X 丢失` (负质量) 的 applies_to;
> 缺失的正向条目 (OMe / OEt / OBzl / OtBu) 自动补齐; Z 沿用历史名 `Z (Cbz) residue`
> (129 → 133).
> 杂质解析现在按**序列实际保护态**过滤: 无保护基序列不出任何「X 丢失」,
> `Lys(ivDde)` 只出 ivDde 相关候选, `Cys(Trt)` 不会再冒出 Acm/StBu 丢失.
> 无序列 (只输入分子量) 时保持原来的盲搜行为.

---

## 1. 背景与动机

之前的问题：

- **侧链保护基不可解析**：输入 `H-Lys(Boc)-OH` 报 `ValueError: 无法识别的残基: 'Boc'`
- **主链末端保护基词汇窄**：仅有 `Ac- / Boc- / Fmoc- / H-`（N-端）和 `-OH / -NH2 / -OMe / -OEt / -NHCH3`（C-端）
- **保护基残留过滤不精确**：所有保护基都标 `applies_to=[]`，序列上下文无法过滤无关候选

解决：

- 把保护基**当作附加质量**，不参与残基脱水/成键规则
- 在数据层加入完整 Fmoc-SPPS 保护基词表 + 主链末端扩展
- `applies_to` 真实化为"该保护基可挂载的残基列表"，序列过滤生效

---

## 2. 词表（37 项侧链 + 主链末端）

质量约定: **净质量 = 取代基分子式 − 被替换的 H** (例如 Trt 取代基 C19H15 → 净 C19H14 = 242.10962)。
原子量用 `src/tof/constants.py` 的 `ATOMIC` (单同位素)。

### 2.1 主链末端（前缀/后缀）

| 位置 | Token | 描述 | 质量 (Da) |
|---|---|---|---|
| N-端 | `Ac-` | 乙酰化 | +42.01057 |
| N-端 | `Boc-` | Boc 保护 | +100.05246 |
| N-端 | `Fmoc-` | Fmoc 保护 | +222.06812 |
| N-端 | `Z-` | Cbz (苄氧羰基) | +134.03680 |
| N-端 | `Alloc-` | 烯丙基氧羰基 | +84.02114 |
| N-端 | `NH2-` / `H2N-` | 自由氨基 (同 `H-`) | 0.00000 |
| C-端 | `-OH` | 自由羧酸 | 0.00000 |
| C-端 | `-NH2` | 酰胺 | −0.98401 |
| C-端 | `-OMe` | 甲酯 | +14.01566 |
| C-端 | `-OEt` | 乙酯 | +28.03132 |
| C-端 | `-NHCH3` | N-甲胺 | +13.03165 |
| C-端 | `-OBzl` | 苄酯 | +90.04698 |
| C-端 | `-OtBu` | 叔丁酯 | +56.06264 |

### 2.2 侧链保护基 (37 项)

| Token | 典型挂载位 | 质量 (Da) | 备注 |
|---|---|---|---|
| Boc | Lys, His, Trp, Cys, Ser, Thr, Tyr, Asp, Glu | +100.05246 | |
| Fmoc | (N 端用; 侧链可手写) | +222.06812 | |
| tBu | Ser, Thr, Tyr, Asp, Glu, Cys | +56.06264 | 羟基醚 |
| Trt | Cys, His, Asn, Gln, Trp | +242.10962 | |
| Pbf | Arg | +252.08208 | |
| Pmc | Arg | +266.09774 | |
| Tos | Arg, His, Trp | +154.00887 | |
| Dde | Lys, Orn, Dab, Dap, Hyl | +164.08378 | |
| ivDde | 同上 | +206.13076 | |
| Alloc | 同上 | +84.02114 | |
| Mmt | Cys, Lys, His, Ser, Thr, Tyr | +272.12019 | |
| Mtt | Cys, Lys, His, Ser, Thr, Tyr | +256.12528 | |
| StBu | Cys, Pen, Sec | +88.03471 | S-叔丁硫基 |
| Acm | Cys, Pen, Sec | +71.03713 | |
| Mob | Cys, Pen, Sec | +120.05755 | |
| Z | Lys, Orn, Dab, Dap, Hyl, His, Cys | +134.03680 | |
| OMe | Asp, Glu, Aad, gGlu, AEEA | +14.01566 | 羧基甲酯 |
| OEt | 同上 | +28.03132 | 羧基乙酯 |
| OBzl | 同上 | +90.04698 | 羧基苄酯 |
| OtBu | 同上 | +56.06264 | 羧基叔丁酯 |
| **OMpe** | 同上 | **+84.09396** | 3-甲基-3-戊基 (叔丁基的两个甲基换乙基, 即 "Mpe") |
| **OEpe** | 同上 | **+98.10962** | 3-乙基-3-戊基 |
| **OAll** | 同上 | **+40.03132** | 烯丙酯 |
| **ODmab** | 同上 | **+311.18864** | Dmab 酯 (ivDde 型光/肼敏感) |
| **O1Ad** | 同上 | **+134.10962** | 1-金刚烷酯 |
| **Mtr** | Arg, Cit | **+212.05076** | 4-甲氧基-2,3,6-三甲基苯磺酰基 |
| **Mts** | Arg, Cit, His, Trp | **+182.04019** | 均三甲苯磺酰基 |
| **Dnp** | His, Lys, Tyr, Cys, Pen | **+166.00144** | 2,4-二硝基苯基 |
| **Bzl** | Ser, Thr, Tyr, Asp, Glu, Cys, Pen | **+90.04698** | 苄基 (与 OBzl 同质量, 但用于醚/酯) |
| **ClTrt** | Cys, Pen, His | **+276.07064** | 2-氯三苯甲基 (token 无连字符) |
| **Xan** | Cys, Pen, His, Asn, Gln | **+180.05755** | 9-呫吨基 |
| **Dmb** | Asn, Gln, His | **+150.06812** | 2,4-二甲氧基苄基 |
| **Tmob** | Asn, Gln, His | **+180.07869** | 2,4,6-三甲氧基苄基 |
| **Mbh** | Asn, Gln | **+226.09944** | 4,4'-二甲氧基二苯甲基 |
| **Npys** | Cys, Pen | **+153.98369** | 3-硝基-2-吡啶亚磺酰基 |
| **2BrZ** | Tyr | **+211.94731** | 2-溴苄氧羰基 (token 无连字符) |
| **ClZ** | Tyr | **+167.99782** | 2-氯苄氧羰基 |

> **token 不能含 `-`**: 括号内的 `-` 是多项分隔符, 保护基与侧链残基、多个保护基都靠它拆分.
> 因此 2-氯三苯甲基写作 `ClTrt` (不是 `2-Cl-Trt`), 2-溴苄氧羰基写作 `2BrZ` (不是 `2-BrZ`).
>
> **v6.1**: 每个 `side_chain_prot` 条目会**自动派生**一个负质量的「X 丢失」
> 修饰 (类别 `保护基丢失`, 例如 `Fmoc 丢失 = -222.06812`、`ivDde 丢失 = -206.13076`),
> 由 `src/tof/modifications.py` 的 `_install_protection_loss_entries()` 生成.
> **不需要在 `data/modifications.csv` 里手写这些行** — 加/改保护基只改 `side_chain_prot`.
> 序列文本里实际挂着的保护基会随被丢残基一起计入候选, 例如
> `Fmoc-Lys(ivDde)-…` 丢失首残基 → `-Lys -Fmoc -ivDde`（组合展示统一用符号: `-X` = 丢失 X）.

### 2.3 修饰候选的 `applies_to` 字段

v7.0 起，正向 `X residue` 候选由 `side_chain_prot` 行**自动派生**（质量相同）；
`applies_to` 就是该行的侧链适用残基列表，也是序列过滤的唯一依据：

| 修饰候选 | applies_to |
|---|---|
| Boc residue | Lys, Orn, Dab, Dap, Hyl, His, Trp, Pyl, AEEA |
| Fmoc residue | (空) — N 端保护基; 杂质解析里只在 N 端自由时出现 |
| tBu residue | Ser, Thr, Tyr, Hyp |
| Trt residue | Cys, Pen, Sec, His, Trp, Asn, Gln |
| Pbf residue | Arg, Cit |
| Pmc residue | Arg, Cit, Trp |
| Tos residue | His, Trp, Arg, Cit, Pyl |
| Dde / ivDde / Alloc residue | Lys, Orn, Dab, Dap, Hyl |
| Mmt residue | Lys, Orn, Dab, Dap, Hyl, His, Trp, Ser, Thr, Tyr |
| Mtt residue | Lys, Orn, Dab, Dap, Hyl |
| StBu / Acm / Mob residue | Cys, Pen, Sec |
| Z (Cbz) residue | Lys, Orn, Dab, Dap, Hyl, His |
| OMe / OEt / OBzl / OtBu / OMpe / OEpe / OAll / ODmab / O1Ad residue | Asp, Glu, Aad, gGlu, AEEA |
| Mtr residue | Arg, Cit |
| Mts residue | Arg, Cit, His, Trp |
| Dnp residue | His, Lys, Tyr, Cys, Pen |
| Bzl residue | Ser, Thr, Tyr, Asp, Glu, Cys, Pen |
| ClTrt residue | Cys, Pen, His |
| Xan residue | Cys, Pen, His, Asn, Gln |
| Dmb / Tmob residue | Asn, Gln, His |
| Mbh residue | Asn, Gln |
| Npys residue | Cys, Pen |
| 2BrZ / ClZ residue | Tyr |
| Ac (Acetylation) / Formylation | (空) — 非特异 |

(完整清单以 CSV 的 `side_chain_prot.applies_to` 列为准, 本节只是派生结果的摘要。)

序列过滤规则（`_modification_allowed`）：

- `applies_to` 为空 → 总是出现（如盐加合物、Ac）
- `applies_to` 非空且序列 AA 集合至少有一个交集 → 出现
- `applies_to` 非空且序列 AA 集合无交集 → 排除

---

## 3. 语法

### 3.1 主链末端（已存在的语法，词表扩大）

```
[前缀] - 残基1 - 残基2 - ... - 残基N [后缀]
```

完整例子：

```
H-Ala-Trp-Leu-Gly-OH           # 自由氨基 + 自由羧酸
Ac-Ala-Trp-Leu-Gly-OH          # N-乙酰化
Boc-Ala-Trp-Leu-Gly-NH2        # N-Boc + C-酰胺
Fmoc-Ala-Trp-Leu-Gly-OtBu      # N-Fmoc + C-叔丁酯
Z-Ala-Trp-Leu-Gly-OH           # N-Cbz
Alloc-Ala-Trp-Leu-Gly-OH       # N-Alloc
```

**注意**：`parse_complex_sequence` 仅识别 3-letter 残基（用 `-` 分隔），不支持 1-letter 拼接。主程序入口的 `_input_seq_or_mass` 会自动尝试 1-letter 解析，但调用 `parse_complex_sequence` 直接时必须用 3-letter。

### 3.2 侧链保护基（括号内，`-` 分隔）

```
H-Lys(Boc)-OH                    # 单个保护基
H-Cys(Trt-StBu)-OH              # 多个保护基
H-Lys(AEEA-Boc)-OH              # 残基 + 保护基混合
H-Gly-Aib-Lys(Boc)-Asp-NH2      # 长链中段挂保护基
```

括号内 token 分流规则：

| Token 类型 | 例 | 处理 |
|---|---|---|
| 在 `_SIDE_CHAIN_PROT_GROUPS` 中 | `Boc`, `tBu` | 视为"附加质量"，直接加到 total_mass |
| `FREE_SIDE_CHAIN` (`Free`) | `Free` | 显式无保护基占位，质量 0；SPPS 页自动保护基不再覆盖 |
| 在 `_get_full_aa_dict()` 中 | `AEEA`, `gGlu`, `C20` | 视为"侧链残基"，参与残基求和 |
| 都不在 | `FooBar` | 报错 |

**关键设计**：保护基**不是一个残基**——它只有一个反应端（氨基/羧基/羟基），不形成肽键。所以不能直接塞进 `_PEPTIDE_VOCAB`，否则质量算错。

---

## 4. 质量计算

### 4.1 公式

```
total = (main_residue_sum
         + side_residue_sum       # 侧链残基 (AEEA 等)
         + side_protection_sum    # 侧链保护基 (Boc 等) — 本轮新增
         + WATER_MASS             # 主链两端游离 H2O
         + n_term_correction
         + c_term_correction)
```

### 4.2 关键示例

| 输入 | 计算 | 总质量 (Da) |
|---|---|---|
| `H-Lys(Boc)-OH` | Lys 128.0950 + Boc 100.05246 + H2O 18.0106 + 0 + 0 | **246.1581** |
| `H-Tyr(tBu)-OH` | Tyr 163.0633 + tBu 56.06264 + H2O 18.0106 + 0 + 0 | **237.1366** |
| `H-Cys(Trt-StBu)-OH` | Cys 103.0091 + Trt 242.10962 + StBu 88.03471 + H2O 18.0106 | **451.1641** |
| `H-Lys(AEEA-Boc)-OH` | Lys 128.0950 + AEEA 145.0739 + Boc 100.05246 + H2O 18.0106 | **391.2320** |
| `Z-Ala-Trp-Leu-Gly-OtBu` | 残基和 427.2130 + H2O 18.0106 + Z 134.0368 + OtBu 56.06264 | **635.3321** |
| `Fmoc-Glu(ODmab)-OH` | 与厂商分子式 C40H44N2O8 一致 | **680.3099** |

### 4.3 保护基与 N-端前缀的质量一致性

保护基在侧链和 N-端的质量值**完全相同**——比如 `Boc-` 前缀和 `Lys(Boc)` 都加 +100.05246 Da。这是化学上正确的：

- 保护基团 (Boc = C5H9O2) 替换母体上的一个 H 时，质量变化 = `Boc 团质量 − H` = C5H8O2 = 100.05246 Da
- 该数值与"残基求和 + 1 H2O"约定下的 N-term `Boc-` 修正一致
- 每项都可用同一公式复核: 查取代基分子式 → 减 1 个 H → 用 `ATOMIC` 求和

---

## 5. 解析器实现细节

### 5.1 文件 / 函数

| 文件 | 函数 / 数据 |
|---|---|
| `data/modifications.csv` | 保护基残留修饰、N 端前缀、C 端后缀、`side_chain_prot` 行 (37 项, 含 `applies_to`) |
| `src/tof/modifications.py` | `N_TERM_PREFIXES`、`C_TERM_SUFFIXES`、`_SIDE_CHAIN_PROT_GROUPS`、`FREE_SIDE_CHAIN` |
| `src/tof/parse.py` | `parse_complex_sequence`、`ComplexSequence.side_protection` |
| `src/tof/spps.py` | `_resolve_protections` (显式优先 / `Free` 哨兵 / 占用跳过)、`format_sequence` |
| `tests/test_protection_groups.py` | 31 个测试 |

### 5.2 `ComplexSequence` 字段扩展

```python
@dataclass
class ComplexSequence:
    n_term: str
    c_term: str
    main_chain: List[str]
    side_chains: Dict[int, List[str]]                  # 侧链残基
    side_protection: Dict[int, List[Tuple[str, float]]]  # 侧链保护基 (本轮新增)
    n_term_correction: float
    c_term_correction: float
    total_mass: float
```

`side_protection` 是 `{main_chain_index: [(token, mass), ...]}`，与 `side_chains` 平行。例如 `H-Cys(Trt-StBu)-OH` 解析后：

```python
side_chains = {}                                  # 无残基
side_protection = {0: [("Trt", 242.10962), ("StBu", 88.03471)]}
```

### 5.3 `print_parse_details` 输出

```
  N-端:        自由氨基 (H-) (修正 +0.0000 Da)
  C-端:        自由羧酸 (-OH) (修正 +0.0000 Da)
  主链残基数:  1
  主链序列:    Cys
  侧链:        (无)
  侧链保护基:
    位置 1 (Cys): Trt(+242.10962), StBu(+88.03471)
  总分子量:    451.1641 Da
```

---

## 6. 变更记录

### v6.2 (2026-11-12): 保护基质量按分子式重算 + 新增 17 项

| 变更 | 说明 |
|---|---|
| 精度 | 全部保护基/端基质量保留 **5 位小数** (与氨基酸残基一致) |
| 修正 (错值) | Pmc 194.1055→**266.09774**; Mtt 213.1154→**256.12528**; Mmt 246.1049→**272.12019**; Mob 108.0211→**120.05755**; Boc 100.0399→**100.05246**; Pbf 252.0916→**252.08208**; Tos 154.0191→**154.00887**; Fmoc 222.0678→**222.06812**; StBu 88.0354→**88.03471** |
| 修正 (端基) | `-NHCH3` 14.0157→**13.03165** (N-甲胺净质量); Alloc 端基 56.0262→**84.02114** |
| 新增侧链 (17) | OMpe, OEpe, OAll, ODmab, O1Ad, Mtr, Mts, Dnp, Bzl, ClTrt, Xan, Dmb, Tmob, Mbh, Npys, 2BrZ, ClZ |
| 数据同步 | `data/modifications.csv` 与 `src/tof/modifications.py` 内联回退同步; 每条都带 `composition`, 由 `data.py` 同位素自检复核 (`[isotope]` 警告 = 0) |

### v6.0 (2026-10-31): 显式无保护 + 序列搬移修复

| 文件 | 变更 |
|---|---|
| `src/tof/modifications.py` | 新增 `FREE_SIDE_CHAIN = "Free"` 哨兵 (0 Da, 不进保护基表) |
| `src/tof/parse.py` | 括号 token 分流识别 `Free` → `side_protection[i] = [("Free", 0.0)]` |
| `src/tof/spps.py` | `_resolve_protections` 把显式 `Free` 当"已写保护态" → 不自动套保护基; `format_sequence` 支持 `prefix` / `start` / `prot_map` (搬序列保留侧链只剥保护基) |
| `src/tof/gui.py` | 保护基下拉清空/选 `Free` 写回文本; 编辑前按当前文本重算 + 残基身份校验; 侧链已占用不给候选 |
| `tests/test_v6_0_features.py` | 12 个回归测试 |

### v3.0 → v3.0 + 保护基（本次）

| 文件 | 变更 |
|---|---|
| `data/modifications.json` | `保护基残留` 由 10 项扩到 18 项（新增 Pmc, Tos, Mmt, Mtt, StBu, Acm, Mob, Z）；所有项 `applies_to` 完整化；新增 `n_term_prefixes.Z- / Alloc-`、新增 `c_term_suffixes.-OBzl / -OtBu`、新增 `side_chain_prot_groups` 段 (16 项) |
| `TOF-Impurity-v3.0.py` | `N_TERM_PREFIXES`、`C_TERM_SUFFIXES` 内联默认值同步扩展；新增 `_SIDE_CHAIN_PROT_GROUPS` 全局；`_init_data_layer` 加载 `side_chain_prot_groups`；`ComplexSequence` 加 `side_protection` 字段；`parse_complex_sequence` 括号内 token 分流（保护基 vs 残基）；`print_parse_details` 输出 `side_protection` |
| `tests/test_protection_groups.py` | 新建，25 个测试 |
| `tests/test_dict_parity.py` | 更新 `test_json_data_shape` 期望：30 → 38 项 |
| `tests/test_sequence_filtering.py` | 更新 `test_modification_keeps_non_specific`（Fmoc 不再非特异）+ 新增 `test_modification_excludes_fmoc_without_lys` / `test_modification_keeps_fmoc_with_lys` |

### 测试覆盖

| 套件 | 数量 | 状态 |
|---|---|---|
| `test_dict_parity` | 7 | ✓ |
| `test_unimod_loader` | 6 | ✓ |
| `test_combo_modes` | 11 | ✓ |
| `test_sequence_filtering` | 24 | ✓ |
| `test_protection_groups` | **25** | ✓ |
| **合计** | **73** | ✓ |

---

## 7. 扩展指南

### 7.1 新增侧链保护基 (v5.4 起: 只改 CSV, 不需重打包)

**唯一真源 = `data/modifications.csv` 的 `side_chain_prot` 行**, 9 列:

```
section,category,name,token,description,mass,unimod_id,applies_to,composition
```

加一行即可 (例: 苄基醚 OBzl 作为**羟基**保护):

```csv
side_chain_prot,,,OBzl,侧链苄酯 (-COOBzl),90.04698,,Asp;Glu;Aad;gGlu;AEEA,C:7;H:6
```

| 列 | 填什么 |
|---|---|
| `section` | 固定 `side_chain_prot` |
| `token` | 保护基 token (序列里写 `Lys(Boc)` 的那个 Boc) |
| `description` | 描述 (随便写, 给自己看)。**含英文逗号时必须用双引号包住整格**, 否则列会错位、整份 CSV 加载失败 |
| `mass` | 附加质量 (Da), 正数 = 加质量。用 **`取代基分子式 − 1 个 H`** 按 `ATOMIC` 算, 保留 5 位小数 |
| `applies_to` | **它能保护哪些残基** (分号分隔) —— SPPS 页「保护基」下拉的候选就由这一列生成 |
| `composition` | 净质量对应的分子式 (`C:8;H:8;O:1`)。用于启动时的同位素自检, 填错会打印 `[isotope]` 警告; 留空则跳过检查 |

> **v7.0 起不需要再手写 `category,保护基残留,Xxx residue,...`**. 运行时由
> `side_chain_prot` 自动派生正向「X residue」候选 (质量同 token, applies_to 同本行),
> 以及负质量「X 丢失」条目. 只加 `side_chain_prot` 一行即可.

改完 **保存 → 重启程序** 即生效 (onedir 用户改 `_internal/data/modifications.csv`):

- 该 token 变成已知保护基 → 序列里可以直接写 `Lys(新token)`, 质量自动算对
- 它会出现在**列在 applies_to 里的那些残基**的下拉候选里
- 残基侧链没有反应性官能团 (Phe/Leu/Ile/Val/Met/Ala/Gly/Pro ...) 不在任何 token 的
  applies_to 里 → **不弹下拉**, 这是对的 (没东西可保护)

SPPS 页下拉框里也可以**手输**自定义 token, 但 token 必须在保护基表里 (即 CSV 有这一行),
否则弹「未知保护基」并列出全部可用 token. 下拉里另有 `Free` (见文首 v6.0 说明):
选它或清空输入 = 该残基不加保护基, 文本写回 `Lys(Free)`, 自动保护基不会覆盖.

> 想改某残基的**默认**保护基 (SPPS 页自动套的那个, 如 Lys→Boc)? 改
> `src/tof/spps.py` 的 `DEFAULT_SIDE_PROTECTION` (代码, 需重打包).
> 想改**候选列表**? 改 CSV 的 applies_to 列 (不需重打包).

**旧版 (v3.0, JSON 时代) 写法 — 已不适用**: 当时要同时改 `data/modifications.json`
和 `TOF-Impurity-v3.0.py` 的内联回退; 现在只改 CSV 一行.

### 7.2 新增主链末端

真源 = `data/modifications.csv` 的 `n_term_prefix` / `c_term_suffix` 行:

```csv
n_term_prefix,保护基残留,N-新保护,新-,-描述,50.00000,,,C:2;H:3;N:1
c_term_suffix,保护基残留,C-新酯,-OXxx,-描述,50.00000,,,C:2;H:3;O:1
```

列含义同 7.1: `token` 是写进序列的那个 (N 端带尾 `-`, C 端带首 `-`), `mass` 是端基净质量
(`取代基 − H`). 改完重启生效. 内联回退 `src/tof/modifications.py` 的
`N_TERM_PREFIXES` / `C_TERM_SUFFIXES` 也应同步 (仅 CSV 丢失时才用到)。

### 7.3 新增非标氨基酸

仅修改 `data/amino_acids.csv` (5 列: `code_3, code_1, name, mass_mono, composition`)：

```csv
Xaa,,名称,100.00000,C:4;H:6;N:1;O:1
```

代码无需改动。`Xaa` 自动加入 `_PEPTIDE_VOCAB`，可在主链和侧链识别。详见
`docs/ADD_NEW_AA.md`。

### 7.4 新增一般修饰

在 `data/modifications.csv` 的 `category` 段加一行:

```csv
category,<类别名>,<修饰名>,,<描述>,<mass>,,<applies_to>,<composition>
```

代码无需改动. 改完重启生效.

### 7.5 约束

1. **大小写**：`_parse_residue_token` 大小写不敏感，存储用大写。CSV 里写 `Boc`。
2. **冲突避免**：保护基 token 不能与 AA 同名（`_parse_residue_token` 优先 AA 词表）；token 里不能含 `-`。
3. **mass 方向**：正数 = 添加质量（如 Boc +100）；负数 = 减少质量（如 Dehydration −18）。
4. **质量对齐**：v7.0 起正向 `X residue` / 负质量 `X 丢失` 都由 `side_chain_prot` 的 mass 自动派生，不再手写同名条目，因此不会出现"解析 vs 候选"质量错位。
5. **applies_to 完整性**：多对多关系要列全——比如 `Boc residue` 不只挂 Lys，也挂 His/Trp/Cys 等。
6. **composition 对齐**：净质量与 composition 必须自洽（否则启动打印 `[isotope]` 警告）；这是防止手抄错值的最后一道闸。

---

## 8. 已知限制

1. **`parse_complex_sequence` 不支持 1-letter 拼接**：输入 `H-AWLG(Boc)-OH` 会失败；必须用 `H-Ala-Trp-Leu-Gly(Boc)-OH` 形式。主程序入口 `_input_seq_or_mass` 会自动尝试 1-letter，但直接调用 `parse_complex_sequence` 不会。
2. **`_SIDE_CHAIN_PROT_GROUPS` 与 AA 词表的优先级**：token 同时出现在两个表里时，AA 词表优先（但实际设计上不应冲突）。
3. **保护基质量值来源**：v6.2 起全部按分子式 + `ATOMIC` 推算 (`取代基 − H`)，并有 composition 自检；个别罕见基团的"取代基"定义若有争议，以厂商保护氨基酸的分子式为最终仲裁 (例: Fmoc-Cys(Npys)-OH = C23H19N3O6S2 → Npys 净 153.98369)。
4. **修饰候选与侧链语法同名**：如 `Boc residue` 是修饰候选，`Boc` 是侧链 token——两者名字相近但独立，**不要混淆**。

---

## 9. 未来可扩展

- 嵌套侧链语法：当前括号内不支持再嵌套 `Lys(AEEA(Boc))`，需要更精细的 token 流
- 自动从 Unimod 导入保护基质量（目前手动维护）
- 保护基的"组合损失"（如同时脱 Boc 和 Fmoc 应给累计质量，而非单个独立候选）—— 当前由 combo_mode=`mixed`/`aggressive` 间接支持

---

## 10. 关联文档

- `docs/DATA_LAYER.md` — 数据层架构与维护总览
- `tests/test_protection_groups.py` — 25 个测试，覆盖本文所有声明
- `data/modifications.json` — 词表实际定义
- `TOF-Impurity-v3.0.py` — 解析器实现
---

## 11. v5.4 附: 保护基 ↔ 残基对照表 (SPPS 页下拉候选 = 本表)

真源 = `data/modifications.csv` 的 `side_chain_prot` 行 `applies_to` 列. 下表是它的反查
(按残基看候选), 供对照/检查用.

| 残基 | 侧链官能团 | 下拉候选 |
|---|---|---|
| Lys / Orn / Dab / Dap / Hyl | 脂肪胺 ε/δ/γ/β-NH2 | Boc, Dde, ivDde, Alloc, Mmt, Mtt, Z (+ Lys 还有 Dnp) |
| His | 咪唑 N | Boc, Trt, Tos, Mmt, Z, Mts, Dnp, ClTrt, Xan, Dmb, Tmob |
| Trp | 吲哚 N | Boc, Trt, Pmc, Tos, Mmt, Mts |
| Pyl | 吡咯啉亚胺 N | Boc, Tos |
| Arg / Cit | 胍基 / 脲基 | Pbf, Pmc, Tos, Mtr, Mts |
| Cys / Pen / Sec | 巯基 / 硒醇 | Trt, StBu, Acm, Mob, Dnp, Bzl, ClTrt, Xan, Npys (Sec 仅前 4 项) |
| Ser / Thr | 羟基 | tBu, Mmt, Bzl |
| Tyr | 酚羟基 | tBu, Mmt, Dnp, Bzl, 2BrZ, ClZ |
| Hyp | 羟基 | tBu |
| Asp / Glu / Aad / gGlu | 侧链羧基 (酯) | OMe, OEt, OBzl, OtBu, OMpe, OEpe, OAll, ODmab, O1Ad (+ Asp/Glu 还有 Bzl) |
| Asn / Gln | 侧链酰胺 | Trt, Xan, Dmb, Tmob, Mbh |
| AEEA | 胺 + 羧基 | Boc, OMe, OEt, OBzl, OtBu, OMpe, OEpe, OAll, ODmab, O1Ad |
| Phe / Leu / Ile / Val / Met / Ala / Gly / Pro / Aib / Nle / Nva / Phg / Sar / Bla / C20 | 无反应性官能团 | **无 (不弹下拉)** |

说明:

- `Trt` / `Mmt` 是多官能团保护基 (胺/巯基/咪唑/酰胺都能上), 所以会出现在多行的候选里.
- `tBu` (羟基醚, 56.06264) 与 `OtBu` (羧基酯, 56.06264) **质量相同但不是一回事**, 别混用;
  同理 `Bzl` (90.04698) 与 `OBzl` (90.04698) 质量相同、语义不同.
- `Mpe / Epe` 是"叔丁基的两个甲基换成乙基/更长链"得到的位阻更大酯基, 写作
  `Asp(OMpe)` / `Glu(OEpe)`; **不要写 `Asp(Mpe)`** (缺 `O` 会被当成未知残基).
- `Fmoc` 只作 N 端保护基, 不进侧链候选 (`applies_to` 留空), 手输 `Lys(Fmoc)` 仍可解析.
- `ClTrt` / `2BrZ` 去掉了连字符 (见 2.2 token 约束).
