"""TOF-Impurity 性能基准 (Phase 0 安全网).

用法:
    python scripts/benchmark.py                 # 打印 JSON
    python scripts/benchmark.py --save docs/benchmarks/v7.0.json
    python scripts/benchmark.py --baseline docs/benchmarks/v7.0.json

只依赖标准库. 时间单位 ms.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof import __version__  # noqa: E402
from tof.analyze import analyze  # noqa: E402
from tof.importers import batch_analyze  # noqa: E402
from tof.parse import parse_complex_sequence  # noqa: E402
from tof.sequence import sequence_mass  # noqa: E402
from tof.spps import spps_cycles  # noqa: E402

FULL = ("Fmoc-Lys(ivDde)-Gly-Gly-Gly-Ser-Ser-Ser-Ala-Leu-Leu-Arg-Arg-"
        "Arg-His-Tyr-Tyr-Tyr-Asn-Trp-Thr-Gln-Pro-NH2")


def _median_ms(fn, *, repeat: int, warmup: int = 1) -> float:
    for _ in range(warmup):
        fn()
    samples = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - t0) * 1000)
    return round(statistics.median(samples), 3)


def _import_time_ms() -> float:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    t0 = time.perf_counter()
    subprocess.run([sys.executable, "-c", "import tof"],
                   cwd=str(ROOT), env=env, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return round((time.perf_counter() - t0) * 1000, 3)


def _gui_app_ms() -> float:
    """创建 + update + 销毁主窗口 (需要 Tk; 失败则返回 -1)."""
    try:
        from tof.gui import App
    except Exception:
        return -1.0

    def once() -> None:
        app = App()
        try:
            app.withdraw()
            app.update_idletasks()
        finally:
            app.destroy()

    try:
        return _median_ms(once, repeat=3, warmup=1)
    except Exception:
        return -1.0


def _case_default():
    seq = "H-Ala-Lys-Cys-OH"
    theo = parse_complex_sequence(seq).total_mass
    return analyze(theo, theo + 100.05246 + 1.007276, 1, tolerance_da=0.05,
                   sequence=seq, search_aa_loss=True, search_byproduct=True)


def _case_k2m2():
    theo = parse_complex_sequence(FULL).total_mass
    return analyze(theo, theo - 206.13076 + 1.007276, 1, tolerance_da=0.05,
                   sequence=FULL, search_aa_loss=True, aa_loss_count=2,
                   aa_loss_mode="subset", search_byproduct=True,
                   byproduct_max_count=2)


def _case_truncation():
    theo = parse_complex_sequence(FULL).total_mass
    return analyze(theo, theo - 556.29384 + 1.007276, 1, tolerance_da=0.05,
                   sequence=FULL, search_aa_loss=True, aa_loss_count=3,
                   aa_loss_mode="truncation", search_byproduct=True,
                   byproduct_max_count=2)


def _case_spps():
    return spps_cycles("H-Gly-Ala-Gly-Ala-Gly-Ala-Gly-Ala-Gly-Ala-Gly-Ala-OH")


def _case_batch():
    theo = parse_complex_sequence("Fmoc-Ala-Lys(ivDde)-OH").total_mass
    mz = (theo - 206.13076) + 1.007276
    rows = [{"sequence": "Fmoc-Ala-Lys(ivDde)-OH",
             "mz": f"{mz:.4f}", "charge": "1"}] * 10
    defaults = {
        "tolerance_da": 0.05,
        "search_aa_loss": True, "aa_loss_count": 1,
        "aa_loss_mode": "subset",
        "search_aa_insertion": False,
        "search_byproduct": True, "byproduct_max_count": 1,
    }
    return batch_analyze(rows, defaults=defaults)


def run() -> dict:
    _, gag_mass = sequence_mass("GAG")
    default_r = _case_default()
    k2m2_r = _case_k2m2()
    trunc_r = _case_truncation()
    spps_r = _case_spps()
    batch_r, failures = _case_batch()

    return {
        "version": __version__,
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "timings_ms": {
            "import_tof": _import_time_ms(),
            "gui_app_create_destroy": _gui_app_ms(),
            "analyze_default": _median_ms(_case_default, repeat=20),
            "analyze_k2m2_subset": _median_ms(_case_k2m2, repeat=5),
            "analyze_k3m2_truncation": _median_ms(_case_truncation, repeat=10),
            "spps_12_residues": _median_ms(_case_spps, repeat=30),
            "batch_10_rows": _median_ms(_case_batch, repeat=5),
        },
        "counts": {
            "default_candidates": len(default_r.candidates),
            "default_matched": default_r.matched_count,
            "k2m2_candidates": len(k2m2_r.candidates),
            "k2m2_matched": k2m2_r.matched_count,
            "k3m2_truncation_matched": trunc_r.matched_count,
            "spps_cycles": len(spps_r.cycles),
            "batch_rows": len(batch_r),
            "batch_failures": len(failures),
            "gag_mass": round(gag_mass, 4),
        },
    }


def _print_comparison(current: dict, baseline: dict) -> None:
    print("\n相对基线:")
    base_t = baseline.get("timings_ms", {})
    cur_t = current.get("timings_ms", {})
    for key, cur in cur_t.items():
        base = base_t.get(key)
        if not base or base < 0 or cur < 0:
            print(f"  {key:28s} {cur:>9.3f} ms  (无基线)")
            continue
        print(f"  {key:28s} {cur:>9.3f} ms  baseline {base:>9.3f}  "
              f"x{cur / base:.2f}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--save", type=Path, default=None,
                    help="把当前结果写入 JSON")
    ap.add_argument("--baseline", type=Path, default=None,
                    help="与已有 JSON 对比")
    args = ap.parse_args()

    current = run()
    text = json.dumps(current, ensure_ascii=False, indent=2)
    print(text)
    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(text + "\n", encoding="utf-8")
        print(f"\n已保存: {args.save}")
    if args.baseline:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        _print_comparison(current, baseline)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
