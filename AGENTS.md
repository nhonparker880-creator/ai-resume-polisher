# AGENTS.md — 本组 harness 规则（对人和 AI 助手同时生效）

> 本文件是实验 6「过程约束与质量门禁」的规则底稿。规则位置：仓库根 `AGENTS.md`，
> 规则副本 ` .cursor/rules/harness.mdc`；机器检查脚本在 `scripts/` 目录。
> 最后更新：2026-12-16

## 一、规则清单（Must / Must Not）

### R1 允许改动的目录与模块
- **Must**：功能代码改动只能落在 `tools/`、`tests/`、`templates/`、`docs/`、`scripts/`、
  `homeworkAIjianli.py`、`AGENTS.md`、`CONTEXT.md`；新增脚本放 `scripts/`。
- **允许清单**：登记表、工具实现、契约测试、页面模板、接口文档、规则文件。

### R2 禁止改动的地方
- **Must Not**：不手改 `data/app.db`、`data/sessions/`、`logs/tool_calls.jsonl` 等运行时产物；
  不删 `.gitignore`、不把 `data/`、`.env` 纳入版本库。
- **Must Not**：不为了让门禁通过而修改门禁脚本或删除检查项；门禁本身有错时单独提交修改并写明理由。

### R3 密钥与依赖禁令
- **Must Not**：代码、文档、报告、日志里出现明文密钥、口令、`API_KEY` 的实际值；
  密钥只从 `.env` 读，`.env` 不进仓库（由 `.gitignore` 排除）。
- **Must Not**：新增第三方依赖前先在 `CONTEXT.md` 技术栈里登记；本项目固定
  Python 3.11 + Flask + Flask-Session + SQLite + Pillow + openai SDK，不引入 pytest。
- **Must Not**：接入来源不明的远程服务；唯一外部调用是校内模型接口。

### R4 模型调用位置
- **Must**：调用大模型的代码只允许出现在 `tools/channels.py`；接口层
  `homeworkAIjianli.py` 与工具登记/分发层不得直接出现 `chat.completions.create`。
- 这条规则来自第 5 次报告复盘：接口层一度直接调模型，导致工具层无法统一收口日志与错误类型。

### R5 怎样算一次改动通过（验收步骤）
1. 本机用 Python 3.11 跑门禁：`python scripts/precommit_check.py`；
2. 门禁必须全绿（密钥扫描、模型调用位置扫描、契约测试三项都过）；
3. 改动涉及工具层时，契约测试 `tests/test_tool_contract.py` 按文档约定核对字段与错误种类；
4. 改动当天更新 `CONTEXT.md` 的「现状」与「下一步」。

## 二、规则与检查的对应关系

| 规则 | 由哪一项检查把关 | 检查位置 | 没有检查、只能靠自觉的部分 |
| --- | --- | --- | --- |
| R1 允许改动目录 | 自觉：门禁不拦截改动落点；评审时按本表核对 | — | 新增文件放哪、是否在允许清单内 |
| R2 禁止改运行时产物 | 自觉：`data/`、`logs/` 不在本次门禁扫描范围 | — | 运行时文件是否被手改 |
| R3 密钥禁令 | 门禁第 1 项 `check_secrets`：扫描源码/文档/脚本是否泄漏疑似密钥值 | `scripts/precommit_check.py` | 密钥是否误写进对话记录 |
| R3 依赖禁令 | 自觉：不扫描 `requirements`，靠 `CONTEXT.md` 技术栈约束 | — | 是否新增未登记依赖 |
| R4 模型调用位置 | 门禁第 2 项 `check_model_call_site`：接口层不得出现模型调用 | `scripts/precommit_check.py` | 工具层内部是否拆错渠道文件 |
| R5 改动通过 | 门禁第 3 项：跑测试 31 项（契约 23 + 接口级 8）；失败即不通过 | `scripts/precommit_check.py` | 人工浏览页面的主路径是否回归 |

## 三、规则底稿生成与人工修改说明

- 规则初稿由 AI 助手按实验 6 要求生成，人工复核后做了以下修改：
  1. 把笼统的「不能改不该改的文件」拆成 R1（允许目录）和 R2（禁止产物）两条，落点可核对；
  2. 补充 R4「模型只在渠道层调用」，依据是本项目第 5 次报告真实复盘过的越界问题；
  3. 在对应关系表里如实标注：R1、R2、依赖登记目前没有机器检查，只能靠自觉和评审，
     不冒充已被门禁拦住；
  4. 验收命令改为本组实际使用的 Python 3.11 与 `unittest` 命令。
