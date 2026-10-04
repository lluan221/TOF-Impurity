"""测试 src/plotting.py helper: 中文字体 + warning 抑制.

不是功能测试, 是 sanity test: 确保 helper 不会因为 import / 设置 raise,
新加的脚本 import 它能正常用.
"""
from __future__ import annotations


def test_setup_cn_font_runs_cleanly() -> None:
    """setup_cn_font() 跑完不 raise, plt.rcParams 跟预期一致."""
    from src.plotting import setup_cn_font

    setup_cn_font()  # 多次调用应该 idempotent

    import matplotlib.pyplot as plt
    assert plt.rcParams["font.sans-serif"][0] == "SimHei", \
        f"中文字体第一位应是 SimHei, 实际: {plt.rcParams['font.sans-serif']}"
    assert plt.rcParams["axes.unicode_minus"] is False


def test_glyph_warning_is_filtered() -> None:
    """调 setup_cn_font() 后, Glyph warning 应该被 ignore (不再传播).

    pytest 默认会重置 warnings filter, 所以这个 test 必须显式调 setup_cn_font()
    才能验证. 跟生产环境 (直接 python xxx.py 跑) 一致.
    """
    import warnings

    from src.plotting import setup_cn_font
    setup_cn_font()

    # pytest 重置后, 我们的 filter 应该被加上
    filters = [f for f in warnings.filters if "Glyph" in str(f)]
    assert any(f[0] == "ignore" for f in filters), \
        f"应该有 Glyph -> ignore 的 filter, 实际: {filters}"


def test_helper_is_idempotent() -> None:
    """多次 setup_cn_font() 应该幂等 (没有副作用)."""
    from src.plotting import setup_cn_font

    # 跑 3 次, 检查没有 raise
    setup_cn_font()
    setup_cn_font()
    setup_cn_font()
