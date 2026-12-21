# Day100 协作约定

- 在本目录工作。后端使用 Python 3.12、uv 和 SQLAlchemy 2，前端使用 pnpm、React 和严格 TypeScript。改依赖时同步锁文件。
- Router 只做协议、认证和参数转换。Service 管事务和业务规则。Repository 管查询。Node 只负责所属步骤。新公开接口要有类型注解与 Pydantic 边界，分页需限制数量，避免循环依赖和无意义的分层。
- 所有个人数据查询用服务端身份限定范围。禁止让模型选择用户、执行 SQL、命令或直接写库。敏感内容、凭证、原始提示和推理过程不得进入日志、事件及提交。
- 计划须经确认才能生效。以事务和版本条件更新防止并发覆盖，只替换未来未开始任务，保留版本与执行历史。100 天仅滚动细化 7 天，时间预算用本地日期计算，时间戳按 UTC 存储。
- 提示词在 agents/prompts 下分版本管理。新工具需定义输入输出、限流、超时、鉴权、错误处理和日志。Mock 与演示数据要显著标识，统计必须查库。
- 修改表结构需增加 Alembic 迁移。禁止提交 .env 或本地运行数据。禁止静默忽略异常。
- 在 backend 运行 uv run pytest，在 frontend 运行 pnpm lint、pnpm typecheck、pnpm build。涉及交互时运行端到端测试。更新 docs/progress.md，准确记录已验证项和限制。
