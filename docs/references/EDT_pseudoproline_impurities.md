# EDT 与伪脯二肽相关杂质速查

> **版本**: v6.3 (2026-11-18)
> **用途**: LC-MS 看到 +40 / +76 / +92 / +148 / +172 峰时, 反查伪脯残留或 EDT 清除剂加合物.
> **程序条目**: `data/modifications.csv` 的 `Pseudoproline (Me,MePro) residue` 与 `清除剂加合物` 类别.
> **精度**: 质量均由 `composition` + `ATOMIC` (NIST 单同位素, 5 位) 反推; `data.py` 的
> `isotope_self_check` 会复核, 偏差 > 0.002 Da 时打印 `[isotope]` 警告.

---

## 1. 伪脯二肽未完全脱除 (+40 Da)

### 1.1 伪脯二肽是什么

`Fmoc-Xaa-Ser/Thr(ΨMe,MePro)-OH` 中的 Ser/Thr 侧链羟基和自身 α-氨基, 与**丙酮**缩合
生成 **2,2-二甲基-1,3-噁唑烷** (五元环). 这个环让 Xaa-Ser/Thr 二肽在链上呈"伪脯氨酸"
构象, 打断 β-折叠/聚集, 常用于长肽或难序列.

```
        CH3
         \
    N —— C —— O          N = Ser/Thr 的 α-氨基 (同时是肽键 N)
    |      \             O = Ser/Thr 侧链羟基
   Cα       CH3          C = 丙酮的羰基碳
```

### 1.2 为什么残留

TFA 裂解时, 酸催化水解开环: 质子化 → 水进攻 → 环打开 → 丙酮离去, Ser/Thr 的
`-OH` 与 α-NH 恢复. 以下情况开环不完全, 噁唑烷环留在最终肽上:

- TFA/H₂O 比例不合适 (水太少);
- 裂解时间短或温度低;
- 位阻大 / 序列 context 不利 (Thr 的 β-甲基会增加位阻);
- 树脂/裂解 cocktail 批次差异.

### 1.3 质量

成环净反应:

```
Ser/Thr (残基) + 丙酮 (C3H6O) − H2O  →  噁唑烷残基
净增 = C3H4 = 40.03132 Da
```

不是 +58 (丙酮完整加成): 成环时丙酮的氧以水离去.

- 甲醛型伪脯 `ΨH,HPro` 的净增是 **+C = 12.00000 Da** (本次未加入 CSV; 若使用
  `Ser(ΨH,HPro)` / `Thr(ΨH,HPro)` 可自行补一行).
- Cys 的噻唑烷型伪脯不在本条目范围; Cys 相关请参考 EDT/硫醚类条目.

### 1.4 规避

- 使用 90–95% TFA + 2.5–5% H₂O, 给足开环时间 (通常 2–4 h, 室温);
- 避免为赶时间而升温 (会加重 Asp 亚胺/Asn-Gln 脱酰胺);
- 若 +40 峰与主峰共流出, 用 XIC 分别提取主峰与 +40 峰确认.

---

## 2. EDT 相关杂质

EDT = **1,2-乙二硫醇** (`HS-CH2-CH2-SH`), TFA 裂解常用清除剂 (Reagent K:
TFA/苯酚/H₂O/硫代苯甲醚/EDT = 82.5:5:5:5:2.5). 酸性条件下两个巯基都亲核:
它们能捕获碳正离子/保护基碎片, 但也会攻击肽上的亲电中心, 形成下面四类加合物.

### 2.1 Ser/Thr 羟基被 EDT 取代 (+75.98)

质子化的侧链 `-OH` 被 EDT 的一个巯基取代, 生成硫醚 (另一个巯基游离):

```
Ser/Thr-CH2-OH  →  Ser/Thr-CH2-S-CH2CH2-SH
```

| 项目 | 值 |
|---|---|
| 净增 | **+75.98055 Da** |
| composition | `C:2;H:4;S:2;O:-1` |
| applies_to | Ser;Thr |
| 参考 | UniMod **200** (Ethanedithiol) / PSI-MOD **00553** |

注意: 这是**硫醚**, 不是二硫键. 若 Thr 先被氧化成酮 (2-amino-3-oxobutanoic acid),
EDT 也可按二硫代缩酮方式加到羰基上; 两条路径的净组成相同 (`+C2H4S2 − O`), 所以
程序里用一条 +75.98055 条目覆盖.

### 2.2 Cys-EDT 混合二硫键 (+92)

EDT 与 Cys 的 `-SH` (或 Cys sulfenyl / 保护基中间体) 发生硫醇-二硫键交换:

```
Cys-CH2-SH  →  Cys-CH2-S-S-CH2CH2-SH
```

| 项目 | 值 |
|---|---|
| 净增 | **+91.97546 Da** |
| composition | `C:2;H:4;S:2` |
| applies_to | Cys;Pen |
| 参考 | Yang 2016 Appendix I (+92); Singh et al. 1996 |

这是 EDT 与 Cys 最经典的加合物. 它是**氧化还原敏感**的: TCEP/DTT 还原后该峰
消失, 可用来与共价烷基化 (如 NEM/IAM/tBu) 区分.

### 2.3 Trp-EDT 硫醚加合物 (+92)

EDT 的巯基也能在酸性条件下对 **Trp 吲哚 C2/C3** 做亲电取代, 生成硫醚;
EDT 的另一个巯基保持游离:

```
Trp 吲哚-H  →  Trp-S-CH2CH2-SH
```

| 项目 | 值 |
|---|---|
| 净增 | **+91.97546 Da** |
| composition | `C:2;H:4;S:2` |
| applies_to | Trp |
| 参考 | EDT 清除剂副反应; 与 Cys-EDT 同质量 |

注意:

- 与 Cys-EDT (+92) **质量相同但连接方式不同**: Cys 是混合二硫键 (`-S-S-`),
  Trp 是硫醚 (`-S-`). 同一张谱图里若同时有 Cys 和 Trp, 两个候选都会出现,
  需要 MS/MS 或还原实验区分.
- **TCEP/DTT 处理**: Cys-EDT 混合二硫键会被还原消失; Trp 硫醚通常**不被** TCEP
  还原, 峰仍在 → 支持 Trp-EDT 硫醚.
- **证据强度**: 文献里 +92 更常被归为 Cys-EDT 混合二硫键; Trp-EDT +92 属于
  同质量的不同连接方式, 建议用 MS/MS 确认吲哚 C2/C3 位点, 不要只凭质量下结论.

### 2.4 Cys-EDT-tBu (+148)

上一步混合二硫键的游离 `-SH` 再捕获一个 **tBu⁺** (来自 Boc/tBu/StBu 等保护基碎片):

```
Cys-CH2-S-S-CH2CH2-S-tBu
```

| 项目 | 值 |
|---|---|
| 净增 | **+148.03810 Da** |
| composition | `C:6;H:12;S:2` |
| applies_to | Cys;Pen |
| 参考 | Yang 2016 Appendix I (+148) |

长时间 TFA、tBu 保护基多、Cys(StBu) 序列更容易出现. 该结构可看作
`Cys-EDT (+92) + tBu (+56.06)` 在同一 Cys 上的组合.

### 2.5 Trp-EDT-TFA 环状加合物 (+172)

TFA 酸性环境下, EDT 与 TFA 缩合形成反应性**五元环二硫代缩醛阳离子**, 作为亲电
试剂进攻 **Trp 吲哚 C2**, 生成环状二硫代缩醛:

```
Trp 吲哚 C2-H  →  Trp-C2-C(CF3)(S-CH2CH2-S)
```

| 项目 | 值 |
|---|---|
| 净增 | **+171.96283 Da** |
| composition | `C:4;H:3;F:3;S:2` |
| applies_to | Trp |
| 参考 | Sieber 1987; PSI-MOD 01077 / DeltaMass 172 |

说明:

- DeltaMass / PSI-MOD 01077 只给**平均** +172; 本条目按 `C4H3F3S2` 推算单同位素
  171.96283, 并用 `isotope_self_check` 复核. 若你的谱图显示 +173, 请先确认是否
  是同一结构的不同氢数/加成状态.
- 长时间/高温 TFA+EDT、Trp 未用 `Trp(Boc)` 保护时更明显.
- 该阳离子在强制条件下也可能进攻 Tyr/Phe 等芳香残基; 本条目按最经典的 Trp 登记.

---

## 3. 程序条目对应表

| 程序修饰名 | Δm (Da) | composition | applies_to | 类别 |
|---|---:|---|---|---|
| `Pseudoproline (Me,MePro) residue` | 40.03132 | `C:3;H:4` | Ser;Thr | 保护基残留 |
| `EDT adduct on Ser/Thr (+EDT-H2O)` | 75.98055 | `C:2;H:4;S:2;O:-1` | Ser;Thr | 清除剂加合物 |
| `Cys-EDT mixed disulfide (+EDT-2H)` | 91.97546 | `C:2;H:4;S:2` | Cys;Pen | 清除剂加合物 |
| `Trp-EDT adduct (+EDT-2H)` | 91.97546 | `C:2;H:4;S:2` | Trp | 清除剂加合物 |
| `Cys-EDT-tBu adduct` | 148.03810 | `C:6;H:12;S:2` | Cys;Pen | 清除剂加合物 |
| `Trp-EDT-TFA cyclic adduct` | 171.96283 | `C:4;H:3;F:3;S:2` | Trp | 清除剂加合物 |

> 这些条目都在 `data/modifications.csv`; onedir 用户编辑
> `_internal/data/modifications.csv` 后重启即可生效, 不需要重新打包.

---

## 4. 诊断与规避

### 4.1 先做还原实验

- 取一份样品加 **TCEP** 或 **DTT** (温和还原), 再进 LC-MS.
- **+92 / +148 峰消失** → 混合二硫键/二硫键加合物 (Cys-EDT 系列), 不是共价烷基化.
- **+92 峰仍在** → 更可能是 **Trp-EDT 硫醚** (Trp) 或共价烷基化; 用 MS/MS 定位.
- 峰仍在 → 也可能是硫醚/烷基化 (如 Ser/Thr O→S、tBu 烷基化、Trp 环状加合物).

### 4.2 裂解条件

- 用 **DTT / DODT / TIS** 替代 EDT, 或降低 EDT 比例;
- 控制 TFA/H₂O 比例、裂解时间和温度, 不要长时间高温;
- Trp 用 **Trp(Boc)** 保护;
- EDT 现配现用, 裂解后充分洗涤/除去.

### 4.3 伪脯

- 给足 TFA/H₂O 开环时间; 不要用"短时间高温"替代"足够时间室温";
- 长肽/难序列可考虑分段或换用其他构象打断策略.

---

## 5. 参考来源

### 伪脯

- Wöhr, T.; Mutter, M. *J. Am. Chem. Soc.* **1995**, 117, 9180–9186 (伪脯设计).
- Sampson, W. R. et al. *J. Pept. Sci.* **1999**, 5, 403–409 (+40 Da 残留与裂解条件).
- BenchChem, *Application Notes and Protocols for Pseudoproline Dipeptides in SPPS*
  (工程化裂解条件汇总; 二手资料, 仅作操作参考).
- Yang, Y. *Side Reactions in Peptide Synthesis* (2016), Ch. 8.2 (+40:
  Ser/Thr(Me,MePro) 保护不足).

### EDT

- Sieber, P. *Tetrahedron Lett.* **1987**, 28(15), 1637–1640 (Trp-EDT/Trp-EDT-TFA
  环状二硫代缩醛; +172).
- PSI-MOD **MOD:01077** — ethanedithiol/TFA cyclic adduct (DeltaMass 172):
  <https://ontobee.org/ontology/MOD?iri=http://purl.obolibrary.org/obo/MOD_01077>
- UniMod **200** — Ethanedithiol (EDT, +75.980527; S/T):
  <https://www.unimod.org/modifications_view.php?editid1=200>
- PSI-MOD **MOD:00553** — 1,2-ethanedithiol (EDT), 羟基被
  (2-sulfanylethyl)sulfanyl 取代.
- Singh, P. R. et al. *Tetrahedron Lett.* **1996**, 37, 4117–4120
  (Cys(Acm) 裂解中分离到 EDT-Cys 二硫键加合物; +92).
- Isidro-Llobet, A. et al. *Org. Process Res. Dev.* **2020**, 24, 1736
  (EDT 因与 Cys 成加合物而被排除在清除剂筛选外):
  <https://pubs.acs.org/doi/full/10.1021/acs.oprd.4c00443>
- Yang, Y. *Side Reactions in Peptide Synthesis* (2016), Ch. 3.3 / 3.7,
  Appendix I (+76 EDT 二硫代缩酮, +92 Cys-EDT, +148 Cys-EDT-tBu, +172 Trp-EDT-TFA).
- *Methods in Enzymology* **289**, 67 (1997) (Trp-EDT 加合物的进一步讨论与规避).
