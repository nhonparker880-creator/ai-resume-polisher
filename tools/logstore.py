# -*- coding: utf-8 -*-
"""调用记录：每次工具调用追加一行 JSON 到 logs/tool_calls.jsonl。

只记参数摘要（键名 + 截断值），不记原文全文、不记图片字节、不记密钥。
"""

import datetime
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_PATH = ROOT / "logs" / "tool_calls.jsonl"

# 命中这些关键词的键，值一律打码，避免日志变成泄密点
SECRET_KEYS = ("key", "token", "secret", "password", "pwd", "cookie")
MAX_VALUE_CHARS = 60


def now_iso():
    """本地时间，带时区偏移，例：2026-12-09T20:15:31+08:00。"""
    return datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()


def summarize_params(params):
    """把入参压成摘要：值截断到 60 字符，密钥类键打码。"""
    summary = {}
    for k, v in (params or {}).items():
        if any(word in str(k).lower() for word in SECRET_KEYS):
            summary[str(k)] = "***"
            continue
        if isinstance(v, str):
            text = v.replace("\n", "\\n")
            summary[str(k)] = text if len(text) <= MAX_VALUE_CHARS else text[:MAX_VALUE_CHARS] + f"…(+{len(text) - MAX_VALUE_CHARS})"
        else:
            summary[str(k)] = f"<{type(v).__name__}>"
    return summary


def append(record):
    """追加一行记录；日志写失败不能影响主流程，所以吞掉异常。"""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def tail(n=1):
    """读最后 n 条记录，供演示脚本和测试使用。"""
    if not LOG_PATH.exists():
        return []
    lines = LOG_PATH.read_text(encoding="utf-8").splitlines()
    return [json.loads(x) for x in lines[-n:] if x.strip()]