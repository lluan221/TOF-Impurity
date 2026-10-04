"""绘图通用配置: 中文字体 + warning 抑制.

用法 (任何用 matplotlib 的脚本):
    from src.plotting import setup_cn_font
    setup_cn_font()  # 调一次就够, 后续 plot 直接用中文

作用:
1. 设中文字体 (SimHei -> Microsoft YaHei -> DejaVu Sans), 让中文标题/标签正常显示
2. 设 axes.unicode_minus = False, 负号正常显示
3. 屏蔽 matplotlib "Glyph xxx missing" UserWarning, 避免被 warnings 升级为 error 时阻塞 main()

为什么需要 #3:
    matplotlib 在 tight_layout / savefig 阶段会校验每个字符的字形, 中文字符如果字体
    没匹配上就会 warn. 某些环境 (CI / pytest / warnings.filterwarnings("error"))
    会把 warning 升成 error, 阻塞整个脚本. 显式 ignore 这个特定 warning 是最稳的兜底.

注意:
    helper 已经被 import 副作用触发一次, 跟 setup_cn_font() 等价. 但建议显式调一次,
    让代码读起来意图明确. 双重调用 idempotent.
"""
from __future__ import annotations

import warnings

import matplotlib

matplotlib.use("Agg")  # 强制非交互 backend, 避免 plt.show() 阻塞
import matplotlib.pyplot as plt  # noqa: E402  (use 必须在 import 前)

# 字体优先级: SimHei (Win 自带, 黑体) > Microsoft YaHei (Win 自带, 微软雅黑) > DejaVu Sans (fallback)
_CN_FONTS = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]


def setup_cn_font() -> None:
    """设中文字体 + 屏蔽 glyph warning. 可重复调用 (idempotent)."""
    # 屏蔽 matplotlib 的 glyph warning (避免被升 error 阻塞)
    warnings.filterwarnings(
        "ignore",
        category=UserWarning,
        message=".*Glyph.*",
    )
    # 字体设置
    plt.rcParams["font.sans-serif"] = _CN_FONTS
    # 负号正常显示 (默认是 unicode minus "−", 不是 ASCII "-")
    plt.rcParams["axes.unicode_minus"] = False


# import 时自动跑一次, 任何 import src.plotting 的脚本都自动应用
setup_cn_font()


__all__ = ["setup_cn_font", "_CN_FONTS"]
