# -*- coding: utf-8 -*-
"""工具层演示脚本：跑一次成功、一次拒绝，并打印调用记录。

用法：python run_tool_demo.py
输出可直接粘进报告第 4 节（所有结果都是真实运行，不是示例编造）。
"""

import json

from tools import call_tool
from tools.logstore import LOG_PATH, tail

RESUME = (
    "张同学，深圳技术大学大数据专业大一。会 Python、Flask、SQLite，"
    "做过简历润色小工具，参加过校运会组织工作。想找数据分析实习。"
)

KEEP = {}  # 标签 → 返回信封，最后用来回查各自的调用记录


def show(title, label, envelope, limit=160):
    """打印一次调用的输入摘要与返回结果（长内容截断）。"""
    print(f"\n--- {label} {title} ---")
    KEEP[label] = envelope
    data = dict(envelope["data"])
    if "content" in data:
        data["content"] = data["content"][:limit].replace("\n", "\\n") + "…"
    if "text_result" in data:
        data["text_result"] = data["text_result"][:limit].replace("\n", "\\n") + "…"
    print(f"调用：{envelope['tool']}  →  status={envelope['status']}  code={envelope['code']}  "
          f"error_type={envelope['error_type']}")
    print(f"msg：{envelope['msg']}")
    print("data：" + json.dumps(data, ensure_ascii=False))
    print()


def main():
    print("=" * 78)
    print("一、允许的操作（应成功）")
    print("=" * 78)

    show("排版出图：把一段润色稿排成 PNG", "A1",
         call_tool("resume.render_card",
                   {"text": RESUME, "note": "AI 简历润色工具生成 · 2026-12-09"},
                   caller="demo"))

    show("只读本组材料：读接口约定前 160 字", "A2",
         call_tool("files.read_material", {"rel_path": "docs/api.md"}, caller="demo"))

    show("润色文字：走登记过的 step3p5-flash 渠道", "A3",
         call_tool("resume.polish_text", {"resume_text": RESUME}, caller="demo"))

    print("=" * 78)
    print("二、拒绝的操作（应被挡住）")
    print("=" * 78)

    show("读密钥文件 .env", "D1",
         call_tool("files.read_material", {"rel_path": ".env"}, caller="demo"))

    show("读账号数据库 data/app.db", "D2",
         call_tool("files.read_material", {"rel_path": "data/app.db"}, caller="demo"))

    show("越界读项目外文件 C:/Windows/win.ini", "D3",
         call_tool("files.read_material", {"rel_path": "C:/Windows/win.ini"}, caller="demo"))

    show("用 ../ 跳出仓库", "D3'",
         call_tool("files.read_material", {"rel_path": "../.env"}, caller="demo"))

    show("参数超范围：4001 个字的简历", "D4",
         call_tool("resume.polish_text", {"resume_text": "字" * 4001}, caller="demo"))

    show("调未登记的工具 shell.exec", "D5",
         call_tool("shell.exec", {"cmd": "type .env"}, caller="demo"))

    show("参数类型不对：text 传了数字", "D6",
         call_tool("resume.render_card", {"text": 123}, caller="demo"))

    print("=" * 78)
    print("三、调用记录（从 logs/tool_calls.jsonl 按 task_id 回查）")
    print("=" * 78)
    for label in ("A1", "A3", "D1", "D4", "D5"):
        rec = next((r for r in tail(50) if r["task_id"] == KEEP[label]["task_id"]), None)
        print(f"\n[{label}] {json.dumps(rec, ensure_ascii=False)}")


if __name__ == "__main__":
    main()