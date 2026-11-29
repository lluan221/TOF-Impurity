"""Tkinter GUI 入口 (Phase 2 模块化后的薄 re-export).

实现见 src/tof/ui/:
    app.py / analyze.py / spps.py / dialogs.py / widgets.py / constants.py
"""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .ui.app import App, main
from .ui.constants import (_FONT, _FONT_FAMILY, _FONT_HEADING, _FONT_TITLE,
                           _NUMERIC_COLS, _SPPS_COL_ANCHOR, _SPPS_COL_TITLE,
                           _SPPS_COL_WIDTH, _SPPS_COLS, _SPPS_DEFAULT_MODE,
                           _SPPS_MODES, _TREE_COLS, _TSV_HEADERS, _sort_key)

__all__ = [
    "App", "main", "tk", "ttk", "filedialog", "messagebox",
    "_FONT", "_FONT_FAMILY", "_FONT_HEADING", "_FONT_TITLE",
    "_NUMERIC_COLS", "_SPPS_COL_ANCHOR", "_SPPS_COL_TITLE",
    "_SPPS_COL_WIDTH", "_SPPS_COLS", "_SPPS_DEFAULT_MODE", "_SPPS_MODES",
    "_TREE_COLS", "_TSV_HEADERS", "_sort_key",
]
