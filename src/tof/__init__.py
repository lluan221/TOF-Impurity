"""TOF-Impurity v6.0 — 多肽质谱杂质解析.

包结构:
    constants    — 物理常量 / 原子量
    residues     — AA 残基表 (inline + CSV override)
    modifications — 修饰 / N/C 端 / 侧链保护基
    data         — CSV 加载 + 同位素自检 (模块 import 时跑一次)
    sequence     — 序列 ↔ 分子量, m/z ↔ 中性质量
    parse        — 复杂序列解析 (N 端保护 / 侧链 / C 端酰胺)
    peptides     — 2/3/4 肽段字典 (模块 import 时构建)
    analyze      — 核心分析 (analyze + combo 候选生成)
    unimod       — Unimod 全量库适配 (可选)
    importers    — CSV 批量导入 (v4.5 新增)
    report       — 报告打印 / CSV / JSON 导出 / aligned_table
    spps         — SPPS 逐 cycle 精确分子量 (v5.3 新增)
    cli          — 交互式 main()
    gui          — Tkinter 单窗口 GUI
"""
# Import 顺序很关键: data 必须在 residues/modifications 之后(否则 inline 还未定义),
# peptides 必须在 data 之后(否则 PEPTIDE_DBS 用旧 inline). analyze 必须最后.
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
    N_TERM_PREFIXES,
    _SIDE_CHAIN_PROT_APPLIES_TO,
    _SIDE_CHAIN_PROT_GROUPS,
)
from .data import _DATA_LAYER_SOURCE, _init_data_layer
from .sequence import (
    _get_full_aa_dict,
    _normalize_sequence,
    build_peptide_dict,
    compute_neutral_mass,
    predict_mz,
    sequence_mass,
)
from .parse import (
    ComplexSequence,
    parse_complex_sequence,
    print_parse_details,
)
from .spps import (
    DEFAULT_SIDE_PROTECTION,
    SppsCycle,
    SppsParse,
    SppsResult,
    common_protections,
    export_spps_csv,
    format_sequence,
    has_side_protection,
    is_protection,
    known_protections,
    parse_spps,
    spps_cycles,
)
from .peptides import PEPTIDE_DBS, get_dict_stats
from .analyze import (
    AnalysisResult,
    MatchCandidate,
    VALID_COMBO_MODES,
    _PEPTIDE_VOCAB,
    _candidate_component_count,
    _gen_combo_insertion,
    _gen_combo_multi_loss,
    _gen_combo_multi_mod,
    _gen_combo_peptide_mod,
    _gen_combo_peptide_two_mods,
    _gen_combo_single_aa_mod,
    _gen_combo_two_aa,
    _modification_allowed,
    _peptide_allowed,
    _peptide_components,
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
    format_report,
    print_report,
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
    "MODIFICATION_APPLIES_TO", "N_TERM_PREFIXES", "_SIDE_CHAIN_PROT_APPLIES_TO",
    "_SIDE_CHAIN_PROT_GROUPS",
    # data
    "_DATA_LAYER_SOURCE", "_init_data_layer",
    # sequence
    "_get_full_aa_dict", "_normalize_sequence", "build_peptide_dict",
    "compute_neutral_mass", "predict_mz", "sequence_mass",
    # parse
    "ComplexSequence", "parse_complex_sequence", "print_parse_details",
    # spps (SPPS 逐 cycle 精确分子量)
    "DEFAULT_SIDE_PROTECTION", "SppsCycle", "SppsParse",
    "SppsResult", "common_protections", "export_spps_csv", "format_sequence",
    "has_side_protection", "is_protection", "known_protections", "parse_spps",
    "spps_cycles",
    # peptides
    "PEPTIDE_DBS", "get_dict_stats",
    # analyze
    "AnalysisResult", "MatchCandidate", "VALID_COMBO_MODES", "_PEPTIDE_VOCAB",
    "_candidate_component_count", "_gen_combo_insertion",
    "_gen_combo_multi_loss", "_gen_combo_multi_mod",
    "_gen_combo_peptide_mod", "_gen_combo_peptide_two_mods",
    "_gen_combo_single_aa_mod", "_gen_combo_two_aa",
    "_modification_allowed", "_peptide_allowed", "_peptide_components",
    "_sequence_aa_set", "analyze",
    # unimod
    "_ensure_unimod", "_query_unimod",
    # importers (v4.5 新)
    "IMPORT_DEFAULTS", "ImportRow", "batch_analyze", "parse_csv",
    # report
    "aligned_table", "export_to_csv", "export_to_csv_multi",
    "export_to_json", "export_to_json_multi",
    "format_report", "print_report", "result_to_rows",
    # cli
    "SessionState", "cli",
]

__version__ = "6.0"