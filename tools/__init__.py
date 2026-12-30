# -*- coding: utf-8 -*-
"""工具层对外出口：只暴露 call_tool 与登记表，不暴露内部实现细节。"""

from .registry import TOOL_SPECS, call_tool, tool_names

__all__ = ["call_tool", "TOOL_SPECS", "tool_names"]