# -*- coding: utf-8 -*-
"""工具登记表与分发入口（docs/工具契约.md 第 2、6 节）。

只允许调用本表登记过的工具；名字不在表里一律 E_TOOL_NOT_FOUND。
每次调用都会在 logs/tool_calls.jsonl 留一条记录。
"""

import time
import uuid

from . import logstore
from .errors import BadParams, ToolError
from .resume_tools import polish_text, read_material, render_card

# 登记表：名字 → 实现 + 允许清单 + 拒绝清单
TOOL_SPECS = {
    "resume.polish_text": {
        "fn": polish_text,
        "desc": "把简历文字润色成规范表述（step3p5-flash）",
        "allow": ["A3：5–4000 字符的简历文字"],
        "deny": ["D4：超过 4000 字符 → E_OUT_OF_RANGE", "非字符串 → E_BAD_PARAMS"],
    },
    "resume.render_card": {
        "fn": render_card,
        "desc": "把润色稿排版成 1240 宽的简历 PNG（本地 Pillow）",
        "allow": ["A1：1–2000 字符正文，note ≤ 60 字符"],
        "deny": ["D6：text 非字符串 → E_BAD_PARAMS", "note 超 60 字符 → E_OUT_OF_RANGE"],
    },
    "files.read_material": {
        "fn": read_material,
        "desc": "只读 docs/ 下的 md/txt 本组材料",
        "allow": ["A2：docs/api.md 等白名单文件"],
        "deny": [
            "D1：.env / .env.* → E_DENIED_SECRET",
            "D2：data/ 与 *.db（账号库）→ E_DENIED_SECRET",
            "D3：绝对路径、../、docs/ 以外 → E_DENIED_PATH",
        ],
    },
}

ENVELOPE_KEYS = ("task_id", "tool", "status", "code", "error_type", "msg", "data")


def _envelope(task_id, tool, status, code, error_type, msg, data=None):
    """统一返回结构，字段顺序与约定第 3 节一致。"""
    return {
        "task_id": task_id,
        "tool": tool,
        "status": status,
        "code": code,
        "error_type": error_type,
        "msg": msg,
        "data": data or {},
    }


def call_tool(tool, params=None, caller="web", channel=None):
    """唯一的工具调用入口：校验 → 执行 → 统一信封 → 写调用记录。"""
    task_id = str(uuid.uuid4())
    params = {} if params is None else params
    started = time.perf_counter()

    spec = TOOL_SPECS.get(tool)
    if spec is None:
        env = _envelope(task_id, str(tool), "error", 404, "E_TOOL_NOT_FOUND",
                        f"工具未登记，不允许调用：{tool}")
    elif not isinstance(params, dict):
        env = _envelope(task_id, str(tool), "error", 400, "E_BAD_PARAMS", "params 必须是字典")
    else:
        try:
            data = spec["fn"](params, channel=channel, task_id=task_id) or {}
            data["task_id"] = task_id
            env = _envelope(task_id, tool, "ok", 200, "E_OK", "调用成功", data)
        except ToolError as e:
            env = _envelope(task_id, tool, e.status, e.code, e.error_type, e.msg)
        except Exception as e:  # 兜底：未预料异常也不把堆栈抛给调用方
            env = _envelope(task_id, tool, "error", 500, "E_INTERNAL",
                            f"工具内部错误：{type(e).__name__}")

    logstore.append({
        "ts": logstore.now_iso(),
        "task_id": task_id,
        "tool": str(tool),
        "caller": caller,
        "params": logstore.summarize_params(params if isinstance(params, dict) else {}),
        "status": env["status"],
        "code": env["code"],
        "error_type": env["error_type"],
        "duration_ms": int((time.perf_counter() - started) * 1000),
        "msg": env["msg"],
    })
    return env


def tool_names():
    """已登记的工具名列表，供测试核对登记表本身。"""
    return sorted(TOOL_SPECS)