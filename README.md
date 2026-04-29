# Personal Finance Skill / 个人理财 Skill

`personal_finance` is a lightweight, local-first personal-finance skill for natural-language expense tracking.

`personal_finance` 是一个轻量、数据本地优先的个人理财 Skill，适合自然语言记账场景。

It combines:

- agent instructions in `SKILL.md` for natural-language accounting, category inference, confirmation-before-write, summaries, and query behavior
- a Python helper in `scripts/personal_finance.py` for deterministic storage, validation, schema export, and SQLite access

它由两部分组成：

- `SKILL.md`：定义自然语言记账、分类推断、写入前确认、汇总与查询行为
- `scripts/personal_finance.py`：提供确定性的存储、校验、schema 导出与 SQLite 访问能力

The skill is designed for users who want a simple, inspectable setup without depending on external finance services.

这个 skill 面向希望使用简单、可审计、本地可检查方案的用户，不依赖外部理财服务。

## What It Does / 功能概览

- initializes a local finance profile in `profile.json`
- stores transactions and categories in a local SQLite database
- seeds built-in categories for common personal-finance use cases
- supports natural-language bookkeeping workflows through the skill instructions
- enforces confirmation before writes at the instruction level
- exposes a read-only SQL query path for safe query generation
- supports nightly summary and unusual-spending alert rules in the instruction layer

- 在 `profile.json` 中初始化个人理财档案
- 在本地 SQLite 中保存交易与分类数据
- 预置常见个人理财内置分类
- 通过 `SKILL.md` 支持自然语言记账流程
- 在指令层强制执行写入前确认
- 提供只读 SQL 查询入口，便于安全生成查询
- 在指令层支持夜间总结与异常消费提醒

## Architecture / 结构

This skill intentionally separates responsibilities:

- `SKILL.md`
  defines behavior, classification rules, preview format, confirmation rules, compact query output, and safety constraints
- `scripts/personal_finance.py`
  handles data directory resolution, profile validation, SQLite schema creation, category seeding, transaction normalization, and read-only query execution
- `references/query_schema.json`
  constrains query generation for agents mapping natural language to SQL
- `references/builtin_categories.json`
  contains the built-in category catalog and examples

这个 skill 明确分离了职责：

- `SKILL.md`
  负责行为规则、分类原则、预览格式、确认规则、紧凑查询输出和安全约束
- `scripts/personal_finance.py`
  负责数据目录解析、档案校验、SQLite 初始化、分类写入、交易标准化和只读查询执行
- `references/query_schema.json`
  约束 agent 将自然语言映射为 SQL 时可使用的字段与表
- `references/builtin_categories.json`
  保存内置分类定义与示例

That split matters: the Python script is not a full natural-language parser by itself. The host agent is expected to follow `SKILL.md`, infer structure from user input, show a preview, and only then call the storage layer.

这个划分很重要：Python 脚本本身不是完整的自然语言解析器。宿主 agent 需要遵循 `SKILL.md`，先从用户输入中提取结构化字段、展示预览、获得确认，然后再调用存储层。

## Runtime Files / 运行时文件

The skill creates and uses these runtime files:

- `profile.json`
- `personal_finance.db`

运行时会创建并使用以下文件：

- `profile.json`
- `personal_finance.db`

Reference files shipped with the skill:

- `references/query_schema.json`
- `references/builtin_categories.json`

随 skill 一起发布的参考文件：

- `references/query_schema.json`
- `references/builtin_categories.json`

Data directory resolution order:

1. `PERSONAL_FINANCE_DATA_DIR`
2. local default directory: `personal_finance/`

数据目录解析顺序：

1. `PERSONAL_FINANCE_DATA_DIR`
2. 本地默认目录：`personal_finance/`

Do not publish packaged runtime data. The generated `personal_finance/` directory should stay out of the distributed skill bundle.

不要把运行时数据一并发布。生成出来的 `personal_finance/` 目录应排除在分发包之外。

## Commands / 命令

The skill exposes a small CLI surface:

这个 skill 暴露了一个小型 CLI 接口：

```bash
python scripts/personal_finance.py init-profile USD 20000 8000 "save more"
python scripts/personal_finance.py ensure-db
python scripts/personal_finance.py read-profile
python scripts/personal_finance.py list-categories
python scripts/personal_finance.py list-transactions 10 expense
python scripts/personal_finance.py write-query-schema
python scripts/personal_finance.py data-dir
```

## Example Workflow / 示例流程

1. Initialize the profile.
2. Let the host agent parse a user message such as `今天早上买咖啡 25`.
3. The agent infers fields and category using the rules in `SKILL.md`.
4. The agent shows a preview and waits for confirmation.
5. After confirmation, the agent writes the normalized transaction into SQLite.
6. Later queries use the compact text format defined in `SKILL.md`.

1. 初始化档案。
2. 让宿主 agent 解析类似 `今天早上买咖啡 25` 的用户输入。
3. agent 按照 `SKILL.md` 的规则推断字段与分类。
4. agent 展示预览并等待确认。
5. 用户确认后，agent 将标准化交易写入 SQLite。
6. 后续查询按 `SKILL.md` 中定义的紧凑文本格式输出。

## Built-In Categories / 内置分类

The skill includes these built-in top-level categories:

这个 skill 提供以下内置一级分类：

- `food`
- `transport`
- `housing`
- `utilities`
- `shopping`
- `health`
- `entertainment`
- `travel`
- `education`
- `software`
- `salary`
- `investment`
- `transfer`
- `gift`
- `other`

Custom categories are also supported and stored in the `categories` table.

也支持自定义分类，并保存在 `categories` 表中。

## Safety Model / 安全模型

- user data stays local in JSON and SQLite
- writes should only happen after explicit confirmation
- query generation should consult `references/query_schema.json`
- only `SELECT` queries are allowed through the SQL helper
- user data must not be mixed into docs, scripts, or reference assets

- 用户数据保留在本地 JSON 和 SQLite 中
- 只有在用户明确确认后才允许写入
- 生成查询前应先参考 `references/query_schema.json`
- SQL helper 只允许执行 `SELECT`
- 用户数据不得混入文档、脚本或参考资源

## Best Fit / 适用场景

This skill is a good fit if you want:

- local-first expense tracking
- natural-language bookkeeping through an agent
- a transparent SQLite schema you can inspect directly
- a portable skill that is not tied to one orchestration runtime

如果你需要以下能力，这个 skill 会比较合适：

- 本地优先的消费记录
- 通过 agent 进行自然语言记账
- 可直接检查的透明 SQLite schema
- 不绑定单一编排运行时的可移植 skill

It is not a full bank-sync product, and it does not depend on external finance APIs.

它不是银行同步产品，也不依赖外部金融 API。

## Repository Layout / 仓库结构

```text
.
├─ SKILL.md
├─ README.md
├─ scripts/
│  └─ personal_finance.py
└─ references/
   ├─ builtin_categories.json
   └─ query_schema.json
```

## Publishing Note / 发布说明

For Skill Hub, describe this as a local-first personal-finance skill with:

- instruction-driven natural-language bookkeeping
- deterministic Python storage helpers
- SQLite-backed transaction history
- built-in and custom category support
- read-only query constraints for safer agent SQL generation

在 Skill Hub 中，建议这样描述它：

- 以指令规则驱动的自然语言记账能力
- 确定性的 Python 存储辅助层
- 基于 SQLite 的本地交易历史
- 内置分类与自定义分类支持
- 面向更安全 agent SQL 生成的只读查询约束
