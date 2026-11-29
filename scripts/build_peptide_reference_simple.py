"""生成简化版 ≤三肽参考表（碱基肽 + 保护基/氧化/脱水 单杂质变体）.

与 build_peptide_reference.py 的区别:
  - 残基按元素组成去重（39 → 32 个质量块），同质量别名显式列出
  - 修饰只保留: 保护基残留 / 氧化 / 脱水·环化（39 条）
  - 输出列在旧表基础上追加「同质量别名」，前 16 列保持不变

输出:
  output/peptides_simple_up_to_tripeptide.xlsx
  output/peptides_simple_up_to_tripeptide.csv   (UTF-8 BOM, 质量升序)

运行:
  python scripts/build_peptide_reference_simple.py
"""
from __future__ import annotations

import csv
import itertools
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

import build_peptide_reference as base  # noqa: E402
from tof.constants import PROTON_MASS, WATER_MASS  # noqa: E402
from tof.data import _load_composition_for_aa  # noqa: E402
from tof.sequence import _get_full_aa_dict, sequence_mass  # noqa: E402

MAX_LEN = 3
SIMPLE_CATEGORIES = ("保护基残留", "氧化", "脱水/环化")

# 同质量组优先选谁做代表（对 20 种标准氨基酸优先，Leu 优先于 Ile）
REP_PREFERENCE = [
    "Ala", "Arg", "Asn", "Asp", "Cys", "Gln", "Glu", "Gly", "His",
    "Leu", "Ile", "Lys", "Met", "Phe", "Pro", "Ser", "Thr", "Trp",
    "Tyr", "Val",
]

HEADER = [
    "记录类型", "序列", "单字母", "长度", "残基组成", "分子式",
    "中性单同位素质量(Da)", "[M+H]+", "[M+2H]2+", "[M+3H]3+",
    "杂质名称", "杂质类别", "质量偏移(Da)", "适用残基", "Unimod ID", "说明",
    "同质量别名",
]


# ------------------------------------------------------------
# 残基去重
# ------------------------------------------------------------

def dedupe_blocks() -> tuple[list[dict], dict[str, str]]:
    """按元素组成把 39 种残基折叠成 32 个质量块.

    Returns:
        blocks: [{rep, names, alias, has_alias, comp, mass}, ...]
        name_to_rep: 原始残基名 → 代表残基
    """
    aa_mass = _get_full_aa_dict()
    groups: dict[tuple, list[str]] = {}
    for code in sorted(aa_mass):
        comp = _load_composition_for_aa(code)
        if not comp:
            raise SystemExit(f"amino_acids.csv 缺少 {code} 的 composition")
        key = tuple(sorted((k, int(v)) for k, v in comp.items()))
        groups.setdefault(key, []).append(code)

    blocks: list[dict] = []
    name_to_rep: dict[str, str] = {}
    for key, names in groups.items():
        rep = next((r for r in REP_PREFERENCE if r in names), sorted(names)[0])
        aliases = sorted(n for n in names if n != rep)
        blocks.append({
            "rep": rep,
            "names": names,
            "alias": "=".join([rep] + aliases) if aliases else "",
            "has_alias": bool(aliases),
            "comp": _load_composition_for_aa(rep),
            "mass": aa_mass[rep],
        })
        for n in names:
            name_to_rep[n] = rep

    blocks.sort(key=lambda b: b["rep"])
    return blocks, name_to_rep


def mod_rep_applies(mod: dict, name_to_rep: dict[str, str]) -> set[str] | None:
    """把 applies_to 映射到代表残基. None = 通用；空集 = 永不适用."""
    if not mod["applies_to"]:
        return None
    return {name_to_rep[a] for a in mod["applies_to"] if a in name_to_rep}


def matched_rep_residues(combo: tuple[str, ...], reps: set[str]) -> str:
    counts: dict[str, int] = {}
    for c in combo:
        if c in reps:
            counts[c] = counts.get(c, 0) + 1
    return ";".join(c if n == 1 else f"{c}×{n}" for c, n in counts.items())


def peptide_alias_text(combo: tuple[str, ...], block_by_rep: dict[str, dict]) -> str:
    seen: list[str] = []
    for c in combo:
        b = block_by_rep[c]
        if b["has_alias"] and b["alias"] not in seen:
            seen.append(b["alias"])
    return ";".join(seen)


# ------------------------------------------------------------
# 生成
# ------------------------------------------------------------

def build_simple_rows():
    blocks, name_to_rep = dedupe_blocks()
    block_by_rep = {b["rep"]: b for b in blocks}
    reps = [b["rep"] for b in blocks]

    mods = [
        m for m in base.read_modifications()
        if m["section"] == "category" and m["category"] in SIMPLE_CATEGORIES
    ]
    mod_applies = {m["name"]: mod_rep_applies(m, name_to_rep) for m in mods}

    rows: list[list] = []
    base_count = 0
    variant_count = 0

    for n in range(1, MAX_LEN + 1):
        for combo in itertools.combinations_with_replacement(reps, n):
            base_comp = {"H": 2.0, "O": 1.0}
            for c in combo:
                base_comp = base.add_comp(base_comp, block_by_rep[c]["comp"])

            base_mass = round(sum(block_by_rep[c]["mass"] for c in combo) + WATER_MASS, 4)
            base_formula = base.format_formula(base_comp)
            seq3 = "".join(combo)
            seq1 = base.one_letter(combo)
            comp_str = base.residue_list(combo)
            alias_text = peptide_alias_text(combo, block_by_rep)

            if base_formula:
                assert abs(base.composition_mass(base_comp) - base_mass) < 0.01, (
                    seq3, base.composition_mass(base_comp), base_mass)
            # 与项目序列质量函数对拍（sequence_mass 只支持定长 3-letter，
            # AEEA 这类 4 字符代码跳过，改由组成反推校验）
            if all(len(c) == 3 for c in combo):
                _, chk = sequence_mass(seq3)
                assert abs(chk - base_mass) < 0.01, (seq3, chk, base_mass)

            rows.append([
                "碱基肽", seq3, seq1, n, comp_str, base_formula,
                base_mass, base.mz(base_mass, 1), base.mz(base_mass, 2),
                base.mz(base_mass, 3),
                "", "", 0.0, "", "", "", alias_text,
            ])
            base_count += 1

            for m in mods:
                reps_hit = mod_applies[m["name"]]
                if reps_hit is not None and not (set(combo) & reps_hit):
                    continue
                final_mass = round(base_mass + m["mass"], 4)
                if m["composition"]:
                    final_comp = base.fold_h_removed(
                        base.add_comp(base_comp, m["composition"]))
                    final_formula = base.format_formula(final_comp)
                    if final_formula:
                        assert abs(base.composition_mass(final_comp) - final_mass) < 0.01, (
                            seq3, m["name"], base.composition_mass(final_comp), final_mass)
                else:
                    final_formula = ""

                rows.append([
                    "单杂质变体", seq3, seq1, n, comp_str, final_formula,
                    final_mass, base.mz(final_mass, 1), base.mz(final_mass, 2),
                    base.mz(final_mass, 3),
                    m["name"], m["category"], round(m["mass"], 4),
                    "任意" if reps_hit is None else matched_rep_residues(combo, reps_hit),
                    m["unimod_id"], m["description"], alias_text,
                ])
                variant_count += 1

    if base_count != 6544:
        raise SystemExit(f"碱基肽数量异常: {base_count} (预期 6544，检查去重逻辑)")
    return HEADER, rows, mods, mod_applies, blocks, base_count, variant_count


# ------------------------------------------------------------
# 输出
# ------------------------------------------------------------

def write_csv(header: list[str], rows: list[list], path: Path) -> None:
    rows_sorted = sorted(rows, key=lambda r: (r[6], r[1], r[10]))
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows_sorted)


def write_xlsx(header, rows, mods, mod_applies, blocks, base_count,
               variant_count, path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font, PatternFill

    wb = Workbook(write_only=True)
    head_font = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="DDEBF7")

    def add_sheet(title, cols, data_rows):
        ws = wb.create_sheet(title=title)
        head = []
        for c in cols:
            cell = WriteOnlyCell(ws, value=c)
            cell.font = head_font
            cell.fill = head_fill
            head.append(cell)
        ws.append(head)
        for r in data_rows:
            ws.append(r)
        ws.freeze_panes = "A2"
        return ws

    import datetime
    info = [
        ["TOF-Impurity — 简化版 ≤三肽 + 保护基/氧化/脱水 参考表"],
        ["生成时间", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ["数据源", "data/amino_acids.csv + data/modifications.csv"],
        ["范围", "长度 1~3；32 个去重残基块；39 条修饰"
                 "（保护基残留 24 + 氧化 10 + 脱水/环化 5）"],
        ["碱基肽行数", base_count],
        ["单杂质变体行数", variant_count],
        ["合计行数", base_count + variant_count],
        [],
        ["残基去重规则"],
        ["规则", "按元素组成去重；组成相同 → 单同位素质量相同，只保留一个代表残基，"
                 "别名写入「同质量别名」列"],
        ["Ala 组", "Ala = Bla = Sar"],
        ["Glu 组", "Glu = gGlu"],
        ["Leu/Ile 组", "Leu = Ile = Nle"],
        ["Met 组", "Met = Pen"],
        ["Val 组", "Val = Nva"],
        ["说明", "这些残基化学上可能不同，但质量完全相同；做质量查表时无需重复"],
        [],
        ["修饰范围"],
        ["纳入", "保护基残留（含保护基脱除不完全产物）、氧化、脱水/环化"],
        ["未纳入", "盐加合物、氨基酸转化、二硫键、其他、缩合剂封端、磷酸、糖化、烷化"],
        ["单杂质", "每条肽只叠加 1 条修饰，不叠加多条"],
        ["适用性", "按 modifications.csv 的 applies_to 判断；applies_to 为空 = 通用"],
        ["不校验", "化学计量（例如二硫键未强制 2 个 Cys；本表也未纳入二硫键）"],
        ["Tyr(Me)", "Tyr(Me) demethylation 的 applies_to 指向 Tyr(Me)，不在残基表内 "
                    "→ 主表无该行，仅在「杂质对照表」列出"],
        [],
        ["计算约定"],
        ["中性质量", "Σ残基 mass_mono + H2O(18.01056)；游离 N 端 / 自由 C 端"],
        ["[M+nH]n+", "(M + n × 1.00728) / n；M+Na / M+K 等实际离子请用中性质量 + 加合物质量"],
        ["分子式", "残基组成 + H2O + 修饰组成；H_removed 按额外 H 计入；"
                   "组成缺失的修饰留空"],
        [],
        ["用法"],
        ["按质量查", "在「肽+单杂质」表按中性质量升序 AutoFilter，"
                     "或用「适用残基」列过滤"],
        ["注意", "同质量不同组成会同时出现，需结合保留时间 / MS2 / 序列上下文判断"],
    ]
    add_sheet("说明", ["项目", "内容"], info)

    base_rows = [r for r in rows if r[0] == "碱基肽"]
    add_sheet("碱基肽", header,
              sorted(base_rows, key=lambda r: (r[3], r[6], r[1])))

    var_rows = [r for r in rows if r[0] == "单杂质变体"]
    add_sheet("肽+单杂质", header,
              sorted(var_rows, key=lambda r: (r[6], r[1], r[10])))

    mod_cols = ["类别", "名称", "质量偏移(Da)", "原始适用残基",
                "代表残基块", "组成", "Unimod ID", "说明"]
    mod_rows = []
    for m in mods:
        reps = mod_applies[m["name"]]
        mod_rows.append([
            m["category"], m["name"], round(m["mass"], 4),
            ";".join(m["applies_to"]) if m["applies_to"] else "任意",
            "永不匹配" if reps == set() else ("" if reps is None else ";".join(sorted(reps))),
            ";".join(f"{k}:{int(v) if float(v).is_integer() else v}"
                     for k, v in m["composition"].items()),
            m["unimod_id"], m["description"],
        ])
    add_sheet("杂质对照表", mod_cols, mod_rows)

    dedupe_cols = ["代表残基", "同质量别名", "元素组成", "单同位素质量(Da)"]
    dedupe_rows = []
    for b in blocks:
        if b["has_alias"]:
            dedupe_rows.append([
                b["rep"], b["alias"],
                ";".join(f"{k}:{int(v) if float(v).is_integer() else v}"
                         for k, v in b["comp"].items()),
                b["mass"],
            ])
    add_sheet("去重对照", dedupe_cols, dedupe_rows)

    other = [m for m in base.read_modifications() if m["section"] != "category"]
    sec_name = {"n_term_prefix": "N 端前缀", "c_term_suffix": "C 端后缀",
                "side_chain_prot": "侧链保护基"}
    other_cols = ["段", "Token", "说明", "质量偏移(Da)", "适用残基"]
    other_rows = [
        [sec_name.get(m["section"], m["section"]), m["token"], m["description"],
         round(m["mass"], 4),
         ";".join(m["applies_to"]) if m["applies_to"] else "任意"]
        for m in other
    ]
    add_sheet("端基与保护基", other_cols, other_rows)

    wb.save(path)


def main() -> int:
    base.OUT.mkdir(exist_ok=True)
    header, rows, mods, mod_applies, blocks, base_count, variant_count = \
        build_simple_rows()

    csv_path = base.OUT / "peptides_simple_up_to_tripeptide.csv"
    xlsx_path = base.OUT / "peptides_simple_up_to_tripeptide.xlsx"
    write_csv(header, rows, csv_path)
    write_xlsx(header, rows, mods, mod_applies, blocks,
               base_count, variant_count, xlsx_path)

    print(f"去重残基块 {len(blocks)} 个；碱基肽 {base_count} 行；"
          f"单杂质变体 {variant_count} 行；合计 {base_count + variant_count} 行")
    print(f"CSV : {csv_path}")
    print(f"XLSX: {xlsx_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
