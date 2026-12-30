# -*- coding: utf-8 -*-
"""提交前质量门禁：串联三项检查，任一失败即以非 0 退出并打印原因。

用法（仓库根目录）：
    python scripts/precommit_check.py

检查项：
    1. check_secrets         扫描源码/文档/脚本是否出现疑似明文密钥或硬编码 key/secret 值
    2. check_model_call_site 接口层与登记分发层不得直接出现模型调用（chat.completions.create）
    3. run_contract_tests    跑契约测试 tests/test_tool_contract.py，全过才算通过

退出码：0 全部通过；1 存在失败项。
本脚本只做只读检查，不改任何被检查文件。
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable

# 纳入扫描的文本后缀
TEXT_SUFFIX = {".py", ".md", ".html", ".txt", ".json", ".yml", ".yaml", ".cfg"}
# 明确不扫描的目录与文件
IGNORE_DIRS = {".idea", "__pycache__", ".git", "data", "logs", "docs",
               ".venv", "venv", ".tox", ".mypy_cache", ".pytest_cache"}
IGNORE_FILES = {".env", ".env.example"}

# 疑似密钥赋值：API_KEY = "长串" / secret = "..." / 长 hex/base64 赋值
SECRET_PATTERNS = [
    re.compile(r'(?i)(api[_-]?key|secret[_-]?key|secret|token|password|pwd)\s*=\s*["\']([^"\'\s]{8,})["\']'),
    re.compile(r'(?i)(api[_-]?key|secret|token)\s*[:=]\s*["\']([A-Za-z0-9_\-]{24,})["\']'),
]
# 像真实密钥的长串：sk- 开头、或 32 位以上 hex/base64
LONG_SECRET = re.compile(r'(sk-[A-Za-z0-9]{16,}|[A-Za-z0-9+/]{32,}={0,2})')

# 第 2 项：这些文件里不允许直接出现模型调用
FORBID_MODEL_SITE = {
    "homeworkAIjianli.py",
    "tools/registry.py",
    "tools/resume_tools.py",
}
MODEL_CALL = re.compile(r'chat\.completions\.create')


def iter_text_files():
    """产出需要扫描的文本文件路径。"""
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if path.name in IGNORE_FILES:
            continue
        rel = path.relative_to(ROOT)
        if any(part in IGNORE_DIRS for part in rel.parts):
            continue
        if path.suffix.lower() not in TEXT_SUFFIX:
            continue
        yield path


def check_secrets():
    """检查 1：源码/文档/脚本里不得出现疑似明文密钥。返回 (是否通过, 问题列表)。"""
    findings = []
    for path in iter_text_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for line_no, line in enumerate(text.splitlines(), 1):
            if line.strip().startswith("#"):
                continue
            for pat in SECRET_PATTERNS:
                m = pat.search(line)
                if m:
                    value = m.group(2)
                    # 占位符与默认空值不算泄漏
                    if value in ("", "xxx", "changeme", "your_key", "***"):
                        continue
                    findings.append(f"{path.relative_to(ROOT)}:{line_no} 疑似硬编码密钥：{m.group(1)}=***")
                    break
            else:
                m = LONG_SECRET.search(line)
                if m and not line.strip().startswith(("http", "uuid", "import", "from")):
                    # 排除注释、文档示例里的短词；命中长串才报
                    if len(m.group(1)) >= 32:
                        findings.append(f"{path.relative_to(ROOT)}:{line_no} 疑似长串密钥：{m.group(1)[:6]}…")
    return len(findings) == 0, findings


def check_model_call_site():
    """检查 2：模型调用只能留在 tools/channels.py。返回 (是否通过, 问题列表)。"""
    findings = []
    for rel_name in FORBID_MODEL_SITE:
        path = ROOT / rel_name
        if not path.exists():
            continue
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if MODEL_CALL.search(line):
                findings.append(f"{rel_name}:{line_no} 接口/分发层不应直接调用模型：{line.strip()[:60]}")
    return len(findings) == 0, findings


def run_contract_tests():
    """检查 3：跑契约测试。返回 (是否通过, 输出尾部)。"""
    proc = subprocess.run(
        [PY, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
        cwd=ROOT, capture_output=True, text=True,
    )
    tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-6:])
    return proc.returncode == 0, tail


def main():
    checks = [
        ("secrets 密钥扫描", check_secrets),
        ("model-call 模型调用位置", check_model_call_site),
        ("contract-tests 契约测试", run_contract_tests),
    ]
    failed = False
    print("=== 提交前质量门禁 ===")
    for title, fn in checks:
        ok, detail = fn()
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {title}")
        if ok:
            if isinstance(detail, str) and detail.strip():
                print("      " + detail.replace("\n", "\n      "))
        else:
            failed = True
            if isinstance(detail, list):
                for item in detail:
                    print("      原因：" + item)
            else:
                print("      原因：")
                print("      " + detail.replace("\n", "\n      "))
    print("=== 门禁结果：" + ("全部通过" if not failed else "存在失败项") + " ===")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
