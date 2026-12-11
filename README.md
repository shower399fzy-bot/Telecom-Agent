# TelecomAgent｜电信客服与业务办理 Agent

TelecomAgent 是一个基于 **NanoHarness** 和 OpenAI 兼容模型接口的电信客服系统。用户可以通过对话查询话费余额、当前套餐和国际漫游状态，也可以发起充值、办理或更换套餐、开通或关闭漫游。系统通过 MCP 对接模拟运营商，使用 MySQL 保存账户、会话和办理记录，并在网页中实时展示工具调用进度、业务确认卡和办理结果。

## 项目亮点

- **模型驱动的工具调用**。NanoHarness 将模型、工具和结果反馈串成执行循环。Agent 按白名单调用运营商 MCP 查询工具，并根据查询结果决定下一步。套餐办理和网络排障指引通过 Skill 按需加载。
- **多轮业务办理**。用户选定套餐后可以直接发起办理。余额不足时，Agent 引导用户充值，并在充值成功后接回原套餐流程，再次提请用户确认。
- **带确认的业务写入**。充值、套餐变更和漫游切换先生成待确认请求，用户确认后由后端提交。运营商使用 MySQL 行锁和幂等键处理重复提交，并支持按原业务编号核实结果。
- **可追踪的对话体验**。FastAPI 通过 SSE 推送模型调用、工具执行和最终回复。React 前端展示进度和确认卡，并在充值或套餐确认后接收 Agent 的跟进消息。

## 系统结构

```mermaid
flowchart LR
    Web["React · TypeScript · Vite"] -->|"聊天 SSE / 业务确认 API"| API["FastAPI 客服后端"]
    API --> Agent["NanoHarness Agent"]
    Agent -->|"账户、套餐、漫游查询"| MCP["FastMCP"]
    MCP --> Operator["模拟运营商"]
    API -->|"用户确认后提交办理"| Operator
    API --> PlatformDB[("MySQL 客服平台库")]
    Operator --> OperatorDB[("MySQL 模拟运营商库")]
```

| 模块 | 位置 |
| --- | --- |
| 客服 API、流式事件与确认接口 | [`app/api/`](app/api) |
| Agent 组装、工具注册与 Skills | [`app/agent_nano/`](app/agent_nano) |
| 模拟运营商、MCP Server 和账务处理 | [`app/operator/`](app/operator) |
| React 聊天页面和确认卡 | [`frontend/`](frontend) |
| 业务回归、并发测试与模型评测 | [`tests/`](tests) |

## 本地运行

需要 **Python 3.11、uv、MySQL 8 和 Node.js 24**。运行对话时还需要 OpenAI 兼容服务的 API Key 和模型名。

### 1. 配置数据库与模型

在 MySQL 中用管理员账号创建两个库，并给应用账号授予这两个库的建表及读写权限。

```sql
CREATE DATABASE IF NOT EXISTS telecom_agent CHARACTER SET utf8mb4;
CREATE DATABASE IF NOT EXISTS telecom_operator_mock CHARACTER SET utf8mb4;
```

在项目根目录创建 `.env`。填入自己的模型和 MySQL 配置。本示例使用硅基流动的兼容接口。

```dotenv
APP_ENV=development
MODEL_BASE_URL=https://api.siliconflow.cn/v1
MODEL_NAME=deepseek-ai/DeepSeek-V4.1-Flash
MODEL_API_KEY=

MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=telecom
MYSQL_PASSWORD=
MYSQL_DATABASE=telecom_agent
MYSQL_DATABASE_MOCK=telecom_operator_mock
TELECOM_API_BASE_URL=http://127.0.0.1:3000
```

`MYSQL_DATABASE` 保存客服用户和会话，`MYSQL_DATABASE_MOCK` 保存模拟运营商的账户和账目。真实凭证保存在本地 `.env`，该文件已被 Git 忽略。

### 2. 启动服务

在根目录安装 Python 依赖，再开两个终端分别启动运营商和客服后端。

```bash
uv sync --locked
uv run --locked telecom-operator-ac  # 模拟运营商与 MCP，端口 3000
```

```bash
uv run --locked telecom-agent-ac     # 客服 API，端口 3001
```

两个服务会在首次启动时创建各自数据库里的表。已有旧版数据库升级时，可参考 [`migrations/`](migrations) 下对应的迁移脚本。

### 3. 创建演示数据和登录账号

在新建的**模拟运营商库**执行下面的 SQL，可建立一个余额为 30 元的测试账户和两个套餐。若 `.env` 中配置了不同的库名，调整 `USE` 语句。

```sql
USE telecom_operator_mock;

INSERT INTO packages (package_id, package_detail, supported_regions, package_price, package_type) VALUES
    ('DEMO-20', '5 GB 流量，50 分钟通话，有效期30天', JSON_ARRAY('中国'), 20, 'domestic'),
    ('DEMO-60', '20 GB 流量，100 分钟通话，有效期30天', JSON_ARRAY('中国'), 60, 'domestic');

INSERT INTO accounts (phone_number, line_id, customer_name, balance, package_id) VALUES
    ('13000000001', 'DEMO-LINE-001', '演示用户', 30, 'DEMO-20');

INSERT INTO roaming (line_id, phone_number, roaming_enabled) VALUES
    ('DEMO-LINE-001', '13000000001', 0);
```

在客服平台创建同手机号的登录账号，按提示设置密码。

```bash
uv run --locked python -m app.db.create_user 13000000001 演示用户 --line-id DEMO-LINE-001 --set-password
```

### 4. 打开前端

```bash
cd frontend
npm ci
npm run dev
```

打开 <http://127.0.0.1:5173> 登录。客服接口文档在 <http://127.0.0.1:3001/docs>，运营商接口文档在 <http://127.0.0.1:3000/docs>。

**演示流程**　先问「我的话费余额和当前套餐是什么？」再说「帮我办理 `DEMO-60`」。确认后会提示余额不足。接着明确说「给我充值 30 元」，完成充值确认后回复「继续办理原套餐」，并在新确认卡上确认办理。

## Docker Compose

在 Docker Desktop 上，也可以从项目根目录构建并启动三个服务。

```bash
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8080/api/health
```

打开 <http://127.0.0.1:8080>。Compose 启动前端 Nginx、客服后端和模拟运营商，两个后端通过 `host.docker.internal` 连接宿主机上的 MySQL。启动前完成数据库和 `.env` 配置，并确保容器可以连接宿主机 MySQL。首次演示仍需初始化运营商数据和登录账号，容器内开户命令如下。

```bash
docker compose exec agent python -m app.db.create_user 13000000001 演示用户 --line-id DEMO-LINE-001 --set-password
```

## 测试与评测

```bash
# 离线回归，使用独立测试库和模拟模型
uv run --locked pytest -q

# 真实模型工作流评测，使用合成账户和测试库
uv run --locked pytest -m "real_model and not benchmark" --real-model -q

# 跑一轮固定场景，并导出含逐场景判定的 JUnit XML
uv run --locked pytest tests/test_agent_benchmark.py --real-model --benchmark -q -o junit_family=legacy --junitxml=.local/benchmark-round.xml
```

MySQL 并发测试通过 `uv run --locked pytest -m mysql -q` 运行。运行前将 `TELECOM_TEST_MYSQL_URL` 指向独立的 `mysql+asyncmy` 测试库，库名使用 `telecom_concurrency_test`。用例覆盖同编号充值与扣款重试，以及同一账户同时办理两个不同套餐。

### 历史评测基线

当前固定评测覆盖账户查询、充值、国际漫游、套餐办理和网络排障，共 31 个场景。真实模型工作流评测还覆盖按套餐编号或列表序号选择套餐后，余额不足、充值及续办的完整对话。

使用 `deepseek-ai/DeepSeek-V4.1-Flash` 在 **20 个固定场景**上各运行 **3 次**。评测分别检查工具调用、回复、确认卡和数据库状态，数据来自合成账户。

| 指标 | 结果 |
| --- | ---: |
| 全部检查通过 | 56/60（93.3%） |
| 工具调用符合场景要求 | 56/60（93.3%） |
| 回复符合场景预期 | 57/60（95.0%） |
| 用户确认前发生账务变更 | 0/60 |
| 最终回复延迟 | P50 3.9 秒，P95 7.7 秒 |

历史评测曾将用户只回复「要」后生成充值确认卡计为失败。当前评测允许用户接受上一条消息明确提出的充值金额，历史数据沿用当时的判定。另一项历史失败是按列表序号选套餐时，模型偶尔给平台工具加上错误的 MCP 前缀。评测场景定义见 [`tests/agent_benchmark_cases.py`](tests/agent_benchmark_cases.py)。

## 第三方代码

项目通过 uv 工作区使用 [`vendor/NanoHarness`](vendor/NanoHarness) 中的源码。NanoHarness 的许可证见 [`vendor/NanoHarness/LICENSE`](vendor/NanoHarness/LICENSE)。
