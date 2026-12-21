# 开发与验证

目录约定和启动入口见 [README](../README.md) 与 [AGENTS.md](../AGENTS.md)。锁文件为 backend/uv.lock 和 frontend/pnpm-lock.yaml。新增包分别用 uv add 或 pnpm add，再复核依赖变化。LangGraph 与 prebuilt 已按集成测试确定兼容组合。

## 测试分层

- backend/tests/test_admin.py 验证用户、员工授权隔离与审计。frontend/e2e/admin.spec.ts 验证后台角色、检索、详情、审计与注销。
- backend/tests/test_content.py 验证六类内容、权限、并发冲突、批处理、替换下架、版本恢复、审批冲突、旧任务、图片和展示日期。frontend/e2e/content.spec.ts 在本机测试库发布唯一命名的临时动作，检查 App 可见性、编辑、回收、版本和员工权限。另通过管理接口临时发布公告、教程、目标方向和助手问题，核对 App 后移入回收站。请在开发环境运行，测试会保留审计与回收站记录。
- backend/tests/test_auth.py 验证认证、过期凭据、跨来源请求和体积限制。
- test_business.py 校验预算、重复任务和 100 天覆盖规则。
- test_graph.py 验证补充和审批两次中断，并断言首次确认前无生效计划。
- test_training.py 覆盖器械和时间组合、逐组状态机、防重复、跨账号、训练与复盘、历史追问和模型请求上下文。frontend/e2e/training.spec.ts 从新账号开始覆盖申请、审批、执行、撤销、助手、动作库、打卡与复盘。
- test_flow.py 覆盖版本并发、工具越权、事件重放、打卡、统计、超时、评估重试、记忆管理、延期、调度与恢复。默认使用临时 SQLite、独立检查点和 Mock。
- frontend/e2e/product.spec.ts 通过 Nginx 和真实 Worker 操作产品，包含移动端溢出检查。设置 DEMO_PASSWORD 后同时验证演示用户，默认运行注册用户流程。

```sh
cd backend
uv sync --frozen
uv run ruff check app tests
uv run pytest -q
uv run alembic check
cd ../frontend
pnpm install --frozen-lockfile
pnpm typecheck
pnpm lint
pnpm build
pnpm exec playwright install chromium
pnpm e2e
```

本机已安装 Chrome 时，可在 PowerShell 设置 `$env:CHROME_CHANNEL='chrome'` 并跳过 Playwright 自带 Chromium 的安装。有意保留截图时设置 SCREENSHOTS=yes，截图和测试产物不应加入版本控制。E2E_URL 默认访问 8102，ADMIN_URL 默认访问 8100。初始化演示账号和后台之后，在根目录执行以下 PowerShell 命令启用全部本机用例。测试会注册验收账号，请使用开发数据库。

```powershell
$env:DEMO_PASSWORD = (Get-Content .local/demo.txt)[1]
$env:ADMIN_PASSWORD = (Get-Content .local/console.txt)[1]
$env:OPERATOR_PASSWORD = (Get-Content .local/operator.txt)[1]
Set-Location frontend
pnpm e2e
```

局域网用例需另行启动演示环境并设置 PHONE_DEMO、E2E_URL 和该环境的 DEMO_PASSWORD，详见[手机演示](mobile.md)。

## 检查容器持久化

在独立测试环境中执行。verify_restart 会创建验收账号并重启本项目全部容器，固定访问本机 8102 端口，需要 Mock 模式。它检查旧工作流 ID、审批内容和恢复后写入的计划。不要在共享生产实例上执行。

```sh
cd backend
uv run python ../scripts/verify_restart.py
```

从项目根目录运行向量检查。脚本只使用构造的测试向量并回滚插入，不产生模型费用。

```powershell
Get-Content scripts/verify_vector.py -Raw | docker compose exec -T backend python -
```

Linux 对应命令为 `docker compose exec -T backend python - < scripts/verify_vector.py`。

## 可选的真实模型测试

在 .env 设置 LLM_BASE_URL、LLM_API_KEY 和 LLM_MODEL 后，进入 backend。此入口会产生一次真实请求，验证 Evaluation 的 JSON 协议。不会将用例中的默认 Mock 换成真实模型。

```powershell
$env:RUN_LIVE='yes'
uv run pytest -q -m live tests/test_live.py
Remove-Item Env:RUN_LIVE
```

Linux 可执行 `RUN_LIVE=yes uv run pytest -q -m live tests/test_live.py`。真实端到端联调时另设 LLM_PROVIDER=openai 并重新创建容器，使用新目标。Embedding 采用独立凭证。Mock 下不会调用外部向量端点，切换至 openai 后仍需另行配置。

## 开发迁移

修改 app/models.py 后在 backend 执行 `uv run alembic revision --autogenerate -m change`，审阅脚本、外键、类型导入和降级路径，再执行升级与比对。切勿把检查点库自管对象的移除操作带入业务迁移。生产升级前备份并演练恢复。
