"""生成 ≤三肽参考表（碱基肽 + 单杂质变体）.

数据源:
  data/amino_acids.csv    — 残基单同位素质量 + 元素组成
  data/modifications.csv  — category 段杂质质量偏移 + applies_to

输出:
  output/peptides_up_to_tripeptide.csv    (UTF-8 BOM, 质量升序, 可直接 Excel 打开)
  output/peptides_up_to_tripeptide.xlsx   (说明 / 碱基肽 / 肽+单杂质 / 杂质对照表 / 端基与保护基)

约定:
  - 中性质量 = Σ残基 mass_mono + H2O(18.01056)（游离 N 端 / 自由 C 端）
  - [M+nH]n+ = (M + n·PROTON_MASS) / n，PROTON_MASS = 1.00728
  - 同组成的排列质量完全相同 → 按残基组成去重（与 src/tof/sequence.py 的
    build_peptide_dict 一致）。39 种残基的全排列碱基肽为 60,879 条，
    去重后 11,479 条。
  - 每条肽只叠加 1 个 category 杂质；applies_to 为空 = 通用杂质（每条肽一行），
    非空 = 仅当肽含该残基时出现。不校验化学计量（如二硫键未强制 2 个 Cys）。
  - 保护基 / 端基段（n_term_prefix / c_term_suffix / side_chain_prot）不展开进
    主表，单独列入「端基与保护基」参考表。
"""
from __future__ import annotations

import csv
import itertools
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof.constants import ATOMIC, PROTON_MASS, WATER_MASS  # noqa: E402
from tof.data import _load_composition_for_aa  # noqa: E402
from tof.sequence import _get_full_aa_dict  # noqa: E402

DATA = ROOT / "data"
OUT = ROOT / "output"

MAX_LEN = 3
FORMULA_ORDER = ["C", "H", "N", "O", "S", "P", "Se"]


# ------------------------------------------------------------
# 数据读取
# ------------------------------------------------------------

def read_modifications() -> list[dict]:
    """读 modifications.csv，返回全部行（含 section / uid / desc）。"""
    rows: list[dict] = []
    with open(DATA / "modifications.csv", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header_seen = False
        for row in reader:
            if not row or row[0].startswith("#"):
                continue
            if not header_seen:
                header_seen = True
                continue
            if len(row) < 9:
                continue
            rows.append({
                "section": row[0].strip(),
                "category": row[1].strip(),
                "name": row[2].strip(),
                "token": row[3].strip(),
                "description": row[4].strip(),
                "mass": float(row[5]) if row[5].strip() else 0.0,
                "unimod_id": row[6].strip(),
                "applies_to": [x.strip() for x in row[7].split(";") if x.strip()],
                "composition": parse_composition(row[8]),
            })
    return rows


def parse_composition(s: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for tok in s.split(";"):
        if ":" in tok:
            k, v = tok.split(":", 1)
            out[k.strip()] = float(v)
    return out


def fold_h_removed(comp: dict[str, float]) -> dict[str, float]:
    """H_removed 是 adduct 组合物里的额外 H（constants.py 约定）。"""
    out: dict[str, float] = {}
    for k, v in comp.items():
        key = "H" if k == "H_removed" else k
        out[key] = out.get(key, 0.0) + v
    return out


# ------------------------------------------------------------
# 计算
# ------------------------------------------------------------

def add_comp(a: dict[str, float], b: dict[str, float]) -> dict[str, float]:
    out = dict(a)
    for k, v in b.items():
        out[k] = out.get(k, 0.0) + v
    return out


def composition_mass(comp: dict[str, float]) -> float:
    return sum(ATOMIC[k] * v for k, v in comp.items())


def format_formula(comp: dict[str, float]) -> str:
    """元素计数 → Hill 风格分子式；有非正整数计数则返回空串。"""
    if not comp:
        return ""
    if any(v <= 0 or not float(v).is_integer() for v in comp.values()):
        return ""
    keys = sorted(comp, key=lambda k: (FORMULA_ORDER.index(k) if k in FORMULA_ORDER
                                       else len(FORMULA_ORDER), k))
    parts = []
    for k in keys:
        n = int(comp[k])
        parts.append(k if n == 1 else f"{k}{n}")
    return "".join(parts)


def mz(neutral: float, z: int) -> float:
    return round((neutral + z * PROTON_MASS) / z, 4)


def one_letter(combo: tuple[str, ...]) -> str:
    from tof.residues import AA_1TO3
    three_to_one = {v: k for k, v in AA_1TO3.items()}
    if all(c in three_to_one for c in combo):
        return "".join(three_to_one[c] for c in combo)
    return ""


def residue_list(combo: tuple[str, ...]) -> str:
    """Ala;Ala;Gly → 'Ala×2;Gly'（按组成顺序）。"""
    counts: dict[str, int] = {}
    for c in combo:
        counts[c] = counts.get(c, 0) + 1
    return ";".join(c if n == 1 else f"{c}×{n}" for c, n in counts.items())


def matched_residues(combo: tuple[str, ...], applies: list[str]) -> str:
    """肽中命中 applies_to 的残基（含重复次数）；通用杂质返回 '任意'。"""
    if not applies:
        return "任意"
    counts: dict[str, int] = {}
    for c in combo:
        if c in applies:
            counts[c] = counts.get(c, 0) + 1
    return ";".join(c if n == 1 else f"{c}×{n}" for c, n in counts.items())


# ------------------------------------------------------------
# 生成
# ------------------------------------------------------------

def build_rows():
    aa_mass = _get_full_aa_dict()
    codes = sorted(aa_mass)
    aa_comp = {}
    for c in codes:
        comp = _load_composition_for_aa(c)
        if not comp:
            raise SystemExit(f"amino_acids.csv 缺少 {c} 的 composition")
        aa_comp[c] = comp

    mods = [m for m in read_modifications() if m["section"] == "category"]

    header = [
        "记录类型", "序列", "单字母", "长度", "残基组成", "分子式",
        "中性单同位素质量(Da)", "[M+H]+", "[M+2H]2+", "[M+3H]3+",
        "杂质名称", "杂质类别", "质量偏移(Da)", "适用残基", "Unimod ID", "说明",
    ]

    base_count = 0
    variant_count = 0
    rows: list[list] = []

    for n in range(1, MAX_LEN + 1):
        for combo in itertools.combinations_with_replacement(codes, n):
            base_comp = {"H": 2.0, "O": 1.0}
            for c in combo:
                base_comp = add_comp(base_comp, aa_comp[c])

            base_mass = round(sum(aa_mass[c] for c in combo) + WATER_MASS, 4)
            base_formula = format_formula(base_comp)
            seq3 = "".join(combo)
            seq1 = one_letter(combo)
            comp_str = residue_list(combo)

            # 数值自检：组成反推质量 vs 残基质量求和
            if base_formula:
                assert abs(composition_mass(base_comp) - base_mass) < 0.01, (
                    seq3, composition_mass(base_comp), base_mass)

            rows.append([
                "碱基肽", seq3, seq1, n, comp_str, base_formula,
                base_mass, mz(base_mass, 1), mz(base_mass, 2), mz(base_mass, 3),
                "", "", 0.0, "", "", "",
            ])
            base_count += 1

            for m in mods:
                if m["applies_to"] and not (set(combo) & set(m["applies_to"])):
                    continue
                final_mass = round(base_mass + m["mass"], 4)
                # 杂质 composition 缺失时无法给修饰后分子式（质量仍可用）
                if m["composition"]:
                    final_comp = fold_h_removed(add_comp(base_comp, m["composition"]))
                    final_formula = format_formula(final_comp)
                    if final_formula:
                        assert abs(composition_mass(final_comp) - final_mass) < 0.01, (
                            seq3, m["name"], composition_mass(final_comp), final_mass)
                else:
                    final_formula = ""
                rows.append([
                    "单杂质变体", seq3, seq1, n, comp_str, final_formula,
                    final_mass, mz(final_mass, 1), mz(final_mass, 2), mz(final_mass, 3),
                    m["name"], m["category"], round(m["mass"], 4),
                    matched_residues(combo, m["applies_to"]),
                    m["unimod_id"], m["description"],
                ])
                variant_count += 1

    if base_count != 11479:
        raise SystemExit(f"碱基肽数量异常: {base_count} (预期 11479，检查 amino_acids.csv)")
    return header, rows, mods, base_count, variant_count


# ------------------------------------------------------------
# 输出
# ------------------------------------------------------------

def write_csv(header: list[str], rows: list[list], path: Path) -> None:
    rows_sorted = sorted(rows, key=lambda r: (r[6], r[1], r[10]))
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows_sorted)


def write_xlsx(header: list[str], rows: list[list], mods: list[dict],
               base_count: int, variant_count: int, path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.cell import WriteOnlyCell

    wb = Workbook(write_only=True)
    head_font = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="DDEBF7")

    def add_sheet(title: str, cols: list[str], data_rows, freeze: bool = True):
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
        if freeze:
            ws.freeze_panes = "A2"
        return ws

    # 说明
    info = [
        ["TOF-Impurity — ≤三肽参考表"],
        ["生成时间", __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
        ["数据源", "data/amino_acids.csv (39 种残基) + data/modifications.csv (category 段 69 条杂质)"],
        ["碱基肽行数", base_count],
        ["单杂质变体行数", variant_count],
        ["合计行数", base_count + variant_count],
        [],
        ["计算约定"],
        ["中性单同位素质量", "Σ残基 mass_mono + H2O(18.01056)；游离 N 端 / 自由 C 端"],
        ["[M+nH]n+", "(M + n × 1.00728) / n，保留 4 位小数"],
        ["盐加合物 m/z", "[M+nH]n+ 按中性质量统一计算；M+Na / M+K 等实际离子请用「中性质量 + 加合物质量」直接算"],
        ["分子式", "残基组成 + H2O + 杂质组成；H_removed 按额外 H 计入；组成缺失的杂质留空"],
        [],
        ["去重约定"],
        ["碱基肽", "同残基组成的不同排列质量完全相同，按组成去重（与 build_peptide_dict 一致）"],
        ["全排列参考", "39 + 39² + 39³ = 60,879 条有序肽；去重后 11,479 条"],
        ["单杂质", "每条肽只叠加 1 个 category 杂质，不叠加多个"],
        ["通用杂质", "applies_to 为空 → 对每条肽各生成一行（适用残基列 = 任意）"],
        ["残基特异杂质", "仅当肽含 applies_to 中的残基时生成，不校验化学计量"],
        ["未匹配残基", "Tyr(Me) demethylation (-CH2) 的 applies_to 指向 Tyr(Me)，"
                        "不在 39 种残基表内，主表无该杂质行（「杂质对照表」仍列出）"],
        [],
        ["未包含"],
        ["保护基 / 端基", "n_term_prefix / c_term_suffix / side_chain_prot 未展开进主表，见「端基与保护基」"],
        ["同位素峰", "仅单同位素质量，未列 M+1/M+2 等同位素峰"],
        ["多杂质组合", "未做双杂质 / 多杂质组合"],
        [],
        ["用法建议"],
        ["未知峰匹配", "用实测中性质量在「肽+单杂质」表按质量升序查找，容差按仪器设置（如 ±0.05 Da）"],
        ["注", "同质量不同组成会同时出现，需结合保留时间 / MS2 / 序列上下文判断"],
    ]
    add_sheet("说明", ["项目", "内容"], info, freeze=False)

    # 碱基肽
    base_rows = [r for r in rows if r[0] == "碱基肽"]
    base_sorted = sorted(base_rows, key=lambda r: (r[3], r[6], r[1]))
    add_sheet("碱基肽", header, base_sorted)

    # 肽 + 单杂质
    var_rows = [r for r in rows if r[0] == "单杂质变体"]
    var_sorted = sorted(var_rows, key=lambda r: (r[6], r[1], r[10]))
    add_sheet("肽+单杂质", header, var_sorted)

    # 杂质对照表
    mod_cols = ["类别", "名称", "质量偏移(Da)", "适用残基", "组成", "Unimod ID", "说明"]
    mod_rows = [
        [m["category"], m["name"], round(m["mass"], 4),
         ";".join(m["applies_to"]) if m["applies_to"] else "任意",
         ";".join(f"{k}:{int(v) if float(v).is_integer() else v}"
                  for k, v in m["composition"].items()),
         m["unimod_id"], m["description"]]
        for m in mods
    ]
    add_sheet("杂质对照表", mod_cols, mod_rows)

    # 端基与保护基
    other = [m for m in read_modifications() if m["section"] != "category"]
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
    OUT.mkdir(exist_ok=True)
    header, rows, mods, base_count, variant_count = build_rows()
    csv_path = OUT / "peptides_up_to_tripeptide.csv"
    xlsx_path = OUT / "peptides_up_to_tripeptide.xlsx"
    write_csv(header, rows, csv_path)
    write_xlsx(header, rows, mods, base_count, variant_count, xlsx_path)
    print(f"碱基肽 {base_count} 行, 单杂质变体 {variant_count} 行, "
          f"合计 {base_count + variant_count} 行")
    print(f"CSV : {csv_path}")
    print(f"XLSX: {xlsx_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
