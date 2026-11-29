"""交互式 CLI: 输入提示 + 主循环.

公开 API: ``main``.

v4.2 改动:
- CLI 循环支持状态继承: 选 "继续解析下一个杂质? [Y]" 后, 只重问 m/z 和电荷数,
  sequence / tolerance / combo_mode / use_unimod 全部沿用上次的设置.
- 导出数据? 改为只在 "不继续" 时询问.
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Tuple  # noqa: F401 (Tuple 用于 SessionState)

try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except AttributeError:
    # Python < 3.7 没有 reconfigure, Windows 上 legacy encoding 也行
    pass

from .analyze import analyze, AnalysisResult
from .composition import parse_composition
from .input_resolver import resolve_sequence_or_mass
from .parse import print_parse_details
from .report import export_to_csv, export_to_json, print_report


# v4.2: 跨迭代保留的解析状态
@dataclass
class SessionState:
    """一次会话 (多个杂质) 共享的解析参数."""
    theoretical_mass: Optional[float] = None
    sequence: str = ""
    tolerance_da: float = 0.05
    tolerance_ppm: Optional[float] = None
    # v4.9: 3 个组合搜索 flag + 3 个参数 (替代 v4.8 7 flag)
    combo_flags: Tuple[bool, bool, bool] = (True, False, True)
    aa_loss_count: int = 1
    aa_loss_mode: str = "subset"
    aa_insertion_count: int = 1
    aa_insertion_mode: str = "positional"  # v8.3 positional | count
    search_side_chain_loss: bool = False   # v8.3 侧链片段缺失
    search_cross_combo: bool = False       # v8.3 联合组合
    byproduct_max_count: int = 1
    use_unimod: bool = False
    custom_composition: str = ""   # v8.3 自定义组合
    last_charge: int = 1
    last_mz: float = 0.0
    # v4.8 兼容 (旧调用方仍可能用 search_flags / loss_count 等; alias 到新字段)
    @property
    def search_flags(self) -> Tuple[bool, bool, bool, bool, bool, bool, bool]:
        """v4.8 兼容: 把 v4.9 combo_flags 展开成 7 个旧 flag (默认全 False)."""
        aa_loss, aa_ins, by = self.combo_flags
        return (
            by,        # single_aa_mod: 副产物覆盖了
            False,     # peptide_mod: v7.0 已删除 (K/I 覆盖)
            by,        # multi_mod_k2: 副产物覆盖
            aa_loss,   # two_aa: 氨基酸缺失 subset 覆盖
            by,        # multi_mod_k3: 副产物覆盖
            False,     # peptide_two_mods: v7.0 已删除
            aa_loss,   # multi_loss: 氨基酸缺失覆盖
        )

    @property
    def loss_count(self) -> Optional[int]:
        return self.aa_loss_count if self.combo_flags[0] else None

    @property
    def loss_mode(self) -> Optional[str]:
        return self.aa_loss_mode if self.combo_flags[0] else None

    @property
    def mod_count(self) -> Optional[int]:
        return self.byproduct_max_count if self.combo_flags[0] and self.combo_flags[2] else 0


def _input_float(prompt: str, default: Optional[float] = None,
                 required: bool = True) -> float:
    while True:
        raw = input(prompt).strip()
        if raw == "":
            if default is not None:
                return default
            if required:
                print("  不能为空。")
                continue
            return None  # type: ignore
        try:
            return float(raw)
        except ValueError:
            print("  输入无效, 请输入数字。")


def _input_int(prompt: str, default: Optional[int] = None) -> int:
    while True:
        raw = input(prompt).strip()
        if raw == "":
            if default is not None:
                return default
            print("  不能为空。")
            continue
        try:
            return int(raw)
        except ValueError:
            print("  输入无效, 请输入整数。")


def _input_yes_no(prompt: str, default: bool = True) -> bool:
    raw = input(prompt).strip().lower()
    if raw == "":
        return default
    return raw in ("y", "yes", "是", "1", "true")


def _input_seq_or_mass() -> Tuple[float, str]:
    """提示输入序列或分子量. 返回 (mass, sequence_or_empty)."""
    while True:
        raw = input("\n请输入序列 (一/三字母) 或理论分子量 (Da): ").strip()
        try:
            resolved = resolve_sequence_or_mass(raw)
        except ValueError as e:
            print(f"  {e}, 请重新输入。")
            continue
        if resolved.complex_sequence is not None:
            print("  识别为复杂序列:")
            print_parse_details(resolved.complex_sequence)
        elif resolved.sequence:
            print(f"  识别为序列: {resolved.sequence} → 分子量 {resolved.mass:.4f} Da")
        return resolved.mass, resolved.sequence


def _prompt_first_iteration(state: SessionState) -> None:
    """首次输入: 序列 + m/z + 电荷 + 容差 + 组合 + Unimod 全套."""
    theoretical_mass, sequence = _input_seq_or_mass()
    state.theoretical_mass = theoretical_mass
    state.sequence = sequence

    state.last_mz = _input_float("实测 m/z: ")
    state.last_charge = _input_int("电荷数 (正整数或负整数) [默认 1]: ", default=1)
    state.tolerance_da = _input_float(
        "容差 (Da) [默认 0.0500]: ", default=state.tolerance_da)

    tol_ppm_raw = input("容差 (ppm) [可选, 直接回车跳过]: ").strip()
    state.tolerance_ppm = float(tol_ppm_raw) if tol_ppm_raw else None

    combo_raw = input(
        "组合模式 (off/single/mixed/aggressive) [默认 single]: ").strip().lower()
    # v4.9: 兼容旧字符串 → 翻译成 3 个 flag (single 默认勾 ☑氨基酸缺失 + ☑副产物叠加)
    combo_map_v4_9 = {
        "off": (False, False, False),
        "single": (True, False, True),       # ☑loss + ☑byproduct
        "mixed": (True, True, True),         # ☑loss + ☑insertion + ☑byproduct
        "aggressive": (True, True, True),
        "multi_loss": (True, False, False),
    }
    state.combo_flags = combo_map_v4_9.get(combo_raw, state.combo_flags)
    if combo_raw and combo_raw not in combo_map_v4_9:
        print(f"  无效输入 '{combo_raw}', 使用默认")

    state.aa_insertion_mode = ("count" if _input_yes_no(
        "重复插入 (按计数, 如 +6Glu)? [y/N]: ", default=False)
        else "positional")
    state.search_side_chain_loss = _input_yes_no(
        "侧链片段缺失 (C20/AEEA/gGlu)? [y/N]: ", default=False)
    state.search_cross_combo = _input_yes_no(
        "联合组合 (缺失+重复插入+修饰)? [y/N]: ", default=False)
    custom = input("自定义组合 (如 -C20-Glu-Glu +6Glu +Ac) [回车跳过]: ").strip()
    if custom:
        try:
            parse_composition(custom)
        except ValueError as e:
            print(f"  自定义组合无效: {e}; 已忽略。")
            custom = ""
    state.custom_composition = custom

    state.use_unimod = _input_yes_no(
        "启用 Unimod 全量修饰库 (需 data/unimod.db)? [y/N]: ", default=False)


def _prompt_next_iteration(state: SessionState) -> None:
    """v4.2 后续迭代: 只重问 m/z + 电荷, 其他沿用 state."""
    state.last_mz = _input_float("实测 m/z: ")
    state.last_charge = _input_int(
        f"电荷数 [默认 {state.last_charge}]: ", default=state.last_charge)


def _run_analysis(state: SessionState) -> AnalysisResult:
    """跑 analyze + 打印结果, 返回 AnalysisResult 供可能的导出用."""
    assert state.theoretical_mass is not None
    print("\n正在分析...")
    t0 = time.time()
    result = analyze(
        theoretical_mass=state.theoretical_mass,
        observed_mz=state.last_mz,
        charge=state.last_charge,
        tolerance_da=state.tolerance_da,
        tolerance_ppm=state.tolerance_ppm,
        sequence=state.sequence or None,
        search_aa_loss=state.combo_flags[0],
        aa_loss_count=state.aa_loss_count,
        aa_loss_mode=state.aa_loss_mode,
        search_aa_insertion=state.combo_flags[1],
        aa_insertion_count=state.aa_insertion_count,
        aa_insertion_mode=state.aa_insertion_mode,
        search_byproduct=state.combo_flags[2],
        byproduct_max_count=state.byproduct_max_count,
        search_side_chain_loss=state.search_side_chain_loss,
        search_cross_combo=state.search_cross_combo,
        custom_composition=state.custom_composition or None,
        use_unimod=state.use_unimod,
    )
    elapsed = time.time() - t0
    print(f"  分析耗时: {elapsed:.4f} 秒, 共 {len(result.candidates)} 个候选")
    print_report(result)
    return result


def _prompt_export(last_result: AnalysisResult) -> None:
    """问是否导出最近一次结果."""
    if not _input_yes_no("导出数据? [y/N]: ", default=False):
        return
    fmt = input("格式 [csv/json, 默认 csv]: ").strip().lower()
    if fmt not in ("csv", "json"):
        fmt = "csv"
    default_name = f"impurity_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{fmt}"
    fname = input(f"文件名 [默认 {default_name}]: ").strip()
    if not fname:
        fname = default_name
    if fmt == "json":
        export_to_json(last_result, fname)
    else:
        export_to_csv(last_result, fname)


def main() -> None:
    """交互式主循环."""
    # 版本号从包级 __version__ 取 (避免循环 import)
    from . import __version__ as _version
    print("\n" + "=" * 60)
    print(" " * 15 + f"多肽质谱杂质解析工具 v{_version}")
    print("=" * 60)
    print("  - 输入序列或理论分子量")
    print("  - 输入实测 m/z 和电荷, 自动反推中性质量")
    print("  - 输出所有可能的杂质匹配, 按偏差排序")
    print("  - 解析后选 [Y] 可继续下一个杂质 (沿用 sequence/tolerance)")
    print("=" * 60)

    state = SessionState()
    last_result: Optional[AnalysisResult] = None
    first_iter = True

    while True:
        try:
            if first_iter:
                _prompt_first_iteration(state)
                first_iter = False
            else:
                _prompt_next_iteration(state)

            last_result = _run_analysis(state)

            if not _input_yes_no("\n继续解析下一个杂质? [Y/n]: ", default=True):
                # 不继续 → 问导出
                if last_result is not None:
                    _prompt_export(last_result)
                print("\n结束。")
                break
        except KeyboardInterrupt:
            print("\n\n用户中断, 退出。")
            break
        except Exception as e:
            print(f"\n错误: {type(e).__name__}: {e}")
            if not _input_yes_no("继续? [Y/n]: ", default=True):
                break


if __name__ == "__main__":
    main()