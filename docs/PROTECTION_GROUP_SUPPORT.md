# TOF-Impurity 保护基支持说明

本文档覆盖主链末端 + 侧链保护基的完整支持：设计、词表、语法、质量计算、序列过滤、扩展方式。

> 本次增强覆盖了 SPPS（固相多肽合成）中最常用的 16 个侧链保护基 + 4 个主链末端保护基，把它们从"无支持"提升到"可解析 + 可过滤 + 可识别为修饰候选"。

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

## 2. 词表（16 项侧链 + 4 项主链末端）

### 2.1 主链末端（前缀/后缀）

| 位置 | Token | 描述 | 质量 (Da) |
|---|---|---|---|
| N-端 | `Ac-` | 乙酰化 | +42.0106 |
| N-端 | `Boc-` | Boc 保护 | +100.0399 |
| N-端 | `Fmoc-` | Fmoc 保护 | +222.0678 |
| **N-端** | **`Z-`** | **Cbz (苄氧羰基)** | **+134.0368** |
| **N-端** | **`Alloc-`** | **烯丙基氧羰基** | **+56.0262** |
| C-端 | `-OH` | 自由羧酸 | 0.0000 |
| C-端 | `-NH2` | 酰胺 | −0.9841 |
| C-端 | `-OMe` | 甲酯 | +14.0157 |
| C-端 | `-OEt` | 乙酯 | +28.0313 |
| C-端 | `-NHCH3` | N-甲胺 | +14.0157 |
| **C-端** | **`-OBzl`** | **苄酯** | **+90.0470** |
| **C-端** | **`-OtBu`** | **叔丁酯** | **+56.0626** |

粗体为本轮新增。

### 2.2 侧链保护基

| Token | 典型挂载位 | 质量 (Da) |
|---|---|---|
| **Boc** | Lys, His, Trp, Cys, Ser, Thr, Tyr, Asp, Glu | +100.0399 |
| **Fmoc** | Lys, His, Cys | +222.0678 |
| **tBu** | Ser, Thr, Tyr, Asp, Glu, Cys | +56.0626 |
| **Trt** | Cys, His, Asn, Gln | +242.1096 |
| **Pbf** | Arg | +252.0916 |
| **Pmc** | Arg | +194.1055 |
| **Tos** | Arg, His | +154.0191 |
| **Dde** | Lys | +146.0844 |
| **ivDde** | Lys | +174.1157 |
| **Alloc** | Lys | +56.0262 |
| **Mmt** | Cys, Lys, His | +246.1049 |
| **Mtt** | Cys, Lys, His | +213.1154 |
| **StBu** | Cys | +88.0354 |
| **Acm** | Cys | +71.0371 |
| **Mob** | Cys | +108.0211 |
| **Z** | Lys, His, Cys | +134.0368 |

全部 16 项均在本轮加入。

### 2.3 修饰候选的 `applies_to` 字段

每种保护基在 `data/modifications.json` 的 `categories.保护基残留` 类别里登记为修饰候选，质量与上表一致。`applies_to` 是该保护基可挂载的 AA 列表，用于序列过滤：

| 修饰候选 | applies_to |
|---|---|
| Boc residue | Lys, His, Trp, Cys, Ser, Thr, Tyr, Asp, Glu |
| Fmoc residue | Lys, His, Cys |
| tBu residue | Ser, Thr, Tyr, Asp, Glu, Cys |
| Trt residue | Cys, His, Asn, Gln |
| Pbf/Pmc residue | Arg |
| Tos residue | Arg, His |
| Dde/ivDde/Alloc residue | Lys |
| Mmt/Mtt residue | Cys, Lys, His |
| StBu/Acm/Mob residue | Cys |
| Z (Cbz) residue | Lys, His, Cys |
| Ac (Acetylation) / Formylation | (空) — 非特异 |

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
| `H-Lys(Boc)-OH` | Lys 128.0950 + Boc 100.0399 + H2O 18.0106 + 0 + 0 | **246.1455** |
| `H-Tyr(tBu)-OH` | Tyr 163.0633 + tBu 56.0626 + H2O 18.0106 + 0 + 0 | **237.1365** |
| `H-Cys(Trt-StBu)-OH` | Cys 103.0091 + Trt 242.1096 + StBu 88.0354 + H2O 18.0106 | **451.1647** |
| `H-Lys(AEEA-Boc)-OH` | Lys 128.0950 + AEEA 145.0739 + Boc 100.0399 + H2O 18.0106 | **391.2194** |
| `Z-Ala-Trp-Leu-Gly-OtBu` | 残基和 427.2130 + H2O 18.0106 + Z 134.0368 + OtBu 56.0626 | **635.3230** |

### 4.3 保护基与 N-端前缀的质量一致性

保护基在侧链和 N-端的质量值**完全相同**——比如 `Boc-` 前缀和 `Lys(Boc)` 都加 +100.0399 Da。这是化学上正确的：

- 保护基团 (Boc) 替换母体上的一个 H 时，质量变化 ≈ `Boc 团质量 − H` ≈ 100.04 Da
- 该数值与"残基求和 + 1 H2O"约定下的 N-term `Boc-` 修正一致

---

## 5. 解析器实现细节

### 5.1 文件 / 函数

| 文件 | 函数 / 数据 |
|---|---|
| `data/modifications.json` | `categories.保护基残留` (18 项)，`n_term_prefixes` (7 项)，`c_term_suffixes` (7 项)，`side_chain_prot_groups` (16 项) |
| `TOF-Impurity-v3.0.py` | `N_TERM_PREFIXES`、`C_TERM_SUFFIXES`、`_SIDE_CHAIN_PROT_GROUPS`、`parse_complex_sequence`、`ComplexSequence.side_protection` |
| `tests/test_protection_groups.py` | 25 个测试（新增） |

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
side_protection = {0: [("Trt", 242.1096), ("StBu", 88.0354)]}
```

### 5.3 `print_parse_details` 输出

```
  N-端:        自由氨基 (H-) (修正 +0.0000 Da)
  C-端:        自由羧酸 (-OH) (修正 +0.0000 Da)
  主链残基数:  1
  主链序列:    Cys
  侧链:        (无)
  侧链保护基:
    位置 1 (Cys): Trt(+242.1096), StBu(+88.0354)
  总分子量:    451.1647 Da
```

---

## 6. 变更记录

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

### 7.1 新增侧链保护基

修改 `data/modifications.json`：

```json
{
  "categories": {
    "保护基残留": [
      ...,
      {"name": "新保护基 residue", "mass": 100.0, "applies_to": ["Lys"], "composition": null, "description": "..."}
    ]
  },
  "side_chain_prot_groups": {
    "新保护基": {"description": "...", "mass": 100.0}
  }
}
```

修改 `TOF-Impurity-v3.0.py` 内联回退默认值：

```python
_SIDE_CHAIN_PROT_GROUPS = {
    ...,
    '新保护基': 100.0,
}

MODIFICATIONS = {
    '保护基残留': {
        ...,
        '新保护基 residue': 100.0,
    },
}

MODIFICATION_APPLIES_TO = {
    ...,
    '新保护基 residue': ['Lys'],
}
```

### 7.2 新增主链末端

修改 `data/modifications.json`：

```json
{
  "n_term_prefixes": {
    ...,
    "新前缀-": {"description": "...", "mass": 50.0}
  }
}
```

修改 `TOF-Impurity-v3.0.py` 内联回退：

```python
N_TERM_PREFIXES = {
    ...,
    '新前缀-': ('...', 50.0),
}
```

C-端同理（`c_term_suffixes` + `C_TERM_SUFFIXES`）。

### 7.3 新增非标氨基酸

仅修改 `data/amino_acids.json` 的 `nonstandard` 数组：

```json
{"code_3": "Xaa", "code_1": null, "name": "...", "mass_mono": 100.0, "composition": {...}}
```

代码无需改动。`Xaa` 自动加入 `_PEPTIDE_VOCAB`，可在主链和侧链识别。

### 7.4 新增一般修饰

修改 `data/modifications.json` 的 `categories.<某类>`：

```json
{"name": "...", "mass": 50.0, "composition": {...}, "applies_to": ["Lys"]}
```

代码无需改动。

### 7.5 约束

1. **大小写**：`_parse_residue_token` 大小写不敏感，存储用大写。JSON 里写 `Boc`。
2. **冲突避免**：保护基 token 不能与 AA 同名（`_parse_residue_token` 优先 AA 词表）。
3. **mass 方向**：正数 = 添加质量（如 Boc +100）；负数 = 减少质量（如 Dehydration −18）。
4. **质量对齐**：侧链保护基的 mass 必须与 `保护基残留` 类别里同名修饰的 mass 一致，否则会有"解析 vs 候选"质量错位。
5. **applies_to 完整性**：多对多关系要列全——比如 `Boc residue` 不只挂 Lys，也挂 His/Trp/Cys 等。

---

## 8. 已知限制

1. **`parse_complex_sequence` 不支持 1-letter 拼接**：输入 `H-AWLG(Boc)-OH` 会失败；必须用 `H-Ala-Trp-Leu-Gly(Boc)-OH` 形式。主程序入口 `_input_seq_or_mass` 会自动尝试 1-letter，但直接调用 `parse_complex_sequence` 不会。
2. **`_SIDE_CHAIN_PROT_GROUPS` 与 AA 词表的优先级**：token 同时出现在两个表里时，AA 词表优先（但实际设计上不应冲突）。
3. **保护基质量值来源**：当前表中 16 项质量参考 Unimod 通用约定，可能与某些特殊合成策略略有偏差；如有精确需要，可逐项核对。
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