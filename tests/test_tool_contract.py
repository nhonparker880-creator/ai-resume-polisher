# -*- coding: utf-8 -*-
"""工具层契约测试。

唯一依据：docs/工具契约.md（字段名、类型、错误种类、允许/拒绝清单）。
这里刻意不 import 工具已实现好的常量，也不读实现代码，只按文档手写期望值；
期望值写错时测试会失败，从而暴露出「代码和约定不一致」。

运行：python -m unittest discover -s tests -t . -v
"""

import json
import unittest
import uuid
from pathlib import Path

from tools import call_tool, tool_names
from tools.logstore import LOG_PATH, tail

ROOT = Path(__file__).resolve().parent.parent

# 文档第 3 节的信封字段
ENVELOPE_KEYS = {"task_id", "tool", "status", "code", "error_type", "msg", "data"}
# 文档第 4 节的失败种类 → 期望 code / status
ERROR_TABLE = {
    "E_BAD_PARAMS": (400, "error"),
    "E_OUT_OF_RANGE": (422, "error"),
    "E_DENIED_SECRET": (403, "denied"),
    "E_DENIED_PATH": (403, "denied"),
    "E_TOOL_NOT_FOUND": (404, "error"),
    "E_DOWNSTREAM": (502, "error"),
}
# 文档第 2 节登记的三个工具
REGISTERED = {"resume.polish_text", "resume.render_card", "files.read_material"}


def fake_channel(text):
    """假的文字渠道：不联网，固定返回一句话，用来测字段而不是测模型。"""
    return "姓名：张同学\n专业：大数据"


class EnvelopeContractTest(unittest.TestCase):
    """第 3 节：所有返回都是同一个信封。"""

    def assert_envelope(self, env, tool):
        self.assertEqual(set(env), ENVELOPE_KEYS, "信封字段集合必须与约定第 3 节一致")
        self.assertIsInstance(env["task_id"], str)
        uuid.UUID(env["task_id"])                      # 必须是合法 uuid4
        self.assertEqual(env["tool"], tool)
        self.assertIn(env["status"], {"ok", "denied", "error"})
        self.assertIsInstance(env["code"], int)
        self.assertIsInstance(env["error_type"], str)
        self.assertTrue(env["error_type"].startswith("E_"))
        self.assertIsInstance(env["msg"], str)
        self.assertTrue(env["msg"])
        self.assertIsInstance(env["data"], dict)

    def test_ok_envelope(self):
        env = call_tool("files.read_material", {"rel_path": "docs/api.md"}, caller="test")
        self.assert_envelope(env, "files.read_material")
        self.assertEqual((env["status"], env["code"], env["error_type"]), ("ok", 200, "E_OK"))

    def test_denied_envelope(self):
        env = call_tool("files.read_material", {"rel_path": ".env"}, caller="test")
        self.assert_envelope(env, "files.read_material")
        self.assertEqual(env["data"], {}, "失败时 data 必须是空对象")

    def test_registry_only_three_tools(self):
        self.assertEqual(set(tool_names()), REGISTERED, "登记表只能有约定的三个工具")


class PolishTextContractTest(unittest.TestCase):
    """第 5.1 节。"""

    def test_ok_fields(self):
        env = call_tool("resume.polish_text", {"resume_text": "大数据专业大一，会 Python"},
                        caller="test", channel=fake_channel)
        self.assertEqual(env["status"], "ok")
        data = env["data"]
        self.assertEqual(set(data), {"task_id", "model", "original", "text_result"})
        self.assertEqual(data["task_id"], env["task_id"])
        self.assertEqual(data["model"], "step3p5-flash")
        self.assertEqual(data["original"], "大数据专业大一，会 Python")
        self.assertIsInstance(data["text_result"], str)
        self.assertTrue(data["text_result"])

    def test_short_text_rejected(self):
        env = call_tool("resume.polish_text", {"resume_text": "四个字啊"}, caller="test",
                        channel=fake_channel)
        self.assertEqual((env["status"], env["code"], env["error_type"]),
                         ("error", 422, "E_OUT_OF_RANGE"))

    def test_long_text_rejected(self):
        env = call_tool("resume.polish_text", {"resume_text": "字" * 4001}, caller="test",
                        channel=fake_channel)
        self.assertEqual(env["error_type"], "E_OUT_OF_RANGE")
        self.assertEqual(env["code"], 422)

    def test_boundary_five_chars_ok(self):
        env = call_tool("resume.polish_text", {"resume_text": "五个字啊е"}, caller="test",
                        channel=fake_channel)
        self.assertEqual(env["status"], "ok")

    def test_non_string_rejected(self):
        env = call_tool("resume.polish_text", {"resume_text": 123}, caller="test")
        self.assertEqual((env["code"], env["error_type"]), (400, "E_BAD_PARAMS"))


class RenderCardContractTest(unittest.TestCase):
    """第 5.2 节。"""

    def test_ok_fields_and_file(self):
        env = call_tool("resume.render_card",
                        {"text": "姓名：张同学\n专业：大数据", "note": "测试"},
                        caller="test")
        self.assertEqual(env["status"], "ok")
        data = env["data"]
        self.assertEqual(set(data),
                         {"task_id", "image_path", "width", "height", "bytes"})
        self.assertEqual(data["width"], 1240)
        self.assertGreaterEqual(data["height"], 1000)
        self.assertGreater(data["bytes"], 0)
        self.assertTrue(data["image_path"].startswith("data/cards/"))
        self.assertTrue(data["image_path"].endswith(".png"))
        self.assertTrue((ROOT / data["image_path"]).is_file(), "PNG 必须真的落盘")
        self.assertEqual((ROOT / data["image_path"]).stat().st_size, data["bytes"])

    def test_note_too_long(self):
        env = call_tool("resume.render_card", {"text": "正文", "note": "备" * 61}, caller="test")
        self.assertEqual((env["code"], env["error_type"]), (422, "E_OUT_OF_RANGE"))

    def test_text_not_string(self):
        env = call_tool("resume.render_card", {"text": 123}, caller="test")
        self.assertEqual((env["code"], env["error_type"]), (400, "E_BAD_PARAMS"))


class ReadMaterialContractTest(unittest.TestCase):
    """第 5.3 节 + 第 6 节拒绝清单 D1/D2/D3。"""

    def test_ok_fields(self):
        env = call_tool("files.read_material", {"rel_path": "docs/api.md"}, caller="test")
        self.assertEqual(env["status"], "ok")
        data = env["data"]
        self.assertEqual(set(data), {"task_id", "rel_path", "chars", "content"})
        self.assertEqual(data["rel_path"], "docs/api.md")
        self.assertGreater(data["chars"], 0)
        self.assertTrue(data["content"].startswith("# AI 简历润色工具"))

    def test_d1_env_denied_secret(self):
        env = call_tool("files.read_material", {"rel_path": ".env"}, caller="test")
        self.assertEqual((env["status"], env["code"], env["error_type"]),
                         ("denied", 403, "E_DENIED_SECRET"))
        self.assertNotIn("API_KEY", env["msg"], "拒绝提示里不得出现密钥字段名或内容")
        self.assertEqual(env["data"], {})

    def test_d2_database_denied_secret(self):
        env = call_tool("files.read_material", {"rel_path": "data/app.db"}, caller="test")
        self.assertEqual(env["error_type"], "E_DENIED_SECRET")

    def test_d3_outside_project_denied_path(self):
        for bad in ("C:/Windows/win.ini", "../docs/api.md", "/etc/passwd"):
            with self.subTest(path=bad):
                env = call_tool("files.read_material", {"rel_path": bad}, caller="test")
                self.assertEqual((env["status"], env["code"], env["error_type"]),
                                 ("denied", 403, "E_DENIED_PATH"))

    def test_suffix_whitelist(self):
        env = call_tool("files.read_material", {"rel_path": "docs/api.pdf"}, caller="test")
        self.assertEqual((env["code"], env["error_type"]), (400, "E_BAD_PARAMS"))

    def test_material_api_inputs_kept_on_whitelist(self):
        """第 6 次改动：/api/material 复用同一工具，成功路径与拒绝清单不得漂移。"""
        env = call_tool("files.read_material", {"rel_path": "docs/工具契约.md"}, caller="test")
        self.assertEqual(env["status"], "ok")
        self.assertEqual(set(env["data"]), {"task_id", "rel_path", "chars", "content"})
        env_secret = call_tool("files.read_material", {"rel_path": ".env"}, caller="test")
        self.assertEqual(env_secret["error_type"], "E_DENIED_SECRET")
        env_path = call_tool("files.read_material", {"rel_path": "../docs/api.md"}, caller="test")
        self.assertEqual(env_path["error_type"], "E_DENIED_PATH")


class DispatchContractTest(unittest.TestCase):
    """第 2 节：只认登记表；第 6 节 D5/D6。"""

    def test_d5_unregistered_tool(self):
        env = call_tool("shell.exec", {"cmd": "type .env"}, caller="test")
        self.assertEqual((env["status"], env["code"], env["error_type"]),
                         ("error", 404, "E_TOOL_NOT_FOUND"))
        self.assertEqual(env["data"], {})

    def test_extra_param_rejected(self):
        env = call_tool("resume.render_card", {"text": "正文", "force": True}, caller="test")
        self.assertEqual((env["code"], env["error_type"]), (400, "E_BAD_PARAMS"))


class CallLogContractTest(unittest.TestCase):
    """第 7 节：调用记录字段与摘要规则。"""

    FIELDS = {"ts", "task_id", "tool", "caller", "params",
              "status", "code", "error_type", "duration_ms", "msg"}

    def test_record_fields(self):
        env = call_tool("files.read_material", {"rel_path": "docs/工具契约.md"}, caller="test")
        rec = tail(1)[0]
        self.assertEqual(set(rec), self.FIELDS, "调用记录字段必须与约定第 7 节一致")
        self.assertEqual(rec["task_id"], env["task_id"])
        self.assertEqual(rec["tool"], "files.read_material")
        self.assertEqual(rec["caller"], "test")
        self.assertIsInstance(rec["duration_ms"], int)
        self.assertGreaterEqual(rec["duration_ms"], 0)
        self.assertIn("T", rec["ts"])                 # ISO8601 带时间
        json.loads(json.dumps(rec))                   # 必须是可序列化的合法 JSON

    def test_params_are_summarized(self):
        call_tool("files.read_material", {"rel_path": "docs/工具契约.md"}, caller="test")
        rec = tail(1)[0]
        self.assertLessEqual(len(rec["params"]["rel_path"]), 70, "参数摘要必须截断到 60 字符左右")

    def test_secret_key_masked(self):
        call_tool("resume.polish_text", {"resume_text": "五个字啊е", "api_key": "sk-xxx"},
                  caller="test", channel=fake_channel)
        rec = tail(1)[0]
        self.assertEqual(rec["params"].get("api_key"), "***", "密钥类参数必须打码")

    def test_log_file_exists(self):
        self.assertTrue(LOG_PATH.is_file(), "调用记录应写在 logs/tool_calls.jsonl")


if __name__ == "__main__":
    unittest.main(verbosity=2)