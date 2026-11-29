"""TOF-Impurity v9.0 — 多肽质谱杂质解析.

包结构:
    constants    — 物理常量 / 原子量
    residues     — AA 残基表 (inline + CSV override)
    modifications — 修饰 / N/C 端 / 侧链保护基
    data         — CSV 加载 + 同位素自检 (模块 import 时跑一次)
    sequence     — 序列 ↔ 分子量, m/z ↔ 中性质量
    parse        — 复杂序列解析 (N 端保护 / 侧链 / C 端酰胺)
    isotope      — 同位素包络顶点 (v9.0 新增)
    reverse      — FIO 反向解析 / 多峰匹配 (v9.0 新增)
    analyze      — 核心分析 (analyze + combo 候选生成)
    unimod       — Unimod 全量库适配 (可选)
    importers    — CSV 批量导入 (v4.5 新增)
    report       — 报告打印 / CSV / JSON 导出 / aligned_table
    spps         — SPPS 逐 cycle 精确分子量 (v5.3 新增)
    cli          — 交互式 main()
    gui          — Tkinter 单窗口 GUI
"""
# Import 顺序很关键: data 必须在 residues/modifications 之后(否则 inline 还未定义).
# analyze 必须最后.
from .constants import (
    ATOMIC,
    DEFAULT_TOLERANCE,
    ISOTOPE_TOL,
    PROTON_MASS,
    WATER_MASS,
)
from .residues import (
    AA_1TO3,
    AMINO_ACID_RESIDUE,
    NONSTD_RESIDUE,
)
from .modifications import (
    ALL_MODIFICATIONS,
    C_TERM_SUFFIXES,
    FREE_SIDE_CHAIN,
    MODIFICATIONS,
    MODIFICATION_APPLIES_TO,
    MODIFICATION_PRIORITY,
    N_TERM_PREFIXES,
    _SIDE_CHAIN_PROT_APPLIES_TO,
    _SIDE_CHAIN_PROT_GROUPS,
)
from .data import _DATA_LAYER_SOURCE, _init_data_layer
from .sequence import (
    _get_full_aa_dict,
    _normalize_sequence,
    clean_sequence,
    compute_neutral_mass,
    predict_mz,
    sequence_mass,
)
from .parse import (
    ComplexSequence,
    parse_complex_sequence,
    print_parse_details,
)
from .composition import (CompositionResult, CompositionTerm,
                          parse_composition)
from .model.sequence import SequenceModel, parse_sequence
from .input_resolver import ResolvedInput, resolve_sequence_or_mass
from .spps import (
    DEFAULT_SIDE_PROTECTION,
    SIDE_CHAIN_MODE_POST,
    SIDE_CHAIN_MODE_PRE,
    SIDE_CHAIN_MODE_STEPWISE,
    VALID_SIDE_CHAIN_MODES,
    SppsCycle,
    SppsParse,
    SppsResult,
    common_protections,
    export_spps_csv,
    format_sequence,
    has_side_protection,
    is_protection,
    known_protections,
    normalize_side_chain_mode,
    parse_spps,
    spps_cycles,
)
from .search.config import SearchConfig
from .analyze import (
    AnalysisResult,
    MatchCandidate,
    VALID_COMBO_MODES,
    _AA_VOCAB,
    _candidate_component_count,
    _gen_combo_insertion,
    _gen_combo_multi_loss,
    _gen_combo_multi_mod,
    _gen_combo_single_aa_mod,
    _gen_combo_two_aa,
    _modification_allowed,
    _split_sequence,
    _sequence_aa_set,
    analyze,
)
from .unimod import _ensure_unimod, _query_unimod
from .importers import DEFAULTS as IMPORT_DEFAULTS
from .importers import ImportRow, batch_analyze, parse_csv
from .report import (
    aligned_table,
    export_to_csv,
    export_to_csv_multi,
    export_to_json,
    export_to_json_multi,
    confidence_label,
    format_report,
    print_report,
    result_to_grouped_rows,
    result_to_rows,
)
from . import cli as cli  # re-export 整个 cli 模块 (让 `from tof import cli` 工作)
from .cli import SessionState

__all__ = [
    # constants
    "ATOMIC", "DEFAULT_TOLERANCE", "ISOTOPE_TOL", "PROTON_MASS", "WATER_MASS",
    # residues
    "AA_1TO3", "AMINO_ACID_RESIDUE", "NONSTD_RESIDUE",
    # modifications
    "ALL_MODIFICATIONS", "C_TERM_SUFFIXES", "FREE_SIDE_CHAIN", "MODIFICATIONS",
    "MODIFICATION_APPLIES_TO", "MODIFICATION_PRIORITY", "N_TERM_PREFIXES",
    "_SIDE_CHAIN_PROT_APPLIES_TO", "_SIDE_CHAIN_PROT_GROUPS",
    # data
    "_DATA_LAYER_SOURCE", "_init_data_layer",
    # sequence
    "_get_full_aa_dict", "_normalize_sequence",
    "clean_sequence", "compute_neutral_mass", "predict_mz", "sequence_mass",
    # parse
    "ComplexSequence", "parse_complex_sequence", "print_parse_details",
    # composition (v8.3 自定义组合)
    "CompositionResult", "CompositionTerm", "parse_composition",
    # sequence model
    "SequenceModel", "parse_sequence",
    # input resolver
    "ResolvedInput", "resolve_sequence_or_mass",
    # spps (SPPS 逐 cycle 精确分子量)
    "DEFAULT_SIDE_PROTECTION", "SIDE_CHAIN_MODE_POST", "SIDE_CHAIN_MODE_PRE",
    "SIDE_CHAIN_MODE_STEPWISE", "VALID_SIDE_CHAIN_MODES",
    "SppsCycle", "SppsParse", "SppsResult", "common_protections",
    "export_spps_csv", "format_sequence", "has_side_protection",
    "is_protection", "known_protections", "normalize_side_chain_mode",
    "parse_spps", "spps_cycles",
    # analyze
    "AnalysisResult", "MatchCandidate", "VALID_COMBO_MODES", "SearchConfig",
    "_AA_VOCAB",
    "_candidate_component_count", "_gen_combo_insertion",
    "_gen_combo_multi_loss", "_gen_combo_multi_mod",
    "_gen_combo_single_aa_mod", "_gen_combo_two_aa",
    "_modification_allowed", "_split_sequence",
    "_sequence_aa_set", "analyze",
    # unimod
    "_ensure_unimod", "_query_unimod",
    # importers (v4.5 新)
    "IMPORT_DEFAULTS", "ImportRow", "batch_analyze", "parse_csv",
    # report
    "aligned_table", "export_to_csv", "export_to_csv_multi",
    "export_to_json", "export_to_json_multi", "confidence_label",
    "format_report", "print_report", "result_to_grouped_rows", "result_to_rows",
    # cli
    "SessionState", "cli",
]

__version__ = "9.0"