# -*- coding: utf-8 -*-
"""接口层回归测试：鉴权、材料接口的拒绝码、登录后读材料。

与 tests/test_tool_contract.py 的分工：
- 契约测试只管「工具层」按 docs/工具契约.md 返回什么；
- 本文件管「接口层」把工具层的结果正确转成 HTTP，尤其是拒绝码不能退化成 500。

不依赖真实 .env：导入主程序前先塞入测试用环境变量，load_dotenv 不会覆盖已存在的变量，
所以这组用例在另一台电脑上没配 .env 也能跑。
"""

import os
import unittest

os.environ.setdefault("SECRET_KEY", "test-only-secret-not-real")
os.environ.setdefault("API_KEY", "test-only-key-not-real")
os.environ.setdefault("BASE_URL", "http://127.0.0.1:9/v1")

import homeworkAIjianli as app_module  # noqa: E402


class RouteAuthTest(unittest.TestCase):
    """未登录访问：页面跳转、接口 401。"""

    def setUp(self):
        self.app = app_module.app
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def test_page_redirects_to_login(self):
        resp = self.client.get("/resume")
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/login", resp.headers["Location"])

    def test_upload_requires_login(self):
        resp = self.client.post("/api/resume/upload", data={"resume_text": "五个字以上的一段简历"})
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.get_json()["code"], 401)

    def test_material_requires_login(self):
        resp = self.client.get("/api/material", query_string={"rel_path": "docs/api.md"})
        self.assertEqual(resp.status_code, 401)


class MaterialRouteTest(unittest.TestCase):
    """登录后调材料接口：拒绝码要原样透出，不能变成 500。"""

    def setUp(self):
        self.app = app_module.app
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        with self.client.session_transaction() as sess:
            sess["user_id"] = 1
            sess["username"] = "route-test"

    def _get(self, rel_path):
        return self.client.get("/api/material", query_string={"rel_path": rel_path})

    def test_read_docs_ok(self):
        resp = self._get("docs/api.md")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertGreater(body["chars"], 0)
        self.assertTrue(body["content"].startswith("#"))

    def test_env_denied_secret(self):
        resp = self._get(".env")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.get_json()["code"], 403)

    def test_traversal_denied_path(self):
        resp = self._get("../docs/api.md")
        self.assertEqual(resp.status_code, 403)

    def test_db_denied_secret(self):
        resp = self._get("data/app.db")
        self.assertEqual(resp.status_code, 403)

    def test_missing_param_bad_request(self):
        resp = self.client.get("/api/material")
        self.assertEqual(resp.status_code, 400)


if __name__ == "__main__":
    unittest.main()
