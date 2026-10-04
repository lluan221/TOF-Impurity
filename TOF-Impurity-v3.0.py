#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""向后兼容 shim.

原 v3.0 单文件 (1729 行) 已重写为 src/tof/ 包. 本文件保留原文件名,
供 peak_analyze.py / 旧测试 / extract_* 脚本继续通过 importlib 加载.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.tof import _init_data_layer, cli
from src.tof import *  # noqa: F401,F403

# 显式再跑一次, 让 TOF_DATA_FORCE_INLINE 在 import 之后改环境变量也能响应.
# 然后从 src.tof.data 同步最新值 (避免 import 缓存引用过期).
_init_data_layer()
from src.tof import data as _data
_DATA_LAYER_SOURCE = _data._DATA_LAYER_SOURCE
main = cli.main

if __name__ == "__main__":
    main()