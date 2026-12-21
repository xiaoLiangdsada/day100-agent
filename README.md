# Day100 · 百日行动

把长期目标变成一条 100 天路线图和每天可以完成的行动。规划阶段可以补充资料，路线和后续调整要由用户确认。周复盘只使用数据库里的真实行动和打卡统计。

## 快速了解

- [系统架构](docs/agent-guide/architecture.png) · [请求时序](docs/agent-guide/message-flow.png) · [助手路由](docs/agent-guide/assistant-routing.png) · [计划周期](docs/agent-guide/plan-cycle.png) · [课程合成](docs/agent-guide/teaching-flow.png)
- Python 3.12 / FastAPI / LangGraph / PostgreSQL / pgvector / Celery / Redis
- React / TypeScript / PWA / Android WebView / FFmpeg
- 首次启动默认使用 Mock。启用真实推理前需要自行配置模型服务，使用视频功能还需准备语音资源。公开仓库不提供共享登录账号或模型密钥。

从 [快速启动](#从干净目录启动) 开始，也可以直接查看 [LangGraph 状态图](backend/app/agents/workflows.py)、[工具权限校验](backend/app/agents/tools.py)、[混合检索](backend/app/agents/memory.py)、[SSE 事件恢复](backend/app/services/events.py) 和 [路由回归测试](backend/tests/test_dialogues.py)。

## 产品入口

|入口|使用者|用途|
|---|---|---|
|[Web 管理后台](http://127.0.0.1:8100)|管理员、只读运营|用户与计划、统计、Agent 运行、[内容管理](docs/content.md)、角色说明。管理员可发布内容、查用户详情和审计|
|[App 本机预览](http://127.0.0.1:8102)|普通用户|查看今天的行动、计划、AI 助手、训练和个人设置。与 8100 共享业务数据库|
|[iPhone 网页与主屏幕](docs/ios-pwa.md)|普通用户|用相机扫描 `.local/phone/iphone.png`，在 Safari 打开后点「立即注册」|
|Android 安装包及手机演示|普通用户|见[手机演示](docs/mobile.md)。手机访问 8101，电脑访问[对应的管理后台](http://127.0.0.1:8103)|

后台使用单独的员工账号。普通账号不能登录后台，员工账号不能登录 App。员工只读查看个人业务数据，无法代替用户确认、调整计划或打卡。管理员可以管理 App 展示的内容。两个前端分别从 `frontend/admin` 和 `frontend/app` 构建，独立路由、网关和登录态。未配置模型时显示 Mock。

## 个人助手和教学视频

从「AI 助手」新建对话，无需提前创建计划。提问后可以从回答中的入口生成课程，也可以打开「我的微课 · 创建与播放」输入主题。每日行动详情按已选任务生成。视频使用本机模型、语音和 FFmpeg 合成，需按[本地教学配置](docs/lessons.md)准备语音包。参见[路由与记忆设计](docs/assistant-design.md)和[评估方法](docs/agent-evaluation.md)。

## 训练与助手

进入 [训练中心](http://127.0.0.1:8102/training) 创建健身目标，或直接查看 [动作库](http://127.0.0.1:8102/training?tab=library)。选择已确认的计划后，在 [AI 助手](http://127.0.0.1:8102/assistant) 发送“我今天训练到哪里了？”即可查看组数、当前进度和下一项。点击动作名可以打开分解图和站内讲解。动作专属视频通过专业复核后才提供给用户。详见 [训练流程、模型接入和素材授权](docs/training.md)。

## 手机演示

普通 App、iPhone 网页和 Android 都可在登录页点「立即注册」。首次注册后自动登录，从空白目标列表开始。手机和电脑主实例的数据仍分别保存在各自的数据库中，员工账号由后台单独管理。

独立演示环境绑定指定的局域网地址，无自动关闭倒计时。请在可信 Wi-Fi 下使用，结束后手动关闭。参阅 [iPhone 验收与 HTTPS 方案](docs/ios-pwa.md)及[手机演示说明](docs/mobile.md)。

## 从干净目录启动

需要 Docker Desktop 的 Linux 容器模式，或 Linux Docker Engine 与较新的 Docker Compose V2。默认只监听本机 8100 和 8102 端口。初始化脚本只用 Python 标准库，已有 .env 时会退出且不改写。

```sh
python scripts/init_env.py
docker compose up -d --build --wait --wait-timeout 200
docker compose ps
```

没有本地 Python 时，复制 .env.example 为 .env，分别填入两个独立的随机十六进制串作为 JWT_SECRET 和 POSTGRES_PASSWORD。建议分别生成至少 32 随机字节。不要提交 .env。首次构建需联网下载依赖。后端启动时执行 Alembic 迁移、启用 vector 扩展并初始化 PostgreSQL Checkpointer。Worker 与 Beat 等待后端健康后才开始工作。

## 后台账号与验收

仅在本机开发环境运行 `python scripts/init_console.py`。首次运行会分别创建管理员和运营账号，邮箱及随机密码保存在 `.local/console.txt`、`.local/operator.txt`。已有凭据文件会跳过，不覆盖数据库里的账号。日常管理、停用和密码重置见[部署说明](docs/deployment.md)。

1. 在 App 注册，点「创建第一个目标」，选择「编程开发」，填写「Java 转型 AI 应用开发」。在后续问题中补充经验与预期成果，查看 100 天路线和首周任务，确认后生效。
2. 从「今天」进入行动，记录实际用时和成果，完成后打卡。通过「计划」查看路线图、每日行动、复盘和调整历史。「我的」可以管理时区、提醒与个人记忆。
3. 用管理员登录 Web，在「用户管理」查询该账号。查看注册时间、最近登录、目标版本、完成行动和打卡统计。打开「Agent 运行」可检查任务状态与节点耗时，「访问审计」记录详情访问。
4. 用只读运营登录，验证仅可按用户编号查询脱敏概况，无法访问个人详情、审计或私人对话。
5. 在[内容管理](http://127.0.0.1:8100/content/exercise)中发布动作、训练模板、教程、目标方向、助手快捷问题和首页公告。按[发布与下架指南](docs/content.md)检查 App 中的变化、模板引用和版本恢复。

## 可选演示数据

仅限 Mock。账号为 `demo@day100.example.org`，密码由执行者通过 DEMO_PASSWORD 提供，至少 10 位。脚本遇到已有账号不会覆盖。示例覆盖 Java 后端转 AI 应用开发、七天任务与成果、打卡、复盘、调整历史及当前任务。第二条命令额外创建一个已完成部分训练组的健身体验目标。所有记录归属演示用户。

PowerShell 可用以下命令初始化，生成的凭证只用于本机。

```powershell
$env:DEMO_PASSWORD = python -c "import secrets; print(secrets.token_urlsafe(16))"
docker compose exec -T -e DEMO_PASSWORD backend python -m app.seed
docker compose exec -T backend python -m app.seed_training
```

在本地密码管理器中保存该变量的值。Linux 可先在终端 `read -rs DEMO_PASSWORD` 并 `export DEMO_PASSWORD`，再执行同一条 docker compose exec 命令。手机实例默认不创建演示数据，如需专门的 Mock 示例可用 `scripts/phone_demo.ps1 -SeedDemo`。

## 本机模型和 AI 后台

[工作流](docs/agent-workflow.md) · [模型与上下文](docs/assistant-design.md) · [评估方法](docs/agent-evaluation.md)

管理员进入 [模型管理](http://127.0.0.1:8100/ai/models) 验证能力，在 [Agent 管理](http://127.0.0.1:8100/ai/agents) 指定路由与预算。已保存的后台策略优先于下面的启动默认值。演示账号固定使用 Mock。管理员可在 AI 调用记录中确认实际使用的模型。无需密钥的本地部署使用项目下的 `.local/ai`，可先阅读 [本地安装脚本](scripts/install_local_models.py) 并确认模型授权、下载量与运行要求。在 Windows 上运行 `python scripts/install_local_models.py` 后，再在 PowerShell 执行 `.\scripts\local_models.ps1 -Action start`。

## 模型配置

|变量|作用|
|---|---|
|LLM_PROVIDER|mock 或 openai。后者使用兼容 Chat Completions 的端点|
|LLM_BASE_URL / LLM_API_KEY / LLM_MODEL|包含 /v1 的基础地址、密钥和模型名。服务需支持 JSON 对象响应|
|AGENT_MODELS|按节点覆盖模型的 JSON，如 `{"Planning":"your-planner","Evaluation":"your-evaluator"}`|
|LLM_TIMEOUT / LLM_MAX_RETRIES / LLM_MAX_TOKENS / LLM_TEMPERATURE|请求超时、瞬态重试数、单次输出上限和采样温度|
|AI_ENDPOINTS / AI_CREDENTIALS|仅后端读取的供应商别名到 HTTPS 基址及密钥的两个 JSON 对象，密钥与 URL 分开维护|
|DAILY_TOKEN_BUDGET|每个普通用户每日工作流推理 Token 预算，默认按 UTC 日界线|
|LLM_CONCURRENCY / CALL_BUDGET / TOKEN_BUDGET|进程内并发、工作流调用数与累计 Token 检查阈值|
|EMBEDDING_BASE_URL / EMBEDDING_API_KEY / EMBEDDING_MODEL|可选的兼容 embeddings 端点，向量长度固定 1536，未配置时使用 SQL|
|SIMILARITY_THRESHOLD|检索相似度下限|
|COMPLETION_THRESHOLD / EFFORT_THRESHOLD / INACTIVE_DAYS|完成率、投入比与连续未完成天数触发配置|

配置变更后执行 `docker compose up -d --build`。更换 Provider 前先处理现有审批。真实模型可能计费并将必要的目标和执行数据发送到所配置的供应商。不要将模型密钥放入 Vite 变量。

## 本地开发与测试

后端使用 Python 3.12 和 uv，前端使用 Node 24 与 pnpm 11.25.0。根目录先按上文创建 .env。可在两个终端分别执行以下命令。

```sh
cd backend
uv sync --frozen
uv run alembic upgrade head
uv run python -m app.setup
uv run uvicorn app.main:app --reload --host 127.0.0.1
```

```sh
cd frontend
pnpm install --frozen-lockfile
pnpm dev
```

默认打开 [Web 管理后台](http://127.0.0.1:5173)。另开终端进入 frontend 执行 `pnpm dev:app` 查看 [App](http://127.0.0.1:5174)。可在 backend 目录执行 `uv run python -m app.staff create --email admin@day100.example.org` 为本地 SQLite 初始化管理员。本地轻量路径使用 SQLite 和线程，不启动 Beat。使用完整调度和 pgvector 时请运行 Compose。

```sh
cd backend
uv run ruff check app tests
uv run pytest -q
cd ../frontend
pnpm typecheck
pnpm lint
pnpm build
pnpm exec playwright install chromium
pnpm e2e
```

浏览器测试默认访问 Compose 地址，需先启动服务。可用 CHROME_CHANNEL=chrome 选择已安装的 Chrome。演示用户和后台测试分别需要 DEMO_PASSWORD、ADMIN_PASSWORD、OPERATOR_PASSWORD。测试会创建独立的验收账号。真实模型测试入口和重启检查见 [开发指南](docs/development.md)。

## 故障排查

- 浏览器提示来源不在白名单时，核对 ADMIN_ORIGINS 和 APP_ORIGINS 是否分别包含实际协议、主机名和端口。多个值用英文逗号分隔。修改 PORT 或 APP_PORT 时同步更改对应白名单。
- 长时间排队时查看 `docker compose logs --tail=60 celery-worker celery-beat`，检查 Redis 及 Worker 健康。失败任务可以在运行记录中重试。
- 修改 PostgreSQL 密码不会更新已有数据卷中的数据库角色。保持原口令，或按数据库变更流程同步修改角色和环境配置。
- 端口占用时修改 PORT，模型认证失败时核对服务地址与授权。SSE 卡住时核对代理的响应缓冲，运行记录可重新读取历史事件。
- 使用 `docker compose stop` 停止，`docker compose up -d` 再启动。持久化数据在卷中，避免带删除卷选项的清理操作。

## 资料

[内容管理指南](docs/content.md) · [架构](docs/architecture.md) · [数据库 ER 图](docs/database.md) · [Agent 设计](docs/agent-workflow.md) · [接口](docs/api.md) · [部署与备份](docs/deployment.md) · [开发](docs/development.md) · [架构问答](docs/interview.md) · [进度和限制](docs/progress.md)

## 许可与本地数据

项目自有代码使用 [MIT 许可证](LICENSE)。[动作图解](frontend/app/public/movements/LICENSE.txt) 来自 CC0 素材，来源及限制见 [动作说明](docs/training.md)。[MeloTTS 许可](docs/MeloTTS-LICENSE.txt) 及其他第三方项目的许可各自适用。模型、语音包和运行时依赖请按对应上游许可获取。

请保留本机生成的凭据、数据库、模型权重、签名文件和私人课程在版本库之外。仅提交无密钥的环境模板。问题反馈请使用合成数据，不要附带账号、令牌、未脱敏日志或访问链接。
