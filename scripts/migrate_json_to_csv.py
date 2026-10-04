"""一次性迁移: amino_acids.json + modifications.json → amino_acids.csv + modifications.csv.

v3.0 用 JSON; v4.0 用 CSV. 跑一次, 然后归档 JSON 到 archive_old/data/.
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def write_amino_acids_csv(aa_data: dict, out_path: Path) -> None:
    """按 (standard → nonstandard) 顺序写出, schema_version=2."""
    with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        f.write("# TOF amino acid residue table — schema_version=2\n")
        f.write("# columns: code_3,code_1,name,mass_mono,composition\n")
        f.write("# composition: element:count;... (semicolon-separated; omit zero-count)\n")
        w = csv.writer(f)
        w.writerow(["code_3", "code_1", "name", "mass_mono", "composition"])
        for src in ("standard", "nonstandard"):
            for entry in aa_data[src]:
                comp = entry.get("composition") or {}
                comp_str = ";".join(
                    f"{k}:{int(v) if float(v).is_integer() else v}"
                    for k, v in comp.items()
                )
                w.writerow([
                    entry["code_3"], entry.get("code_1") or "",
                    entry["name"], f"{entry['mass_mono']:.4f}",
                    comp_str,
                ])


def write_modifications_csv(mods_data: dict, out_path: Path) -> None:
    """单文件多 section. 按 category → n_term_prefix → c_term_suffix → side_chain_prot 顺序."""
    with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        f.write("# TOF modifications table — schema_version=2\n")
        f.write("# sections per first column: category | n_term_prefix | c_term_suffix | side_chain_prot\n")
        f.write("# columns: section,category,name,token,description,mass,unimod_id,applies_to,composition\n")
        f.write("# applies_to: AA1;AA2;... (semicolon-separated)\n")
        f.write("# composition: element:count;... (semicolon-separated; H_removed = additional H atoms)\n")
        w = csv.writer(f)
        w.writerow(["section", "category", "name", "token", "description",
                    "mass", "unimod_id", "applies_to", "composition"])

        # category
        for cat_name, items in mods_data["categories"].items():
            for item in items:
                comp = item.get("composition") or {}
                comp_str = ";".join(
                    f"{k}:{int(v) if float(v).is_integer() else v}"
                    for k, v in comp.items()
                )
                applies = ";".join(item.get("applies_to") or [])
                uid = item.get("unimod_id") or ""
                w.writerow([
                    "category", cat_name, item["name"], "", item.get("description", ""),
                    f"{item['mass']:.4f}", uid, applies, comp_str,
                ])

        # n_term_prefix
        for token, info in mods_data["n_term_prefixes"].items():
            w.writerow(["n_term_prefix", "", "", token, info["description"],
                    f"{info['mass']:.4f}", "", "", ""])

        # c_term_suffix
        for token, info in mods_data["c_term_suffixes"].items():
            w.writerow(["c_term_suffix", "", "", token, info["description"],
                    f"{info['mass']:.4f}", "", "", ""])

        # side_chain_prot (optional)
        for token, info in mods_data.get("side_chain_prot_groups", {}).items():
            w.writerow(["side_chain_prot", "", "", token, info["description"],
                    f"{info['mass']:.4f}", "", "", ""])


def main() -> None:
    aa_json = DATA / "amino_acids.json"
    mods_json = DATA / "modifications.json"
    aa_csv = DATA / "amino_acids.csv"
    mods_csv = DATA / "modifications.csv"

    if not aa_json.exists() or not mods_json.exists():
        print(f"跳过: 找不到 {aa_json.name} 或 {mods_json.name}")
        return

    aa_data = json.loads(aa_json.read_text(encoding="utf-8"))
    mods_data = json.loads(mods_json.read_text(encoding="utf-8"))

    write_amino_acids_csv(aa_data, aa_csv)
    write_modifications_csv(mods_data, mods_csv)

    print(f"已写出 {aa_csv}")
    print(f"已写出 {mods_csv}")
    print(f"\n下一步: 把 {aa_json.name} 和 {mods_json.name} 移到 archive_old/data/")


if __name__ == "__main__":
    main()