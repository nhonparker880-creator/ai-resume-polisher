# README — AI 简历润色工具

## 本地运行

1. 依赖：Python 3.11，安装 `flask`、`flask-session`、`openai`、`Pillow`、`python-dotenv`。
2. 根目录准备 `.env`（不进仓库），写入 `SECRET_KEY`、`BASE_URL`、`API_KEY`。
3. 启动：`python homeworkAIjianli.py`，本机访问 `http://127.0.0.1:5000`。

## 测试与门禁

契约测试（不引入 pytest）：

```
python -m unittest discover -s tests -t . -v
```

提交前质量门禁（串联密钥扫描、模型调用位置扫描、契约测试三项，任一失败即以非 0 退出）：

```
python scripts/precommit_check.py
```

- 检查 1 `check_secrets`：扫描源码/文档/脚本是否出现疑似明文密钥赋值。
- 检查 2 `check_model_call_site`：接口层与登记分发层不得直接出现 `chat.completions.create`，模型调用只能留在 `tools/channels.py`。
- 检查 3 `run_contract_tests`：跑 `tests/test_tool_contract.py`，全部通过才算放行。

规则文件：`AGENTS.md`（对人和 AI 助手同时生效）；规则副本在 `.cursor/rules/harness.mdc`。
