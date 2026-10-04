#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
peak_analyze: 多峰 MS 信号统一解析 + 手动确认 + 合并输出

两种用法 (per-project 推荐):

  新 CLI (项目目录模式):
    peak_analyze run <project_dir> [--draft|--finalize|--all]

    <project_dir>/
      project.ini    序列/容差/组合模式 (本目录下)
      peaks.csv      4 列: rrt, uv_pct, mz, charge (强→弱)
      peaks_draft.xlsx   (生成)
      peaks_final.xlsx   (生成, 周报用)
      peaks_final.md     (生成, 周报用)

  旧 CLI (兼容, 单文件模式):
    peak_analyze draft   --in <csv> --sequence <seq> ...
    peak_analyze finalize --in <draft.xlsx> --sequence <seq> ...

约定:
  - 分子量统一 4 位小数 (mass_delta, deviation, final.md 内 mass 显示)
  - RRT 统一 3 位小数 (round 后分组, 显示)
  - 主产物 RRT 默认 1.000 (project.ini 可覆盖 main_rrt)
  - 所有非主峰中 mass==theo_mass 的信号自动标 isomer
  - PROTON 质量从核心模块导入, 不再硬编码
"""
import argparse
import configparser
import csv
import importlib.util
import sys
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.worksheet.datavalidation import DataValidation


# ============================================================
# 常量
# ============================================================
RRT_DECIMALS = 3          # RRT 保留 3 位小数
MASS_DECIMALS = 4         # 分子量保留 4 位小数
MAIN_RRT_DEFAULT = 1.000  # 默认主产物 RRT (round to RRT_DECIMALS)
DEFAULT_TOLERANCE = 0.05  # Da
VALID_COMBO_MODES = ("off", "single", "mixed", "aggressive")


# ============================================================
# 工具: 加载核心模块 + project.ini
# ============================================================
def _load_tof():
    """通过 importlib 加载 TOF-Impurity-v3.0.py (文件名含连字符).

    查找顺序:
        1. PyInstaller 临时目录 sys._MEIPASS/TOF-Impurity-v3.0.py
        2. exe 同级 TOF-Impurity-v3.0.py (允许用户覆盖)
        3. 源码同级 / 父目录 TOF-Impurity-v3.0.py (开发模式)
    """
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "TOF-Impurity-v3.0.py")
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).parent / "TOF-Impurity-v3.0.py")
    here = Path(__file__).resolve().parent
    candidates.extend([
        here / "TOF-Impurity-v3.0.py",
        here.parent / "TOF-Impurity-v3.0.py",
    ])
    for path in candidates:
        if path.exists():
            spec = importlib.util.spec_from_file_location("tof_main", str(path))
            mod = importlib.util.module_from_spec(spec)
            sys.modules["tof_main"] = mod
            spec.loader.exec_module(mod)
            return mod
    raise FileNotFoundError(
        f"找不到 TOF-Impurity-v3.0.py (尝试过: {[str(p) for p in candidates]})")


def _app_dir() -> Path:
    """程序所在目录: exe 同级 (frozen) 或脚本同级 (源码)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


def _load_project(project_dir: Path) -> dict:
    """读取 <project_dir>/project.ini, 返回配置 dict.

    必填: sequence 或 theoretical_mass (二选一)
    可选: tolerance_da, combo_mode, use_unimod, main_rrt
    """
    ini_path = project_dir / "project.ini"
    if not ini_path.is_file():
        raise SystemExit(
            f"找不到项目配置: {ini_path}\n"
            f"提示: 从 projects/_template/ 复制 project.ini 修改")

    cp = configparser.ConfigParser()
    try:
        # 用 utf-8-sig 自动处理 Windows 记事本的 BOM
        cp.read(ini_path, encoding="utf-8-sig")
    except configparser.MissingSectionHeaderError as e:
        raise SystemExit(
            f"project.ini 缺少 [project] 段: {ini_path}\n"
            f"提示: 模板见 projects/_template/project.ini\n"
            f"      原错误: {e}") from None
    except configparser.Error as e:
        raise SystemExit(f"project.ini 解析失败: {ini_path}\n  {e}") from None

    if "project" not in cp:
        raise SystemExit(
            f"project.ini 缺少 [project] 段: {ini_path}\n"
            f"提示: 模板见 projects/_template/project.ini")

    section = cp["project"]
    sequence = section.get("sequence", "").strip() or None
    theo_mass = section.getfloat("theoretical_mass", None)
    if not sequence and theo_mass is None:
        raise SystemExit(
            f"project.ini 必须提供 sequence 或 theoretical_mass 之一:\n  {ini_path}")

    combo_mode = section.get("combo_mode", "single").strip().lower()
    if combo_mode not in VALID_COMBO_MODES:
        raise SystemExit(
            f"combo_mode 必须是 {VALID_COMBO_MODES} 之一, 当前: {combo_mode}")

    return {
        "sequence": sequence,
        "theoretical_mass": theo_mass,
        "tolerance_da": section.getfloat("tolerance_da", DEFAULT_TOLERANCE),
        "combo_mode": combo_mode,
        "use_unimod": section.getboolean("use_unimod", False),
        "main_rrt": section.getfloat("main_rrt", MAIN_RRT_DEFAULT),
    }


# ============================================================
# Pass 1: draft (CSV/XLSX → draft.xlsx)
# ============================================================
def _read_peaks_input(path: Path) -> dict:
    """读 peaks.xlsx 或 peaks.csv, 返回 {rrt: [signal_dicts]} 字典.

    输入列固定 4 列: rrt, uv_pct, mz, charge (第 1 行为表头).
    RRT 统一 round 到 RRT_DECIMALS 位小数后再分组.
    无效行 (None / 非数字) 跳过, 打印警告.
    """
    peaks = defaultdict(list)
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(path, data_only=True)
        ws = wb.active
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row[0] is None:
                continue
            try:
                rrt = round(float(row[0]), RRT_DECIMALS)
                uv_pct = float(row[1])
                mz = float(row[2])
                charge = int(row[3])
                peaks[rrt].append({
                    "uv_pct": uv_pct, "mz": mz, "charge": charge,
                })
            except (TypeError, ValueError) as e:
                print(f"警告: 跳过无效行 {row}: {e}")
    else:
        # CSV (或任何非 xlsx 后缀)
        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    rrt = round(float(row["rrt"].strip()), RRT_DECIMALS)
                    peaks[rrt].append({
                        "uv_pct": float(row["uv_pct"].strip()),
                        "mz": float(row["mz"].strip()),
                        "charge": int(row["charge"].strip()),
                    })
                except (KeyError, TypeError, ValueError) as e:
                    print(f"警告: 跳过无效行 {row}: {e}")
    return dict(peaks)


def cmd_draft_project(project_dir: Path, cfg: dict,
                      in_path: Path, xlsx_path: Path):
    """Pass 1: peaks.xlsx (或 peaks.csv) → draft.xlsx (含确认列, 数字格式)."""
    tof = _load_tof()

    # 解析理论质量 / 序列
    if cfg["sequence"]:
        _, theo_mass = tof.sequence_mass(cfg["sequence"])
        sequence = cfg["sequence"]
    else:
        theo_mass = cfg["theoretical_mass"]
        sequence = None

    # 读输入 (xlsx 或 csv, 按扩展名自动选)
    peaks = _read_peaks_input(in_path)
    if not peaks:
        raise SystemExit(f"输入文件无有效数据: {in_path}")

    # 写 Excel
    wb = Workbook()
    ws = wb.active
    ws.title = "draft"

    headers = ["rrt", "uv_pct", "mz", "charge",
               "candidate", "category", "mass_delta", "deviation",
               "matched", "确认", "备注"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)

    row_count = 0
    for rrt in sorted(peaks.keys()):
        signals = peaks[rrt]
        for sig in signals:
            result = tof.analyze(
                theoretical_mass=theo_mass,
                observed_mz=sig["mz"],
                charge=sig["charge"],
                tolerance_da=cfg["tolerance_da"],
                sequence=sequence,
                combo_mode=cfg["combo_mode"],
                use_unimod=cfg["use_unimod"],
            )
            matched = result.matched()
            if not matched:
                ws.append([rrt, sig["uv_pct"], sig["mz"], sig["charge"],
                           "(无匹配)", "", "", "", "", False, ""])
                row_count += 1
                continue
            for c in matched:
                ws.append([rrt, sig["uv_pct"], sig["mz"], sig["charge"],
                           c.name, c.category, c.mass_delta, c.deviation,
                           "✓", False, ""])
                row_count += 1

    # 数字格式 (底层值仍是 float 全精度, 显示层格式化)
    if row_count > 0:
        rrt_fmt = f"0.{'0' * RRT_DECIMALS}"
        mass_fmt = f"0.{'0' * MASS_DECIMALS}"
        for row in ws.iter_rows(min_row=2, max_row=row_count + 1):
            row[0].number_format = rrt_fmt   # rrt
            row[1].number_format = "0.00"    # uv_pct
            row[2].number_format = "0.0000"  # mz
            row[3].number_format = "0"       # charge
            row[6].number_format = mass_fmt  # mass_delta
            row[7].number_format = "0.0000"  # deviation

    # 确认列下拉验证
    if row_count > 0:
        dv = DataValidation(type="list", formula1='"TRUE,FALSE"', allow_blank=True)
        dv.error = "请选择 TRUE 或 FALSE"
        dv.errorTitle = "无效输入"
        dv.prompt = "TRUE = 保留候选, FALSE = 排除, 空 = 默认排除"
        dv.promptTitle = "确认候选"
        ws.add_data_validation(dv)
        dv.add(f"J2:J{row_count + 1}")

    # 列宽
    for col in ws.columns:
        max_len = max((len(str(c.value)) for c in col if c.value is not None), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 40)

    wb.save(xlsx_path)
    print(f"[OK] draft: {row_count} 候选 / {len(peaks)} 峰")
    print(f"     输出: {xlsx_path}")


# ============================================================
# Pass 2: finalize (draft.xlsx → final.xlsx + final.md)
# ============================================================
def _format_candidate(name: str, mass) -> str:
    """+Name (mass.xxxx), 4 位小数.

    避免组合候选名已带 + 时出现双加号.
    mass 可为 None (来自 draft 的空 cell), 此时显示 (—).
    """
    prefix = "" if name.startswith("+") else "+"
    if mass is None:
        return f"{prefix}{name} (—)"
    return f"{prefix}{name} ({mass:.{MASS_DECIMALS}f})"


def cmd_finalize_project(project_dir: Path, cfg: dict,
                         xlsx_path: Path, out_xlsx: Path, out_md: Path):
    """Pass 2: draft.xlsx → final.xlsx + final.md (按 RRT 合并, 含汇总块)."""
    tof = _load_tof()

    if cfg["sequence"]:
        _, theo_mass = tof.sequence_mass(cfg["sequence"])
    else:
        theo_mass = cfg["theoretical_mass"]

    # 从核心模块导入 PROTON 质量, 避免硬编码导致 isomer 检测漂移
    PROTON = tof.PROTON_MASS

    wb = load_workbook(xlsx_path)
    ws = wb.active

    # 按 RRT 分组 (round 一致), 记录 CSV 信号顺序 (mz, charge) 和每个信号对应的候选
    peaks = defaultdict(lambda: {
        "uv_pct": None,
        "signals": [],          # [(mz, charge), ...] 按 CSV 顺序
        "signal_cands": {},     # (mz, charge) -> [candidate dicts]
    })
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0] is None:
            continue
        rrt = round(float(row[0]), RRT_DECIMALS)
        uv_pct, mz, charge = row[1], row[2], row[3]
        name, cat, mass_delta, deviation = row[4], row[5], row[6], row[7]
        matched, confirm, note = row[8], row[9], row[10]

        peaks[rrt]["uv_pct"] = uv_pct
        if mz is None or charge is None:
            continue
        key = (float(mz), int(charge))
        if key not in peaks[rrt]["signal_cands"]:
            peaks[rrt]["signals"].append(key)
        if name and name != "(无匹配)":
            is_confirmed = confirm in (True, "TRUE", "true", 1, "1")
            peaks[rrt]["signal_cands"].setdefault(key, []).append({
                "name": name,
                "mass": mass_delta,
                "confirmed": is_confirmed,
            })

    # 同一信号内按 name 去重
    for info in peaks.values():
        for key in info["signal_cands"]:
            seen = set()
            unique = []
            for c in info["signal_cands"][key]:
                if c["name"] not in seen:
                    seen.add(c["name"])
                    unique.append(c)
            info["signal_cands"][key] = unique

    # 主峰识别: RRT 严格等于 main_rrt (round 后), project.ini 可覆盖
    main_rrt_target = round(cfg["main_rrt"], RRT_DECIMALS)
    main_rrt = None
    for rrt in peaks.keys():
        if round(float(rrt), RRT_DECIMALS) == main_rrt_target:
            main_rrt = rrt
            break

    def signal_is_isomer(mz, charge):
        sig_mass = (mz - PROTON) * charge
        return abs(sig_mass - theo_mass) <= cfg["tolerance_da"]

    def format_analysis(info, rrt):
        # M 峰: 只写 M, 不展开杂质
        if main_rrt is not None and round(float(rrt), RRT_DECIMALS) == main_rrt_target:
            return "M"
        # 按 CSV 信号顺序构建 parts
        parts = []
        for mz, charge in info["signals"]:
            if signal_is_isomer(mz, charge):
                parts.append("isomer")
            else:
                for c in info["signal_cands"].get((mz, charge), []):
                    s = _format_candidate(c["name"], c["mass"])
                    if c["confirmed"]:
                        s += " ✓"
                    parts.append(s)
        return "; ".join(parts) if parts else "(无候选)"

    # 按 RRT 数值升序排序
    sorted_peaks = sorted(peaks.items(), key=lambda kv: float(kv[0]))

    # ---- 写 final.xlsx (3 列) ----
    wb_out = Workbook()
    ws_out = wb_out.active
    ws_out.title = "final"
    ws_out.append(["RRT", "UV%", "杂质解析"])
    for cell in ws_out[1]:
        cell.font = Font(bold=True)

    for rrt, info in sorted_peaks:
        ws_out.append([rrt, info["uv_pct"], format_analysis(info, rrt)])

    # xlsx 数字格式
    rrt_fmt = f"0.{'0' * RRT_DECIMALS}"
    for row in ws_out.iter_rows(min_row=2, max_row=ws_out.max_row):
        row[0].number_format = rrt_fmt
        row[1].number_format = "0.00"

    for col in ws_out.columns:
        max_len = max((len(str(c.value)) for c in col if c.value is not None), default=10)
        ws_out.column_dimensions[col[0].column_letter].width = min(max_len + 2, 80)

    wb_out.save(out_xlsx)

    # ---- 汇总数据 (供 final.md 顶部块) ----
    main_uv = peaks[main_rrt]["uv_pct"] if main_rrt is not None else None
    main_purity = f"{main_uv:.2f}%" if main_uv is not None else "未识别"
    impurity_count = sum(
        1 for rrt, info in peaks.items()
        if (rrt != main_rrt or main_rrt is None)
        and format_analysis(info, rrt) not in ("M", "(无候选)")
    )
    isomer_count = sum(
        1 for rrt, info in peaks.items()
        if rrt != main_rrt
        and any(signal_is_isomer(mz, ch) for mz, ch in info["signals"])
    )
    total_cands = sum(
        len(cs) for info in peaks.values() for cs in info["signal_cands"].values()
    )
    total_confirmed = sum(
        1 for info in peaks.values()
        for cs in info["signal_cands"].values()
        for c in cs if c["confirmed"]
    )

    # 实测主产物质量: 主峰最强信号 (CSV 第 1 行) 反算
    measured_mass = None
    measured_str = "N/A"
    delta_str = "N/A"
    if main_rrt is not None and peaks[main_rrt]["signals"]:
        strongest_mz, strongest_ch = peaks[main_rrt]["signals"][0]
        measured_mass = (strongest_mz - PROTON) * strongest_ch
        measured_str = (
            f"{measured_mass:.{MASS_DECIMALS}f} Da "
            f"(主峰最强信号 m/z={strongest_mz:.{MASS_DECIMALS}f}, z={strongest_ch})"
        )
        delta_str = f"{measured_mass - theo_mass:+.{MASS_DECIMALS}f} Da"

    # ---- 写 final.md ----
    md = []
    md.append("# 多肽粗肽杂质解析报告")
    md.append("")
    md.append("## 汇总")
    md.append("")
    if main_rrt is not None:
        md.append(f"- **主产物 RRT**: {float(main_rrt):.{RRT_DECIMALS}f}")
    else:
        md.append(f"- **主产物 RRT**: 未识别 (找不到 RRT=={main_rrt_target:.{RRT_DECIMALS}f} 的峰)")
    md.append(f"- **主产物纯度 (UV%)**: {main_purity}")
    md.append(f"- **理论质量 (Da)**: {theo_mass:.{MASS_DECIMALS}f}")
    md.append(f"- **实测主产物质量**: {measured_str}")
    md.append(f"- **质量偏差 (实测-理论)**: {delta_str}")
    md.append(f"- **杂质峰数 (非主峰, 有候选)**: {impurity_count}")
    md.append(f"- **isomer 峰数 (mass==主产物)**: {isomer_count}")
    md.append(f"- **解析候选总数**: {total_cands}")
    md.append(f"- **已确认候选数**: {total_confirmed}")
    md.append("")
    md.append(f"## 详细杂质列表 (RRT 升序, 分子量 4 位小数)")
    md.append("")
    md.append("| RRT | UV% | 杂质解析 |")
    md.append("|---:|---:|---|")
    for rrt, info in sorted_peaks:
        md.append(f"| {float(rrt):.{RRT_DECIMALS}f} "
                  f"| {info['uv_pct']:.2f} "
                  f"| {format_analysis(info, rrt)} |")

    with open(out_md, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    main_label = (f"主峰=RRT={float(main_rrt):.{RRT_DECIMALS}f}"
                  if main_rrt is not None
                  else f"未识别主峰 (target={main_rrt_target:.{RRT_DECIMALS}f})")
    print(f"[OK] final.xlsx: {len(peaks)} 峰 / {total_cands} 候选 / "
          f"{total_confirmed} 确认 / {main_label}")
    print(f"     final.md:   {len(peaks)} 峰 + 汇总块")
    print(f"     输出: {out_xlsx}, {out_md}")


# ============================================================
# 顶层: run <project_dir>
# ============================================================
def cmd_run(project_dir_arg: str, args):
    """peak_analyze run <project_dir> [--draft|--finalize|--all]"""
    project_dir = Path(project_dir_arg).resolve()
    if not project_dir.is_dir():
        raise SystemExit(f"项目目录不存在: {project_dir}")

    cfg = _load_project(project_dir)
    # 输入文件: 优先 peaks.xlsx, 退而其次 peaks.csv
    peaks_xlsx = project_dir / "peaks.xlsx"
    peaks_csv = project_dir / "peaks.csv"
    if peaks_xlsx.is_file():
        peaks_path = peaks_xlsx
    elif peaks_csv.is_file():
        peaks_path = peaks_csv
    else:
        raise SystemExit(
            f"找不到 peaks.xlsx 或 peaks.csv: {project_dir}\n"
            f"提示: 在 {project_dir} 放 peaks.xlsx (推荐) 或 peaks.csv (4 列: rrt, uv_pct, mz, charge)")

    draft_xlsx = project_dir / "peaks_draft.xlsx"
    final_xlsx = project_dir / "peaks_final.xlsx"
    final_md = project_dir / "peaks_final.md"

    # 决定动作
    if args.all:
        do_draft, do_finalize = True, True
    elif args.draft:
        do_draft, do_finalize = True, False
    elif args.finalize:
        do_draft, do_finalize = False, True
    else:
        # 智能: 根据 mtime 判断
        peaks_mtime = peaks_path.stat().st_mtime
        draft_mtime = draft_xlsx.stat().st_mtime if draft_xlsx.exists() else 0
        final_mtime = final_xlsx.stat().st_mtime if final_xlsx.exists() else 0
        do_draft = draft_mtime < peaks_mtime
        do_finalize = (not do_draft) and (final_mtime < draft_mtime)

    if do_draft:
        print(f"--- Pass 1: draft ({peaks_path.name} → {draft_xlsx.name}) ---")
        cmd_draft_project(project_dir, cfg, peaks_path, draft_xlsx)
        # draft 跑完后, finalize 必然过期, 智能模式下追加跑
        if not (args.draft or args.finalize or args.all):
            do_finalize = True

    if do_finalize:
        if not draft_xlsx.is_file():
            raise SystemExit(f"找不到 {draft_xlsx}, 请先跑 draft")
        print(f"--- Pass 2: finalize ({draft_xlsx.name} → "
              f"{final_xlsx.name} + .md) ---")
        cmd_finalize_project(project_dir, cfg, draft_xlsx, final_xlsx, final_md)
        print(f"\n[完成] 周报用: {final_md}")

    if not do_draft and not do_finalize:
        print("已是最新: 无需重跑.")
        print(f"  peaks.csv         {csv_path.stat().st_mtime:.0f}")
        print(f"  peaks_draft.xlsx  {draft_xlsx.stat().st_mtime:.0f}")
        print(f"  peaks_final.xlsx  {final_xlsx.stat().st_mtime:.0f}")


# ============================================================
# 旧 CLI 兼容: peak_analyze draft|finalize
# ============================================================
def _legacy_cfg_from_draft_args(args) -> dict:
    return {
        "sequence": args.sequence,
        "theoretical_mass": args.theoretical_mass,
        "tolerance_da": args.tolerance,
        "combo_mode": args.combo_mode,
        "use_unimod": args.use_unimod,
        "main_rrt": MAIN_RRT_DEFAULT,
    }


def _legacy_cfg_from_finalize_args(args, theo_mass: float) -> dict:
    return {
        "sequence": args.sequence,
        "theoretical_mass": theo_mass,
        "tolerance_da": args.tolerance,
        "combo_mode": "single",
        "use_unimod": False,
        "main_rrt": MAIN_RRT_DEFAULT,
    }


def cmd_draft_legacy(args):
    """旧 CLI: peak_analyze draft --in ... --out ... --sequence ..."""
    if not args.sequence and args.theoretical_mass is None:
        raise SystemExit("必须提供 --sequence 或 --theoretical-mass 之一")
    in_csv = Path(args.in_csv) if args.in_csv else _app_dir() / "peaks.csv"
    out_xlsx = Path(args.out) if args.out else in_csv.with_name(in_csv.stem + "_draft.xlsx")
    cfg = _legacy_cfg_from_draft_args(args)
    cmd_draft_project(_app_dir(), cfg, in_csv, out_xlsx)


def cmd_finalize_legacy(args):
    """旧 CLI: peak_analyze finalize --in ... --out ... --sequence ..."""
    if not args.sequence and args.theoretical_mass is None:
        raise SystemExit("必须提供 --sequence 或 --theoretical-mass 之一")
    tof = _load_tof()
    if args.sequence:
        _, theo_mass = tof.sequence_mass(args.sequence)
    else:
        theo_mass = args.theoretical_mass
    in_xlsx = Path(args.in_xlsx) if args.in_xlsx else _app_dir() / "peaks_draft.xlsx"
    out_xlsx = Path(args.out_xlsx) if args.out_xlsx else in_xlsx.with_name(
        in_xlsx.stem.replace("_draft", "_final") + ".xlsx"
    )
    out_md = Path(args.out_md) if args.out_md else out_xlsx.with_suffix(".md")
    cfg = _legacy_cfg_from_finalize_args(args, theo_mass)
    cmd_finalize_project(_app_dir(), cfg, in_xlsx, out_xlsx, out_md)


# ============================================================
# CLI 入口
# ============================================================
def main():
    if len(sys.argv) < 2:
        print("用法:")
        print("  peak_analyze run <project_dir> [--draft|--finalize|--all]")
        print("  peak_analyze draft   [options]   (旧 CLI, 兼容)")
        print("  peak_analyze finalize [options]  (旧 CLI, 兼容)")
        sys.exit(1)

    sub = sys.argv[1]
    rest = sys.argv[2:]

    if sub == "run":
        p = argparse.ArgumentParser(
            description="peak_analyze run <project_dir>: 一键处理")
        p.add_argument("project_dir", help="项目目录 (含 project.ini 和 peaks.csv)")
        p.add_argument("--draft", action="store_true", help="强制只跑 draft")
        p.add_argument("--finalize", action="store_true", help="强制只跑 finalize")
        p.add_argument("--all", action="store_true", help="draft + finalize (无论新旧)")
        args = p.parse_args(rest)
        cmd_run(args.project_dir, args)

    elif sub == "draft":
        p = argparse.ArgumentParser(
            description="peak_analyze draft (旧 CLI, 兼容)")
        p.add_argument("--in", dest="in_csv", help="输入 CSV 路径")
        p.add_argument("--out", help="输出 draft.xlsx 路径")
        p.add_argument("--sequence", help="母肽序列")
        p.add_argument("--theoretical-mass", type=float, help="理论分子量 (Da)")
        p.add_argument("--tolerance", type=float, default=DEFAULT_TOLERANCE)
        p.add_argument("--combo-mode", default="single", choices=list(VALID_COMBO_MODES))
        p.add_argument("--use-unimod", action="store_true")
        args = p.parse_args(rest)
        cmd_draft_legacy(args)

    elif sub == "finalize":
        p = argparse.ArgumentParser(
            description="peak_analyze finalize (旧 CLI, 兼容)")
        p.add_argument("--in", dest="in_xlsx", help="输入 draft.xlsx 路径")
        p.add_argument("--out", dest="out_xlsx", help="输出 final.xlsx 路径")
        p.add_argument("--md", dest="out_md", help="输出 final.md 路径")
        p.add_argument("--sequence", help="母肽序列")
        p.add_argument("--theoretical-mass", type=float, help="理论分子量 (Da)")
        p.add_argument("--tolerance", type=float, default=DEFAULT_TOLERANCE)
        args = p.parse_args(rest)
        cmd_finalize_legacy(args)

    else:
        print(f"未知子命令: {sub}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
