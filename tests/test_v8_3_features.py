"""v8.3: 自定义组合 / 展开备选 / 可能性分层 / 侧链与重复插入."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof import analyze  # noqa: E402
from tof.analyze import AnalysisResult, MatchCandidate  # noqa: E402
from tof.composition import parse_composition  # noqa: E402
from tof.model.sequence import parse_sequence  # noqa: E402
from tof.plausibility import HIGH, MID, label  # noqa: E402
from tof.report import (format_report, result_to_grouped_rows,  # noqa: E402
                        result_to_rows)
from tof.search.generators import _enum_side_chain_suffix_losses  # noqa: E402
from tof.sequence import sequence_mass  # noqa: E402

PROTON = 1.007276


def _assert_close(got, want, tol=5e-4, msg=""):
    assert abs(got - want) <= tol, f"{msg}: got {got!r}, want {want!r}"


# ------------------------------------------------------------
# A. 自定义组合
# ------------------------------------------------------------

def test_composition_parse_counts_and_signs():
    c = parse_composition("-C20 -2gGlu +6Glu +Ac")
    want = -324.26661 - 2 * 129.04261 + 6 * 129.04261 + 42.01057
    _assert_close(c.mass_delta, want, msg="composition mass")
    assert c.normalized == "-C20 -2gGlu +6Glu +Ac", c.normalized

    c2 = parse_composition("-C20-Glu-Glu +6Glu +Ac")
    _assert_close(c2.mass_delta, want, msg="composition mass 2")
    assert "Glu" in c2.normalized and "Ac" in c2.normalized

    c3 = parse_composition("2C20 -Ac")
    _assert_close(c3.mass_delta, 2 * 324.26661 - 42.01057, msg="2C20")

    c4 = parse_composition("C20*2")
    _assert_close(c4.mass_delta, 2 * 324.26661, msg="C20*2")

    # 以数字开头的 token 2BrZ: 不能把 2 当成 count
    c5 = parse_composition("+2BrZ")
    _assert_close(c5.mass_delta, 211.94731, msg="2BrZ")
    c6 = parse_composition("+2BrZ*2")
    _assert_close(c6.mass_delta, 2 * 211.94731, msg="2x 2BrZ")
    # normalized 必须可回读 (v8.3 debug: +2*2BrZ / +2*2Ox 曾是非法输入)
    for expr in ("+2BrZ*2", "+2Ox*2", "+3Ox*3"):
        c = parse_composition(expr)
        back = parse_composition(c.normalized)
        _assert_close(back.mass_delta, c.mass_delta, msg=f"roundtrip {expr}")


def test_composition_errors():
    for bad in ("", "   ", "xyz", "0Glu", "-", "+Ac +Ac extra"):
        try:
            parse_composition(bad)
        except ValueError:
            continue
        raise AssertionError(f"{bad!r} 应 ValueError")


def test_custom_composition_analyze_match_and_unmatched():
    _, theo = sequence_mass("AWLG")
    expr = "-C20 -2gGlu +6Glu +Ac"
    delta = parse_composition(expr).mass_delta
    r = analyze(theo, theo + delta + PROTON, 1, 0.05, sequence="AWLG",
                custom_composition=expr)
    hit = [c for c in r.candidates if c.category == "自定义组合"]
    assert hit and hit[0].matched, [c.name for c in r.candidates[:5]]
    assert hit[0].name == expr, hit[0].name
    assert r.candidates[0].category == "自定义组合", r.candidates[0].name

    r2 = analyze(theo, theo + PROTON, 1, 0.05, sequence="AWLG",
                 custom_composition=expr)
    hit2 = [c for c in r2.candidates if c.category == "自定义组合"]
    assert hit2 and not hit2[0].matched
    _assert_close(hit2[0].deviation, -delta, msg="custom deviation")


# ------------------------------------------------------------
# B. 展开备选
# ------------------------------------------------------------

def _result(cands):
    return AnalysisResult(
        theoretical_mass=1000.0, observed_mz=1001.0, charge=1,
        observed_neutral=1000.0, delta_m=0.0,
        tolerance_da=0.05, tolerance_ppm=None,
        candidates=list(cands),
        matched_count=sum(c.matched for c in cands),
        summary="", sequence="")


def test_grouped_vs_expanded_alternatives():
    c1 = MatchCandidate("B", "B", 100.0, 0.0, "组合修饰", True)
    c2 = MatchCandidate("A", "A", 100.0, 0.0, "组合修饰", True)
    r = _result([c1, c2])
    g = result_to_grouped_rows(r)
    e = result_to_grouped_rows(r, expand_alternatives=True)
    assert len(g) == 1
    assert len(e) == 2
    assert e[0]["group_label"] == "1" and not e[0]["alternative"]
    assert e[1]["group_label"] == "1-备" and e[1]["alternative"]


# ------------------------------------------------------------
# C. 可能性
# ------------------------------------------------------------

def test_unimod_candidates_are_mid():
    """用户启用 Unimod 时, 候选至少是中 (默认高+中过滤可见)."""
    r = analyze(445.2326, 445.2326 + 42.0106 + PROTON, 1, 0.05,
                sequence="AWLG", use_unimod=True)
    unimod = [c for c in r.candidates if c.category == "修饰-Unimod"]
    assert unimod, "Unimod 应产生候选"
    assert all(c.plausibility >= MID for c in unimod), \
        [(c.name, c.plausibility) for c in unimod[:5]]


def test_plausibility_labels_and_scores():
    from tof.plausibility import modification_score
    assert label(HIGH) == "高"
    assert label(MID) == "中"
    assert label(MID - 1) == "低"
    assert modification_score("2BrZ residue", "保护基残留") < MID
    assert modification_score("Ac (Acetylation)", "保护基残留") >= HIGH
    assert modification_score("Oxidation (+O)", "氧化") >= HIGH
    c = MatchCandidate("x", "x", 1.0, 0.0, "x", True, plausibility=150)
    assert c.plausibility == 100
    c2 = MatchCandidate("x", "x", 1.0, 0.0, "x", True, plausibility=-5)
    assert c2.plausibility == 0


def test_report_rows_export_include_plausibility():
    r = analyze(445.2326, 445.2326 + 42.0106 + PROTON, 1, 0.05,
                sequence="AWLG")
    rows = result_to_grouped_rows(r, expand_alternatives=True)
    assert rows and "plausibility_label" in rows[0]
    assert "可能性" in format_report(r)
    assert "plausibility_label" in result_to_rows(r)[0]


def test_csv_priority_shared_with_scorer():
    """CSV priority 必须和 modification_score 共享同一个 dict (不是两份)."""
    from tof import modifications
    from tof.plausibility import modification_score
    name = "Pseudoproline (Me,MePro) residue"
    old = modifications.MODIFICATION_PRIORITY.get(name)
    modifications.MODIFICATION_PRIORITY[name] = 77
    try:
        assert modification_score(name, "保护基残留") == 77
    finally:
        if old is None:
            modifications.MODIFICATION_PRIORITY.pop(name, None)
        else:
            modifications.MODIFICATION_PRIORITY[name] = old


def test_cross_combo_supports_two_losses():
    """联合组合 K=2 必须能用非连续的 2 个主链缺失 + 重复插入 + 修饰."""
    seq = "H-Gly-Ala-Glu-Gly-OH"
    m = parse_sequence(seq).total_mass
    net = -(71.03713 + 57.02147) + 6 * 129.04261 + 42.01057
    r = analyze(m, m + net + PROTON, 1, 0.05, sequence=seq,
                search_aa_loss=True, aa_loss_count=2, aa_loss_mode="subset",
                search_aa_insertion=True, aa_insertion_count=6,
                aa_insertion_mode="count",
                search_byproduct=True, byproduct_max_count=1,
                search_cross_combo=True)
    names = [c.name for c in r.matched()
             if c.category == "组合修饰-联合组合"]
    assert any("Ala" in n and "Gly" in n and "+6Glu" in n and "Ac" in n
               for n in names), names[:10]


def test_truncation_without_sequence_falls_back_to_subset():
    """纯质量 + truncation 不能静默返回空; 应回退到类型子集 (doc 承诺)."""
    delta = -(71.03713 + 57.02147)  # -Ala -Gly
    r = analyze(200.0, 200.0 + delta + PROTON, 1, 0.5,
                search_aa_loss=True, aa_loss_mode="truncation",
                aa_loss_count=2)
    names = [c.name for c in r.matched()
             if c.category.startswith("组合修饰-多缺失")]
    assert any("Ala" in n and "Gly" in n for n in names), names


def test_expanded_budget_keeps_all_group_bests():
    """展开模式 200 行预算不能因为前面的备选挤掉后面组的最佳行."""
    cands = []
    for g, mass in enumerate((100.0, 200.0, 300.0), 1):
        cands.append(MatchCandidate(f"B{g}", f"B{g}", mass, 0.0,
                                    "组合修饰", True))
        cands.append(MatchCandidate(f"A{g}", f"A{g}", mass, 0.0,
                                    "组合修饰", True))
    rows = result_to_grouped_rows(_result(cands), expand_alternatives=True,
                                  max_rows=4)
    assert len(rows) == 4, rows
    bests = [r for r in rows if not r["alternative"]]
    alts = [r for r in rows if r["alternative"]]
    assert len(bests) == 3 and len(alts) == 1, rows


def test_group_label_sorts_numerically():
    from tof.ui.constants import _sort_key
    rows = [{"group_label": x} for x in ("10", "2", "1-备", "1")]
    got = [r["group_label"] for r in sorted(rows, key=_sort_key("group_label"))]
    assert got == ["1", "1-备", "2", "10"], got


def test_component_count_handles_cross_names():
    from tof.search.common import _candidate_component_count
    def cc(name):
        return _candidate_component_count(MatchCandidate(
            name, name, 0.0, 0.0, "组合修饰-联合组合", True))
    assert cc("-C20-Glu-Glu +6Glu + Ac") == 3
    assert cc("-C20-Glu-Glu +6Glu") == 2
    assert cc("-C20-Glu-Glu") == 1
    assert cc("+2Glu + Ac") == 2


def test_specific_priority_wins_over_token_priority():
    """CSV 里具体条目 (Boc residue) 的 priority 不能被 token (Boc) 覆盖."""
    from tof import modifications as M
    name = "Boc residue"
    old_name = M.MODIFICATION_PRIORITY.get(name)
    old_tok = M.MODIFICATION_PRIORITY.get("Boc")
    M.MODIFICATION_PRIORITY[name] = 77
    M.MODIFICATION_PRIORITY["Boc"] = 55
    try:
        M._install_protection_residue_entries()
        assert M.MODIFICATION_PRIORITY[name] == 77
    finally:
        for k, v in ((name, old_name), ("Boc", old_tok)):
            if v is None:
                M.MODIFICATION_PRIORITY.pop(k, None)
            else:
                M.MODIFICATION_PRIORITY[k] = v


def test_csv_priority_non_integer_rejected():
    from tof import data
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "mods.csv"
        p.write_text(
            "# schema_version=2\n"
            "section,category,name,token,description,mass,unimod_id,"
            "applies_to,composition,priority\n"
            "category,氧化,Oxidation (+O),,desc,15.9949,,,,10.5\n"
            "n_term_prefix,,,H-,desc,0.0000,,,,\n"
            "c_term_suffix,,,-OH,desc,0.0000,,,,\n"
            "side_chain_prot,,,Boc,desc,100.05246,,,,55\n",
            encoding="utf-8")
        try:
            data._load_modifications_csv(p)
        except data.DataLayerError:
            pass
        else:
            raise AssertionError("priority=10.5 应 DataLayerError (不能静默截断)")


def test_csv_priority_loaded_and_header_backward_compatible():
    from tof import data, modifications
    assert modifications.MODIFICATION_PRIORITY["2BrZ residue"] == 10
    assert modifications.MODIFICATION_PRIORITY["Ac (Acetylation)"] == 90
    with tempfile.TemporaryDirectory() as td:
        good9 = Path(td) / "v2.csv"
        good9.write_text(
            "section,category,name,token,description,mass,unimod_id,"
            "applies_to,composition\n", encoding="utf-8")
        data._validate_mod_header(good9)
        good10 = Path(td) / "v3.csv"
        good10.write_text(
            "section,category,name,token,description,mass,unimod_id,"
            "applies_to,composition,priority\n", encoding="utf-8")
        data._validate_mod_header(good10)
        bad = Path(td) / "bad.csv"
        bad.write_text("wrong,header\nA,B\n", encoding="utf-8")
        try:
            data._validate_mod_header(bad)
        except data.DataLayerError:
            pass
        else:
            raise AssertionError("bad header 应 DataLayerError")


# ------------------------------------------------------------
# D. 侧链 / 重复插入 / 联合组合
# ------------------------------------------------------------

def test_side_chain_suffix_losses():
    from tof.residues import AMINO_ACID_RESIDUE, NONSTD_RESIDUE
    mass = {**AMINO_ACID_RESIDUE, **NONSTD_RESIDUE}
    out = _enum_side_chain_suffix_losses(
        {0: ("AEEA", "gGlu", "C20")}, mass)
    names = [n for n, _ in out]
    assert set(names) == {"C20", "gGlu-C20", "AEEA-gGlu-C20"}, names
    _assert_close(dict(out)["C20"], 324.26661, msg="C20 loss")


def test_side_chain_loss_plus_ac():
    seq = "H-Lys(AEEA-gGlu-C20)-Phe-OH"
    m = parse_sequence(seq).total_mass
    net = -324.26661 + 42.01057
    r = analyze(m, m + net + PROTON, 1, 0.05, sequence=seq,
                search_aa_loss=False, search_aa_insertion=False,
                search_side_chain_loss=True, search_byproduct=True,
                byproduct_max_count=1)
    names = [c.name for c in r.matched() if c.category == "组合修饰-侧链缺失"]
    assert any(name.startswith("-C20") and "Ac" in name for name in names), names


def test_count_insertion_repeat_plus_ac():
    seq = "H-Glu-Ala-OH"
    m = parse_sequence(seq).total_mass
    net = 6 * 129.04261 + 42.01057
    r = analyze(m, m + net + PROTON, 1, 0.05, sequence=seq,
                search_aa_loss=False, search_aa_insertion=True,
                aa_insertion_count=6, aa_insertion_mode="count",
                search_byproduct=True, byproduct_max_count=1)
    hits = [c for c in r.matched()
            if c.category.startswith("组合修饰-重复插入")]
    names = [c.name for c in hits]
    assert any("+6Glu" in name and "Ac" in name for name in names), names
    assert all(c.plausibility >= MID for c in hits), \
        [(c.name, c.plausibility) for c in hits]


def test_batch_analyze_passes_count_mode():
    """批量导入路径也要吃到 aa_insertion_mode/search_cross_combo (教训 #46)."""
    from tof.importers import batch_analyze
    seq = "H-Glu-Ala-OH"
    m = parse_sequence(seq).total_mass
    net = 6 * 129.04261 + 42.01057
    mz = m + net + PROTON
    rows = [{"sequence": seq, "mz": f"{mz:.4f}", "charge": "1"}]
    defaults = {
        "tolerance_da": 0.05, "tolerance_ppm": None,
        "search_aa_loss": False, "aa_loss_count": 1,
        "aa_loss_mode": "subset",
        "search_aa_insertion": True, "aa_insertion_count": 6,
        "aa_insertion_mode": "count",
        "search_byproduct": True, "byproduct_max_count": 1,
        "search_side_chain_loss": False, "search_cross_combo": False,
    }
    results, failures = batch_analyze(rows, defaults=defaults)
    assert not failures, failures
    names = [c.name for c in results[0].matched()
             if c.category.startswith("组合修饰-重复插入")]
    assert any("+6Glu" in n and "Ac" in n for n in names), names


def test_batch_analyze_row_custom_composition():
    """CSV 行内 custom_composition 列应传到 analyze (批量也能用手动假设)."""
    from tof.importers import batch_analyze
    seq = "AWLG"
    _, theo = sequence_mass(seq)
    expr = "-C20 -2gGlu +6Glu +Ac"
    delta = parse_composition(expr).mass_delta
    rows = [{"sequence": seq, "mz": f"{theo + delta + PROTON:.4f}",
             "charge": "1", "custom_composition": expr}]
    results, failures = batch_analyze(rows, defaults={})
    assert not failures, failures
    hit = [c for c in results[0].candidates if c.category == "自定义组合"]
    assert hit and hit[0].matched, [c.name for c in results[0].candidates[:5]]


def test_batch_analyze_row_combo_mode_overrides_defaults():
    """CSV 行内 combo_mode 不能被批量参数静默覆盖 (importers 文档列)."""
    from tof.importers import batch_analyze
    seq = "H-Glu-Ala-OH"
    m = parse_sequence(seq).total_mass
    net = 6 * 129.04261 + 42.01057
    rows = [{"sequence": seq, "mz": f"{m + net + PROTON:.4f}",
             "charge": "1", "combo_mode": "off"}]
    defaults = {
        "tolerance_da": 0.05, "tolerance_ppm": None,
        "search_aa_loss": False, "aa_loss_count": 1,
        "aa_loss_mode": "subset",
        "search_aa_insertion": True, "aa_insertion_count": 6,
        "aa_insertion_mode": "count",
        "search_byproduct": True, "byproduct_max_count": 1,
        "search_side_chain_loss": False, "search_cross_combo": False,
    }
    results, failures = batch_analyze(rows, defaults=defaults)
    assert not failures, failures
    names = [c.name for c in results[0].matched()]
    assert not any("+6Glu" in n for n in names), names


def test_gui_import_params_dialog_count_mode():
    """批量导入弹窗必须传 count 模式 + 侧链/联合组合, 且允许 I=6 (教训 #54)."""
    import tkinter as tk
    from tkinter import ttk
    import tof.ui.dialogs as D
    from tof.gui import App

    def walk(w):
        yield w
        for c in w.winfo_children():
            yield from walk(c)

    def fake_wait(self, *a, **kw):
        win = self
        combos = [w for w in walk(win) if isinstance(w, ttk.Combobox)]
        # 先切模式 (会把 I 的范围扩到 1..12), 再填 6
        for c in combos:
            if "按计数(可重复)" in tuple(str(v) for v in c.cget("values")):
                c.set("按计数(可重复)")
        for c in combos:
            if tuple(str(v) for v in c.cget("values")) == \
                    tuple(str(i) for i in range(1, 13)):
                c.set("6")
        for ch in [w for w in walk(win) if isinstance(w, ttk.Checkbutton)]:
            text = str(ch.cget("text"))
            if any(k in text for k in ("氨基酸插入", "侧链片段缺失", "联合组合")):
                if not ch.instate(["selected"]):
                    ch.invoke()
        for b in [w for w in walk(win) if isinstance(w, ttk.Button)]:
            if "开始导入" in str(b.cget("text")):
                b.invoke()
                return

    errors = []
    orig_err = D.messagebox.showerror
    orig_wait = tk.Toplevel.wait_window
    D.messagebox.showerror = lambda *a, **kw: errors.append(a)
    tk.Toplevel.wait_window = fake_wait
    app = App()
    try:
        app.update()
        r = app._show_import_params()
    finally:
        tk.Toplevel.wait_window = orig_wait
        D.messagebox.showerror = orig_err
        app.destroy()
    assert not errors, errors
    assert r is not None, "弹窗应返回参数"
    assert r["aa_insertion_mode"] == "count", r
    assert r["aa_insertion_count"] == 6, r
    assert r["search_side_chain_loss"] is True, r
    assert r["search_cross_combo"] is True, r


def test_cross_combo_user_case():
    seq = "H-Lys(C20-Glu-Glu)-Phe-OH"
    m = parse_sequence(seq).total_mass
    net = -(324.26661 + 2 * 129.04261) + 6 * 129.04261 + 42.01057
    r = analyze(m, m + net + PROTON, 1, 0.05, sequence=seq,
                search_aa_loss=True, aa_loss_count=1,
                search_aa_insertion=True, aa_insertion_count=6,
                aa_insertion_mode="count",
                search_byproduct=True, byproduct_max_count=1,
                search_side_chain_loss=True, search_cross_combo=True)
    names = [c.name for c in r.matched() if c.category == "组合修饰-联合组合"]
    assert any("-C20-Glu-Glu" in name and "+6Glu" in name and "Ac" in name
               for name in names), names
    assert all(c.plausibility >= MID for c in r.matched()
               if c.category == "组合修饰-联合组合")


# ------------------------------------------------------------
# GUI
# ------------------------------------------------------------

def test_gui_unmatched_custom_row_stays_visible():
    """自定义组合未命中时也不能被「只看匹配」藏掉."""
    from tof.gui import App
    app = App()
    try:
        c1 = MatchCandidate("A", "A", 100.0, 0.0, "修饰-其他", True,
                            plausibility=80)
        c2 = MatchCandidate("-C20 +Ac", "-C20 +Ac", 50.0, 1.0,
                            "自定义组合", False, plausibility=100)
        r = _result([c1, c2])
        app._fill_treeview(r)
        app.update()
        cats = [app.tree.item(i, "values")[1]
                for i in app.tree.get_children()]
        assert "自定义组合" in cats, cats
    finally:
        app.destroy()


def test_gui_plausibility_filter_helper():
    from tof.gui import App
    app = App()
    try:
        assert app._plausibility_ok(70, "高")
        assert not app._plausibility_ok(69, "高")
        assert app._plausibility_ok(40, "中")
        assert not app._plausibility_ok(39, "中")
        assert app._plausibility_ok(39, "低")
        assert app._plausibility_ok(40, "高+中")
        assert not app._plausibility_ok(39, "高+中")
        assert app._plausibility_ok(30, "全部")
    finally:
        app.destroy()


def test_sync_state_from_last_sets_sequence():
    """批量导入后 state.sequence 不能留着上一条旧序列 (fast-path guard)."""
    from tof.gui import App
    from tof.analyze import AnalysisResult
    app = App()
    try:
        app.state.sequence = "OLDS"
        r = AnalysisResult(
            theoretical_mass=100.0, observed_mz=100.0, charge=1,
            observed_neutral=100.0, delta_m=0.0,
            tolerance_da=0.05, tolerance_ppm=None,
            candidates=[], matched_count=0, summary="", sequence="GAG")
        app.results = [r]
        app.timestamps = ["t"]
        app._sync_state_from_last()
        assert app.state.sequence == "GAG"
    finally:
        app.destroy()


def test_gui_custom_composition_analyze():
    from tof.gui import App
    app = App()
    try:
        seq = "AWLG"
        _, theo = sequence_mass(seq)
        expr = "-C20 -2gGlu +6Glu +Ac"
        delta = parse_composition(expr).mass_delta
        app.var_seq.set(seq)
        app.var_mz.set(f"{theo + delta + PROTON:.4f}")
        app.var_charge.set("1")
        app.var_tol.set("0.05")
        app.var_custom_composition.set(expr)
        app._on_analyze()
        vals = [app.tree.item(r, "values") for r in app.tree.get_children()]
        assert any(expr in str(v) for v in vals), vals[:5]
    finally:
        app.destroy()


def test_analysis_args_dataclass_kwargs():
    """16 元 tuple 已收拢为 AnalysisArgs; 新参数必须全部进 kwargs."""
    from tof.ui.args import AnalysisArgs
    args = AnalysisArgs(
        theoretical_mass=100.0, observed_mz=101.0, charge=1,
        tolerance_da=0.05, tolerance_ppm=None, sequence="GAG",
        use_unimod=False, combo_flags=(True, False, True),
        aa_loss_count=1, aa_loss_mode="subset",
        aa_insertion_count=2, byproduct_max_count=3,
        custom_composition="-C20 +Ac",
        search_side_chain_loss=True, aa_insertion_mode="count",
        search_cross_combo=True)
    kw = args.to_analyze_kwargs()
    assert kw["aa_insertion_mode"] == "count"
    assert kw["search_side_chain_loss"] is True
    assert kw["search_cross_combo"] is True
    assert kw["custom_composition"] == "-C20 +Ac"
    assert kw["byproduct_max_count"] == 3


def test_gui_expand_and_plausibility_filters():
    from tof.gui import App
    app = App()
    try:
        c1 = MatchCandidate("B", "B", 100.0, 0.0, "组合修饰", True,
                            plausibility=80)
        c2 = MatchCandidate("A", "A", 100.0, 0.0, "组合修饰", True,
                            plausibility=45)
        c3 = MatchCandidate("C", "C", 50.0, 0.0, "组合修饰", True,
                            plausibility=20)
        r = _result([c1, c2, c3])
        app._fill_treeview(r)
        app.update()
        # 展开备选 + 高+中: 组1 两行, 低分 c3 隐藏
        assert len(app.tree.get_children()) == 2
        app._var_expand_alternatives.set(False)
        app.update()
        assert len(app.tree.get_children()) == 1
        app._var_filter_plausibility.set("全部")
        app.update()
        assert len(app.tree.get_children()) == 2
    finally:
        app.destroy()


def test_gui_side_cross_combo_analyze():
    from tof.gui import App
    seq = "H-Lys(C20-Glu-Glu)-Phe-OH"
    m = parse_sequence(seq).total_mass
    net = -(324.26661 + 2 * 129.04261) + 6 * 129.04261 + 42.01057
    app = App()
    try:
        app.var_seq.set(seq)
        app.var_mz.set(f"{m + net + PROTON:.4f}")
        app.var_charge.set("1")
        app.var_tol.set("0.05")
        app.var_search_aa_loss.set(True)
        app.var_aa_loss_count.set("1")
        app.var_search_aa_insertion.set(True)
        app.var_aa_insertion_mode.set("按计数(可重复)")
        app.var_aa_insertion_count.set("6")
        app.var_search_byproduct.set(True)
        app.var_byproduct_max_count.set("1")
        app.var_search_side_loss.set(True)
        app.var_search_cross_combo.set(True)
        app._on_analyze()
        vals = [app.tree.item(r, "values") for r in app.tree.get_children()]
        text = " | ".join(str(v) for row in vals for v in row)
        assert "-C20-Glu-Glu" in text and "+6Glu" in text and "Ac" in text, vals[:5]
    finally:
        app.destroy()


def test_gui_new_controls_and_clear_history():
    import tof.gui as gui_mod
    from tof.gui import App
    original = gui_mod.messagebox.askyesno
    gui_mod.messagebox.askyesno = lambda *a, **kw: True
    app = App()
    try:
        assert app.var_spps_side_mode.get() == "后接（主链完成后）"
        assert app.var_search_side_loss.get() is False
        assert app.var_search_cross_combo.get() is False
        assert app.var_aa_insertion_mode.get() == "按位置"
        assert app._var_filter_plausibility.get() == "高+中"
        assert app._var_expand_alternatives.get() is True
        # v8.3 debug: 改序列必须刷新候选数估算 (否则长序列同步阻塞 UI)
        app.var_seq.set("A" * 20)
        assert app._estimate_value > 0
        app.var_seq.set("AWLG")
        app.var_mz.set("488.2505")
        app._on_analyze()
        assert app.tree.get_children()
        app._on_clear_history()
        assert len(app.tree.get_children()) == 0
        assert app._var_filter_plausibility.get() == "高+中"
    finally:
        gui_mod.messagebox.askyesno = original
        app.destroy()


if __name__ == "__main__":
    failed = 0
    for name in sorted(n for n in dir() if n.startswith("test_")):
        fn = globals()[name]
        try:
            fn()
            print(f"[PASS] {name}")
        except Exception as e:
            print(f"[FAIL] {name}: {type(e).__name__}: {e}")
            failed += 1
    sys.exit(1 if failed else 0)
