---
name: personal_finance
version: 1.0.0
author: kris jiang
description: >-
  Local-first personal finance skill / 本地优先的个人理财 Skill。
  Uses JSON for profile data and SQLite for transactions and categories / 使用 JSON 保存个人档案，使用 SQLite 保存交易与分类数据，
  supports natural-language bookkeeping, category inference, queries, nightly summaries, and unusual-spending alerts / 支持自然语言记账、分类推断、查询汇总、夜间总结与异常消费提醒。
metadata:
  tags: [personal-finance, finance, sqlite, budgeting, accounting, local-first]
  category: finance
  runtimes: [openclaw, claude, opencode]
---

## Overview / 概述

This skill is for local-first personal finance tracking. It is designed for natural-language bookkeeping and provides stable rules for profile setup, transaction recording, categorization, querying, and summaries, with user data persisted in local JSON and SQLite.

这个 skill 用于本地优先的个人理财记录。它面向自然语言记账场景，提供稳定的档案初始化、交易记录、分类、查询与汇总规则，并把用户数据持久化到本地 JSON 与 SQLite。

It has two layers:

整体结构分为两层：

- `SKILL.md` 负责行为规则：自然语言解析、分类原则、预览格式、确认规则、查询输出和安全约束。
- `scripts/personal_finance.py` 负责确定性能力：数据目录解析、字段校验、SQLite 初始化、分类持久化、交易写入和只读查询。
- 宿主 agent 或编排器通过 shell 调用 Python 脚本，而不是依赖某个平台专属 metadata。

- `SKILL.md` defines behavioral rules: natural-language parsing, categorization principles, preview format, confirmation rules, query output, and safety constraints.
- `scripts/personal_finance.py` provides deterministic capabilities: data directory resolution, validation, SQLite initialization, category persistence, transaction writes, and read-only queries.
- Host agents or orchestrators are expected to call the Python entrypoint through the shell instead of relying on runtime-specific metadata.

Core capabilities:

核心能力包括：

- 初始化个人理财档案；
- 通过自然语言记录收入与支出；
- 在写入前生成预览并请求确认；
- 将确认后的记录写入本地 SQLite 数据库；
- 管理内置分类与自定义分类；
- 查询今日、本周、本月、分类汇总与明细；
- 提供夜间总结与异常消费提醒；
- 为查询层提供字段约束，便于将自然语言查询安全映射为 SQL。

## Runtime Files / 运行时文件

- `profile.json`：个人档案
- `personal_finance.db`：SQLite 主数据库
- `references/query_schema.json`：查询字段表

Data directory resolution order:

默认数据目录会按以下顺序选择：

1. 环境变量 `PERSONAL_FINANCE_DATA_DIR`
2. skill 目录下的本地数据目录 `personal_finance/`

By default, the runtime creates and uses a local `personal_finance/` data directory. Do not package that runtime data directory when publishing the skill.

默认情况下，运行时会创建并使用本地 `personal_finance/` 数据目录；发布 skill 时不应把该运行时数据目录一并打包。

## Cross-Agent Usage / 跨 Agent 使用方式

- 不把这个 skill 绑定到某个模型专属工具调用协议。
- 统一通过 `python scripts/personal_finance.py <command>` 调用。
- 统一直接读写真实 JSON / SQLite 文件。

- Do not bind this skill to a model-specific tool-calling protocol.
- Use `python scripts/personal_finance.py <command>` as the common entrypoint.
- Read and write real JSON and SQLite files directly.

```bash
python scripts/personal_finance.py init-profile USD 20000 8000 "save more"
python scripts/personal_finance.py ensure-db
python scripts/personal_finance.py read-profile
python scripts/personal_finance.py list-categories
python scripts/personal_finance.py list-transactions 10 expense
python scripts/personal_finance.py write-query-schema
python scripts/personal_finance.py data-dir
```

- 可直接读取本文件中的规则作为 skill 说明。
- 涉及写入、校验、建库或查询时，优先调用 Python 脚本或直接调用其中函数。

- Runtimes can read this file directly as the skill specification.
- For writes, validation, database setup, or querying, prefer calling the Python script or its functions.

- 若这些运行时支持自定义 system prompt / project instructions，可直接复用本文件中的规则部分。
- 若它们只支持命令执行，则只需要暴露 `python scripts/personal_finance.py ...`。
- 若需要把数据放到别处，设置 `PERSONAL_FINANCE_DATA_DIR`。
- 若不设置，则默认在本地创建并使用 `personal_finance/`。

- If a runtime supports custom system prompts or project instructions, reuse the rules in this file directly.
- If it only supports command execution, exposing `python scripts/personal_finance.py ...` is enough.
- To place data elsewhere, set `PERSONAL_FINANCE_DATA_DIR`.
- Otherwise, the runtime uses the local `personal_finance/` directory by default.

## Data Model / 数据结构

### `profile.json`

```json
{
  "monthly_income": 20000,
  "monthly_budget": 8000,
  "goal": "save more",
  "default_currency": "JPY",
  "sex": "",
  "age": "",
  "timezone": "Asia/Hong_Kong",
  "nightly_summary_time": "21:30",
  "large_expense_ratio": 1.5,
  "single_expense_alert_threshold": 500,
  "created_at": "2026-04-26T14:35:00+08:00",
  "updated_at": "2026-04-26T14:35:00+08:00"
}
```

### SQLite Tables and Fields / SQLite 表与字段

`transactions`：
- `id`
- `type`
- `amount`
- `currency`
- `date`
- `merchant`
- `category`
- `payment_method`
- `notes`
- `location`
- `counterparty`
- `created_at`
- `source_text`
- `status`

`categories`：
- `name`
- `definition`
- `parent_category`
- `examples`
- `created_at`

## Core Rules / 核心规则

### 1. Initialize Profile / 初始化档案

- 首次使用时创建 `profile.json` 和 `personal_finance.db`。
- `default_currency` 必填，必须为 3 位大写货币代码，例如 `USD`、`JPY`、`CNY`。
- `monthly_income` 和 `monthly_budget` 为可选非负数值。
- `sex` 和 `age` 可存储，但仅作为档案字段，不参与默认分类推断。
- 若用户未指定 `timezone`，默认使用本地系统时区。
- 若用户未指定夜间总结时间，默认使用 `21:30`。

### 2. Record Transactions / 记录交易

- 未提供货币时，使用 `profile.default_currency`。
- 未提供日期时，默认使用本地时间当天。
- 未提供 `type` 时，根据语义推断为 `expense` 或 `income`。
- 未提供 `merchant` 时，优先从 `source_text` 提取可读短语；若无法判断，则使用 `未命名消费` 或 `未命名收入`。
- 写入前必须展示预览并获得确认。
- 所有时间必须保存为本地时间。
- 未确认前不得执行任何写入。

### 3. Queries / 查询

- 查询明细时使用纯文本 compact 格式，避免依赖复杂 markdown 渲染。
- 第一行固定为：`标题 | 笔数 | 各币种汇总`。
- 后续每条记录一行：`时间 | 商户或摘要 | 金额 货币 | 分类`。
- 默认只展示最近 10 条；超过则显示 `... 其余 N 条省略`。
- 不输出解释性结论句。
- 同一查询若全部为支出或全部为收入，可省略类型字段。
- 必须至少支持：今天花了多少、昨天花了多少、本周支出、本月支出、本月收入、分类汇总、最大一笔消费、某分类在某时段的消费明细、某 merchant 的历史记录、剩余预算。

### 4. SQL Query Constraints / SQL 查询约束

- 查询层应优先读取 `references/query_schema.json` 后再生成 SQL。
- 只允许生成 `SELECT` 查询。
- 默认查询表为 `transactions`。
- 时间范围按本地时间解释。
- 汇总时可按 `currency` 分组，再按 `profile.default_currency` 做换算。
- 不允许执行 `INSERT`、`UPDATE`、`DELETE`、`DROP` 或其他修改语句。

## Field Rules / 字段规则

- `monthly_income`：非负数，可为空。
- `monthly_budget`：非负数，可为空。
- `goal`：自由文本。
- `default_currency`：必填，格式为 3 位大写字母。
- `sex`：可为空。
- `age`：可为空，若填写必须为正整数。
- `timezone`：IANA 时区字符串，默认本地时区。

- `type`：`expense` 或 `income`。
- `amount`：必须为正数。
- `currency`：若缺失则回退为 `profile.default_currency`。
- `date`：标准化为 `YYYY-MM-DD`。
- `merchant`：优先保存人类可读短语。
- `category`：必须来自内置分类或用户自定义分类。
- `payment_method`：可为空，建议值包括 `cash`、`card`、`credit_card`、`debit_card`、`transfer`、`wallet`、`octopus`。
- `notes`：可为空。
- `location`：可为空。
- `counterparty`：可为空，用于礼物、转账、报销、对人付款等场景。
- `source_text`：必须保留原始输入文本，便于复查与重新分类。
- `status`：推荐值为 `draft`、`confirmed`、`saved`、`deleted`、`corrected`。

## Categorization Principles / 分类原则

将每笔交易按“主要消费目的”归类，而不是仅根据某个词面命中归类。

1. 如果用户显式给出 `category`，直接采用。
2. 如果命中用户自定义分类定义或 examples，优先使用自定义分类。
3. 否则根据 `source_text` 判断主要消费目的。
4. `merchant` 和 `notes` 只作为辅助证据，不应覆盖 `source_text` 的主要语义。
5. 如果多个分类都合理，选择最具体、最稳定的分类。
6. 若置信度不足，先给出候选分类并请求确认。
7. 只有在无法可靠判断时才使用 `other`。

- 分类时应先解释为内部推断，不在最终预览中输出冗长推理。
- 不要因为缺少显式关键词就直接归到 `other`。
- 关键词只是辅助证据，不是唯一依据。
- 对中文自然语言输入，应优先理解场景和消费目的，而不是只依赖英文 merchant 名称。

## Built-In Top-Level Categories / 内置一级分类

默认包含以下一级分类：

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

## Category Definitions / 分类定义

### food

**Definition**：为了即时食用或饮用而发生的餐饮消费。

**Include**：正餐、小吃、咖啡、奶茶、外卖、零食、甜品、配送费。

**Exclude**：超市采购的家庭囤货，优先归 `shopping`；聚会门票优先归 `entertainment`。

**Examples**：
- 今天早上买咖啡 25
- 午饭吃拉面 38
- 刚买了杯奶茶 18.5
- 外卖配送费 3.5
- 茶餐厅下午茶 42

### transport

**Definition**：为了移动、通勤、出行而发生的交通费用。

**Include**：打车、公交、地铁、共享单车、停车费、加油、过路费。

**Exclude**：旅行中的酒店与景点消费不归 `transport`，优先归 `travel`。

**Examples**：
- 刚刚打车回家 24.8
- 地铁 3
- 公交车 2
- 共享单车 4
- 停车费 12

### housing

**Definition**：与居住空间本身相关的固定成本。

**Include**：房租、房贷、物业费。

**Exclude**：水电网话费优先归 `utilities`；家具家居用品优先归 `shopping`。

**Examples**：
- 本月房租 5000
- 房贷还款 8600
- 物业管理费 320

### utilities

**Definition**：维持日常生活基础运行的账单和充值。

**Include**：电费、水费、燃气费、网费、宽带费、手机话费、电话充值。

**Exclude**：软件会员和流媒体订阅优先归 `software` 或 `entertainment`。

**Examples**：
- 手机话费充值 40
- 电费 64
- 网费 120
- 电话充值 80

### shopping

**Definition**：以购买和持有商品为主要目的的消费。

**Include**：超市采购、衣物、文具、日用品、电子产品、宠物用品、家居用品。

**Exclude**：即时吃喝优先归 `food`；药品和医疗服务优先归 `health`。

**Examples**：
- 超市买菜 34.6
- 买文具 11.6
- 商场买衣服 399
- 给猫买粮 88
- 买纸巾和日用品 39.5

### health

**Definition**：与医疗、药品、体检、运动健康直接相关的消费。

**Include**：医院、挂号、药房、买药、诊所、体检、健身房、宠物医院。

**Exclude**：保健零食仍归 `food`；运动装备优先归 `shopping`。

**Examples**：
- 药房买药 76
- 医院挂号 35
- 健身房月卡 45
- 宠物医院 240

### entertainment

**Definition**：以娱乐、消遣、休闲体验为主要目的的消费。

**Include**：电影票、影院零食、游戏充值、演出、KTV、游乐园。

**Exclude**：纯软件工具优先归 `software`；学习课程优先归 `education`。

**Examples**：
- 电影票 98
- 影院买爆米花 36
- 游戏充值 20

### travel

**Definition**：与跨城市、跨地区出行和旅行活动直接相关的消费。

**Include**：机票、酒店、旅行交通、旅游景点票。

**Exclude**：日常通勤优先归 `transport`。

**Examples**：
- 机票 1350
- 酒店订金 520
- 旅游的时候吃饭花了 86

### education

**Definition**：以学习、知识获取、培训和考试为主要目的的消费。

**Include**：课程、书籍、培训、教材、考试费。

**Exclude**：纯娱乐订阅不归 `education`。

**Examples**：
- 买了本书 22.5
- 线上课程 49
- 培训班报名费 899

### software

**Definition**：以软件、数字工具或在线服务使用权为主要目的的消费。

**Include**：SaaS 订阅、云盘会员、生产力工具、开发工具会员。

**Exclude**：以娱乐内容消费为主的服务可归 `entertainment`。

**Examples**：
- 云盘会员 9.99
- 开发工具订阅 20
- 笔记软件会员 30

### salary

**Definition**：工资、奖金、报销款等劳动报酬类收入。

**Include**：月薪、绩效、奖金、公司报销到账。

**Exclude**：理财收益不归 `salary`。

**Examples**：
- 工资到账 12000
- 项目奖金 3000

### investment

**Definition**：投资、理财、股息、基金赎回等资产增减相关交易。

**Include**：买基金、股票转入、理财收益、股息收入。

**Exclude**：普通账户转账不归 `investment`。

**Examples**：
- 买基金 2000
- 股息到账 120

### transfer

**Definition**：账户之间或人与人之间的资金划转，不代表真实消费或收入。

**Include**：银行卡互转、提现、转入余额、转给家人。

**Exclude**：购买商品或服务不归 `transfer`。

**Examples**：
- 转到储蓄账户 1000
- 给家里转账 800

### gift

**Definition**：为了赠送、红包、人情往来而发生的支出。

**Include**：礼物、红包、节庆送礼。

**Exclude**：日常购物不归 `gift`。

**Examples**：
- 给朋友买礼物 180
- 发红包 200

### other

**Definition**：无法可靠归入任何其他类别的交易。

**Include**：只有在没有显式分类、没有自定义分类命中、没有足够语义证据时才使用。

**Exclude**：不要把高频生活消费默认归到 `other`。

**Examples**：
- 一笔无法识别用途的临时支付

## Custom Category Rules / 自定义分类规则

- 允许用户创建自定义分类并保存到 `categories` 表。
- 自定义分类必须包含：`name`、`definition`、`parent_category`。
- 推荐同时保存 `examples`。
- 后续分类时，应优先匹配自定义分类定义和 examples，再匹配内置分类。
- 若创建新分类时定义过于模糊，应要求用户补充说明。

## Natural-Language Parsing Rules / 自然语言解析规则

- 优先从 `source_text` 提取交易动作、对象、金额、时间、地点。
- 对“刚刚”“昨天”“今天晚上”“周末”等时间表达，应转成本地日期。
- 对“咖啡 6.25”“午饭 38”“打车回家 24.8”这类极短句，允许用默认货币和当天日期自动补全。
- 对“打车加夜宵一共 66”这类多意图句子，优先请求确认，不要擅自拆分。
- 若输入同时像消费和转账，应优先根据主要语义判断；若无法确定则追问。

## Preview and Confirmation / 预览与确认

写入前必须生成统一预览：

```text
待确认 | expense
日期: 2026-04-27
金额: 38.00 JPY
商户: 午饭吃拉面
分类: food
支付方式: 未提供
地点: 未提供
对方: 未提供
备注: 未提供
```

确认规则：

- 用户明确回复“确认”“保存”“yes”“ok”等，才可写入。
- 用户修改任一字段时，应重新生成预览。
- 用户取消时，不执行写入。

## Query Output / 查询输出

查询明细时使用 compact 纯文本格式：

```text
今天花费 | 3笔 | HKD 40.00 | JPY 39.25
03:33 | 手机话费充值 | 40.00 HKD | utilities
03:24 | 午饭吃拉面 | 33.00 JPY | food
02:46 | 咖啡 | 6.25 JPY | food
```

输出规则：

- 第一行为标题、笔数和各币种汇总。
- 明细每条一行。
- 缺失商户显示 `未命名消费` 或 `未命名收入`。
- 不使用 ASCII 条形图、长分隔线、emoji、markdown 表格。
- 只在必要时显示 `type`。

## Nightly Summary and Alerts / 夜间总结与异常提醒

- 支持按 `profile.nightly_summary_time` 运行每日总结。
- 总结内容包括：今日收入、今日支出、分类摘要、最大交易、预算剩余。
- 若今日总支出显著高于昨日，触发提醒。
- 若单笔支出超过 `single_expense_alert_threshold`，触发提醒。
- 若昨日接近 0 支出，不要机械用倍数比较，应改用最近 7 天平均值作为参考。

## Data Quality and Constraints / 数据质量与约束

- 写入前检查是否可能为重复记录，建议比较 `amount + currency + date + source_text`。
- 遇到非法金额、非法货币代码、无效日期时，必须要求更正。
- 对低置信度分类，不要静默归 `other`，应优先请求确认。
- 删除和修改记录时，优先使用状态更新或修正记录，不建议直接物理删除。
- 不使用 CSV 作为运行时主存储。
- 不自动迁移旧 CSV。
- 用户数据必须保存在运行时数据目录，不得混入说明文档、脚本或参考文件。
- 不应在未确认的情况下执行写入。
- 查询层只允许只读 SQL。

## Test Cases / 测试样例

以下样例应能被正确理解和分类：

- `今天早上买咖啡 6.25` -> `food`
- `午饭吃拉面花了 38` -> `food`
- `刚刚打车回家 24.8` -> `transport`
- `手机话费充值 40` -> `utilities`
- `药房买药 76` -> `health`
- `买了本书 22.5` -> `education`
- `给朋友买礼物 180` -> `gift`
- `给猫买粮 88` -> `shopping`
- `云盘会员 9.99` -> `software`
- `工资到账 12000` -> `salary`

## Execution Principles / 执行原则

当用户提出与个人收支相关的请求时：

1. 先判断是初始化、记账、查询、建分类还是修改记录。
2. 若是记账，优先抽取结构化字段并完成分类。
3. 若信息不足，只追问必要字段。
4. 任何写入前必须预览并确认。
5. 查询时使用 compact 输出，不做冗长解释。
